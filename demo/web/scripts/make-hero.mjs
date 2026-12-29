// Writes lib/hero.json, everything the start page shows about real runs: what ContextAnvil did with
// the "Customer support" example at many budgets, and the stored answers of all examples. Run it when
// an example, the answers or the library changes, with the demo API running:
// node scripts/make-hero.mjs. The end-to-end test compares the file with the API.
import { writeFileSync } from "node:fs";

const api = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const SCENARIO = "support-bot";
const BUDGET = 2000;
const BUDGETS = Array.from({ length: 56 }, (_, i) => 1000 + i * 100);
const ANSWER_BUDGETS = [1000, 2000, 4000];
const STRATEGIES = ["contextanvil", "topk", "truncate", "full"];

async function ask(path, body) {
  const response = await fetch(
    api + path,
    body && {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    },
  );
  if (!response.ok) throw new Error(`The API answered ${response.status} for ${path}`);
  return response.json();
}

async function answer(scenario, budget, strategy) {
  const query = new URLSearchParams({ scenario_id: scenario, budget: String(budget), strategy });
  const { correct, prompt_tokens, answer: text } = await ask(`/answers?${query}`);
  return { strategy, correct, tokens: prompt_tokens, text };
}

const builds = [];
for (const budget of BUDGETS) {
  builds.push(await ask("/assemble", { scenario_id: SCENARIO, budget }));
}
const reports = builds.map((build) => build.report);
const { report: main, messages, tools } = builds[BUDGETS.indexOf(BUDGET)];
const tool = main.decisions.find((d) => d.item_id === "issue_refund");
const { query } = await ask(`/scenarios/${SCENARIO}`);

const examples = [];
for (const { id, title } of await ask("/scenarios")) {
  const scenario = await ask(`/scenarios/${id}`);
  const answers = [];
  for (const strategy of STRATEGIES) answers.push(await answer(id, BUDGET, strategy));
  examples.push({ id, title, question: scenario.query, answers });
}
const answers = {};
for (const budget of ANSWER_BUDGETS) {
  answers[budget] = [];
  for (const s of ["contextanvil", "topk", "truncate"]) {
    answers[budget].push(await answer(SCENARIO, budget, s));
  }
}

const nameOf = (d) => {
  if (d.section === "docs" || d.section === "tools") return d.item_id;
  return d.preview.length > 60 ? `${d.preview.slice(0, 59).trimEnd()}…` : d.preview;
};

/** The places of the kept items in the finished prompt: tools, system prompt, chat, question. */
function finalOrder() {
  const place = (section, id) =>
    main.decisions.findIndex((d) => d.section === section && d.item_id === id);
  const kept = (section) =>
    main.decisions.flatMap((d, i) =>
      d.section === section && d.decision !== "dropped" ? [i] : [],
    );
  // The documents are one message in the middle of the chat.
  const at = messages.findIndex((m) => m.content?.startsWith("<document id="));
  const docs = [...messages[at].content.matchAll(/<document id="([^"]+)"/g)].map(([, id]) => id);
  const chat = kept("history");
  return [
    ...tools.map((t) => place("tools", t.function.name)),
    ...kept("system"),
    ...chat.slice(0, at - 1),
    ...docs.map((id) => place("docs", id)),
    ...chat.slice(at - 1),
    ...kept("query"),
  ];
}

const hero = {
  scenario: SCENARIO,
  budget: BUDGET,
  before: main.tokens_before,
  after: main.tokens_after,
  question: query,
  minified: {
    name: tool.item_id,
    before: tool.tokens_full,
    after: tool.tokens_final,
    score: tool.score,
  },
  items: main.decisions.map((d) => ({
    section: d.section,
    tokens: d.tokens_full,
    name: nameOf(d),
    score: Number(d.score.toFixed(2)),
  })),
  order: finalOrder(),
  // Why each document and tool is in or out, in the words of the report: [place, decision, reason].
  log: main.decisions.flatMap((d, i) =>
    d.section === "docs" || d.section === "tools" ? [[i, d.decision, d.reason]] : [],
  ),
  // One run per budget. `kept` has one digit per item; `short` has the new size of shortened ones.
  runs: reports.map((report, i) => ({
    budget: BUDGETS[i],
    after: report.tokens_after,
    kept: report.decisions.map((d) => (d.decision === "dropped" ? 0 : 1)).join(""),
    short: Object.fromEntries(
      report.decisions.flatMap((d, j) =>
        d.decision === "dropped" || d.decision === "full" ? [] : [[j, d.tokens_final]],
      ),
    ),
  })),
  answers,
  examples,
};
writeFileSync(new URL("../lib/hero.json", import.meta.url), JSON.stringify(hero) + "\n");
console.log(`${hero.items.length} items, ${hero.before} -> ${hero.after} tokens`);
