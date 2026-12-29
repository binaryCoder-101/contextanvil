import { vi } from "vitest";
import type {
  AssembleResponse,
  ItemDecision,
  Report,
  Scenario,
  ScenarioSummary,
  StoredAnswer,
  SweepResponse,
} from "@/lib/api";
import { BUDGETS } from "@/lib/budget";
import { STRATEGIES } from "@/lib/strategies";

export const scenario: Scenario = {
  id: "support-bot",
  title: "Customer support",
  description: "A customer wants a refund.",
  source: "test",
  system: "Be brief.",
  history: [
    { role: "user", content: "Hi there" },
    { role: "assistant", content: "Hello, how can I help?" },
  ],
  docs: [
    { id: "refunds", text: "Refunds take five days and go back to your card." },
    { id: "hours", text: "We are open from ten to seven." },
  ],
  tools: [
    {
      type: "function",
      function: { name: "issue_refund", description: "Refund it. Card only.", parameters: {} },
    },
  ],
  query: "Please refund my lamp.",
  expected: { tool_name: "issue_refund", arguments: { order: ["7781"], note: ["fast", ""] } },
  evidence: [],
  history_summary: null,
};

export const summary: ScenarioSummary = {
  id: scenario.id,
  title: scenario.title,
  description: scenario.description,
  counts: { history: 2, docs: 2, tools: 1 },
  tokens_full: 90,
};

type Row = Pick<ItemDecision, "item_id" | "section" | "decision" | "score"> & Partial<ItemDecision>;

const decision = (row: Row): ItemDecision => ({
  tokens_full: 10,
  tokens_final: row.decision === "dropped" ? 0 : 10,
  reason: `reason for ${row.item_id}`,
  preview: row.item_id,
  ...row,
});

export function assembled(hours: ItemDecision["decision"] = "dropped"): AssembleResponse {
  const section = (before: number, after: number) => ({
    before,
    after,
    min: 0,
    max: null,
    required: null,
    optional: null,
  });
  return {
    report: {
      model: "gpt-4o-mini",
      tokenizer: "tiktoken",
      config_hash: "abc",
      budget_total: 2256,
      budget_available: 2000,
      budget_effective: 2000,
      tokens_before: 90,
      tokens_after: 60,
      tokens_saved: 30,
      tokens_overhead: 3,
      per_section: {
        system: section(10, 10),
        history: section(20, 10),
        docs: section(20, 17),
        tools: section(20, 10),
        query: section(10, 10),
      },
      decisions: [
        decision({ item_id: "sys", section: "system", decision: "full", score: 1 }),
        decision({
          item_id: "h1",
          section: "history",
          decision: "dropped",
          score: 0.1,
          preview: "Hi there",
        }),
        decision({
          item_id: "h2",
          section: "history",
          decision: "full",
          score: 0.8,
          preview: "Hello, how can I help?",
        }),
        decision({
          item_id: "refunds",
          section: "docs",
          decision: "truncated",
          score: 0.9,
          tokens_final: 7,
        }),
        decision({ item_id: "hours", section: "docs", decision: hours, score: 0.2 }),
        decision({
          item_id: "issue_refund",
          section: "tools",
          decision: "minified",
          score: 1,
          tokens_final: 6,
        }),
        decision({ item_id: "q", section: "query", decision: "full", score: 1 }),
      ],
      timings: [
        { stage: "normalize", ms: 1.5 },
        { stage: "allocate", ms: 2 },
      ],
      warnings: [],
      route: null,
    },
    messages: [
      { role: "system", content: "Be brief." },
      {
        role: "user",
        content: '<document id="refunds">\nRefunds take\n[...]\nyour card.\n</document>',
      },
      { role: "assistant", content: "Hello, how can I help?" },
      { role: "user", content: "Please refund my lamp." },
    ],
    tools: [
      {
        type: "function",
        function: { name: "issue_refund", description: "Refund it.", parameters: {} },
      },
    ],
  };
}

/** What the API sends for all positions of the slider. `report` says what each budget leads to. */
export function swept(report: (budget: number) => Report = () => assembled().report) {
  const places = new Map<string, number>();
  const builds = BUDGETS.map((budget) => {
    const { decisions, ...rest } = report(budget);
    return {
      report: { ...rest, budget_available: budget, decisions: [] },
      decisions: decisions.map((d) => {
        const text = JSON.stringify(d);
        const place = places.get(text) ?? places.size;
        places.set(text, place);
        return place;
      }),
    };
  });
  const decisions = [...places.keys()].map((text) => JSON.parse(text) as ItemDecision);
  return { decisions, builds } satisfies SweepResponse;
}

export const answers: StoredAnswer[] = STRATEGIES.flatMap((strategy) =>
  [1000, 2000, 4000].map((step) => ({
    strategy,
    answer: `${strategy} at ${step}`,
    correct: strategy === "contextanvil" || step === 4000,
    prompt_tokens: 60,
    cost_usd: 0.0003,
    latency_ms: 1400,
    budget_step: step,
    model: "gpt-4o-mini",
    placeholder: false,
  })),
);

export const json = (body: unknown, init?: ResponseInit) =>
  new Response(JSON.stringify(body), {
    headers: { "Content-Type": "application/json" },
    ...init,
  });

type Handler = (url: URL, body: unknown) => Response | Promise<Response>;

/** Stands in for the demo API. A route that is not given answers like the working server. */
export function fakeApi(routes: Record<string, Handler> = {}) {
  const defaults: Record<string, Handler> = {
    "/health": () => json({ status: "ok", version: "0", models_loaded: true }),
    "/scenarios": () => json([summary]),
    "/scenarios/support-bot": () => json(scenario),
    "/scenarios/support-bot/answers": () => json(answers),
    "/assemble": () => json(assembled()),
    "/assemble/sweep": () => json(swept()),
  };
  const calls: { path: string; body: unknown; headers: Headers }[] = [];
  const fake = vi.fn(async (input: string, init?: RequestInit) => {
    const url = new URL(input, "http://site.test");
    const body: unknown = typeof init?.body === "string" ? JSON.parse(init.body) : undefined;
    calls.push({ path: url.pathname, body, headers: new Headers(init?.headers) });
    const handler = routes[url.pathname] ?? defaults[url.pathname];
    if (!handler) throw new Error(`unexpected request: ${url.pathname}`);
    return handler(url, body);
  });
  vi.stubGlobal("fetch", fake);
  return { calls, to: (path: string) => calls.filter((c) => c.path === path) };
}
