import { describe, expect, it, vi } from "vitest";
import { ApiError, assemble, getScenarios } from "@/lib/api";
import { budgetAt, BUDGETS, clampBudget, nearestStep, positionOf } from "@/lib/budget";
import { checkForm, checkJson } from "@/lib/custom-input";
import { inColumn, textAfter, textBefore, toItems } from "@/lib/decisions";
import { diff } from "@/lib/diff";
import { formatCostPer1000, formatMs, formatSaving, formatWait } from "@/lib/format";
import { readEvents } from "@/lib/sse";
import { toReports } from "@/lib/sweep";
import { assembled, json, scenario, swept } from "./helpers";

describe("budget", () => {
  it("goes from 1,000 to 32,000 with the same number of steps for every doubling", () => {
    expect(BUDGETS[0]).toBe(1000);
    expect(BUDGETS.at(-1)).toBe(32_000);
    const steps = [1000, 2000, 4000, 8000, 16_000].map((b) => positionOf(b * 2) - positionOf(b));
    expect(new Set(steps)).toEqual(new Set([20]));
  });

  it("changes at every step, so an arrow key never gets stuck", () => {
    BUDGETS.forEach((budget, i) => {
      expect(positionOf(budget)).toBe(i);
      if (i > 0) expect(budget).toBeGreaterThan(BUDGETS[i - 1] ?? Infinity);
    });
  });

  // The same examples as for `nearest_step` in demo/api/answers.py.
  it("finds the stored budget that is closest by ratio", () => {
    const steps = [32_000, 1000, 2000, 4000, 8000, 16_000];
    expect([6000, 5500, 100, 90_000].map((b) => nearestStep(b, steps))).toEqual([
      8000, 4000, 1000, 32_000,
    ]);
    expect(nearestStep(4, [8, 2])).toBe(2); // a tie
    expect(nearestStep(1000, [])).toBeUndefined();
  });

  it("finds the nearest step for a typed budget and keeps to the limits", () => {
    expect(budgetAt(positionOf(2030))).toBe(2000);
    expect([clampBudget(5), clampBudget(99_999), clampBudget(1234.4)]).toEqual([
      1000, 32_000, 1234,
    ]);
  });
});

describe("format", () => {
  it("shows savings, prices and times", () => {
    expect(formatSaving(6866, 1998)).toBe("−71%");
    expect(formatSaving(0, 0)).toBe("0%");
    expect(formatSaving(10, 12)).toBe("0%");
    expect(formatCostPer1000(0.000294)).toBe("$0.29");
    expect([formatMs(3.46), formatMs(34.2), formatMs(1430)]).toEqual(["3.5 ms", "34 ms", "1.4 s"]);
    expect([formatWait(1), formatWait(119.2), formatWait(1801)]).toEqual([
      "1 second",
      "120 seconds",
      "31 minutes",
    ]);
  });
});

describe("diff", () => {
  const texts = (before: string, after: string, unit?: "words" | "lines") => {
    const changes = diff(before, after, unit);
    const side = (other: string) =>
      changes
        .filter((c) => c.kind !== other)
        .map((c) => c.text)
        .join("");
    return { changes, before: side("added"), after: side("removed") };
  };

  it("marks the middle that was cut out", () => {
    expect(diff("one two three four five", "one two [...] five")).toEqual([
      { kind: "same", text: "one two " },
      { kind: "removed", text: "three four" },
      { kind: "added", text: "[...]" },
      { kind: "same", text: " five" },
    ]);
  });

  it.each([
    ["a b c a b", "b a c b a"],
    ["", "new"],
    ["old", ""],
    ["same text", "same text"],
    ["a a a", "a a"],
  ])("contains both texts completely: %j, %j", (before, after) => {
    expect(texts(before, after)).toMatchObject({ before, after });
  });

  it("does not count a comma at the end of a JSON line as a change", () => {
    const before = JSON.stringify({ type: "string", description: "a number" }, null, 2);
    const after = JSON.stringify({ type: "string" }, null, 2);
    const changed = diff(before, after, "lines").filter((c) => c.kind !== "same");
    expect(changed).toEqual([{ kind: "removed", text: '  "description": "a number"\n' }]);
  });

  it("stays fast and complete for huge texts without anything in common", () => {
    const many = (word: string) => Array.from({ length: 20_000 }, (_, i) => word + i).join(" ");
    const start = performance.now();
    expect(texts(many("a"), many("b"))).toMatchObject({ before: many("a"), after: many("b") });
    expect(performance.now() - start).toBeLessThan(2000);
  });
});

describe("decisions", () => {
  const output = assembled();
  const items = toItems(output.report.decisions);
  const item = (key: string) => {
    const found = items.find((i) => i.key === key);
    if (!found) throw new Error(key);
    return found;
  };

  it("sorts the items into columns, the best score first", () => {
    expect(inColumn(items, "kept", null).map((i) => i.decision.item_id)).toEqual([
      "sys",
      "q",
      "h2",
    ]);
    expect(inColumn(items, "compressed", null).map((i) => i.title)).toEqual([
      "issue_refund",
      "refunds",
    ]);
    expect(inColumn(items, "dropped", "docs").map((i) => i.title)).toEqual(["hours"]);
  });

  it("finds the text of a document before and after", () => {
    expect(textBefore(item("docs-0"), scenario)).toBe(scenario.docs?.[0]?.text);
    expect(textAfter(item("docs-0"), scenario, output)).toBe("Refunds take\n[...]\nyour card.");
    expect(textAfter(item("docs-1"), scenario, output)).toBeNull();
  });

  it("finds a tool and a message", () => {
    expect(textAfter(item("tools-0"), scenario, output)).not.toContain("Card only");
    expect(textBefore(item("tools-0"), scenario)).toContain("Card only");
    expect(textBefore(item("history-1"), scenario)).toBe("Hello, how can I help?");
  });

  it("is not confused by the summary, which is not part of the input", () => {
    const base = output.report.decisions;
    const summary = {
      ...base[0]!,
      item_id: "history-summary",
      section: "history" as const,
      decision: "summarized" as const,
    };
    const old = { ...base[1]!, decision: "summarized" as const };
    const withSummary = toItems([base[0]!, summary, old, ...base.slice(2)]);
    expect(withSummary.map((i) => i.key).slice(1, 4)).toEqual([
      "history-summary",
      "history-0",
      "history-1",
    ]);
    const text = "Summary of the earlier conversation:\nThey said hi.";
    const result = { ...output, messages: [{ role: "user" as const, content: text }] };
    expect(textAfter(withSummary[2]!, scenario, result)).toBe(text);
    expect(textBefore(withSummary[2]!, scenario)).toBe("Hi there");
  });
});

describe("custom input", () => {
  it("reads the form", () => {
    const checked = checkForm({
      system: " Be kind. ",
      chat: "User: Hi\nmore\nassistant: Hello",
      docs: "First\n---\nSecond\n\n---\n",
      query: " Why? ",
    });
    expect(checked).toEqual({
      ok: true,
      input: {
        system: "Be kind.",
        history: [
          { role: "user", content: "Hi\nmore" },
          { role: "assistant", content: "Hello" },
        ],
        docs: [
          { id: "document-1", text: "First" },
          { id: "document-2", text: "Second" },
        ],
        tools: [],
        query: "Why?",
      },
    });
  });

  it.each([
    ["{", "not valid JSON"],
    ["[]", "expected object"],
    ['{"docs": []}', "query"],
    ['{"query": ""}', "query: the question is missing"],
    ['{"query": "a", "documents": []}', "documents"],
    ['{"query": "a", "docs": [{"id": "x"}]}', "docs.0.text"],
    [JSON.stringify({ query: "a", docs: Array(201).fill({ id: "x", text: "" }) }), "docs"],
    [JSON.stringify({ query: "a".repeat(1_000_001) }), "too large"],
  ])("explains what is wrong with %.40s", (text, expected) => {
    const checked = checkJson(text);
    expect(checked.ok).toBe(false);
    if (!checked.ok) expect(checked.problems.join("\n")).toContain(expected);
  });

  it("asks for the speaker of the first chat line", () => {
    const checked = checkForm({ system: "", chat: "Hi", docs: "", query: "Why?" });
    expect(checked).toMatchObject({ ok: false });
  });
});

describe("server-sent events", () => {
  const body = (...chunks: (string | Uint8Array)[]) =>
    new ReadableStream<Uint8Array>({
      start(controller) {
        for (const c of chunks) {
          controller.enqueue(typeof c === "string" ? new TextEncoder().encode(c) : c);
        }
        controller.close();
      },
    });
  const read = async (stream: ReadableStream<Uint8Array>) => {
    const all: string[] = [];
    for await (const data of readEvents(stream)) all.push(data);
    return all;
  };

  it("puts events together that arrive in pieces", async () => {
    expect(
      await read(body("da", "ta: one\r\n\r", "\n: ping\r\n\r\ndata: two\n\ndata: th")),
    ).toEqual(["one", "two"]);
  });

  it("does not break a letter that is cut in two", async () => {
    const bytes = new TextEncoder().encode("data: é\n\n");
    expect(await read(body(bytes.slice(0, 7), bytes.slice(7)))).toEqual(["é"]);
  });
});

describe("API client", () => {
  const failWith = (response: () => Promise<Response>) => vi.stubGlobal("fetch", vi.fn(response));

  it("passes on the API's own message and the waiting time", async () => {
    failWith(async () =>
      json({ detail: "Too many requests." }, { status: 429, headers: { "Retry-After": "30" } }),
    );
    await expect(getScenarios()).rejects.toMatchObject({
      message: "Too many requests.",
      status: 429,
      retryAfter: 30,
    });
  });

  it("explains errors that are not JSON, and a server that does not answer", async () => {
    failWith(async () => new Response("<html>", { status: 413 }));
    await expect(getScenarios()).rejects.toThrow("too large");
    failWith(async () => new Response("<html>", { status: 502 }));
    await expect(getScenarios()).rejects.toThrow("(502)");
    failWith(() => Promise.reject(new TypeError("Failed to fetch")));
    await expect(getScenarios()).rejects.toThrow(
      new ApiError("The demo server can't be reached.", 0),
    );
  });

  it("does not turn a cancelled request into an error message", async () => {
    const abort = new AbortController();
    abort.abort();
    failWith(() => Promise.reject(new DOMException("stopped", "AbortError")));
    const request = { scenario_id: "x", budget: 1000 } as Parameters<typeof assemble>[0];
    await expect(assemble(request, abort.signal)).rejects.toThrow("stopped");
  });
});

it("gives every report of a sweep its own decisions back", () => {
  const report = (budget: number) => ({
    ...assembled(budget < 5000 ? "dropped" : "full").report,
    budget_available: budget,
  });
  const sent = swept(report);
  expect(sent.decisions).toHaveLength(8); // seven items, and one of them is decided in two ways
  const reports = toReports(sent);
  expect([...reports.keys()]).toEqual(BUDGETS);
  for (const [budget, found] of reports) expect(found).toEqual(report(budget));
  // The same object, so that a card that stays as it is does not have to be drawn again.
  expect(reports.get(1000)?.decisions[0]).toBe(reports.get(32_000)?.decisions[0]);
});
