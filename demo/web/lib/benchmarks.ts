import { z } from "zod";

/** One line of the results: a strategy on a suite at a budget. */
const row = z.object({
  suite: z.string(),
  strategy: z.string(),
  budget: z.number().nullable(), // null: no budget (`full`)
  n: z.number(),
  errors: z.number(),
  accuracy: z.number(),
  mean_prompt_tokens: z.number(),
});
const resultsFile = z.object({
  created: z.string(),
  model: z.string(),
  fake_llm: z.literal(false), // results of the pretend model must never reach the site
  summary: z.array(row),
});

export type Row = z.infer<typeof row>;
export type Results = z.infer<typeof resultsFile>;
export const parseResults = (data: unknown): Results => resultsFile.parse(data);

export const SUITE_INFO: Record<string, { label: string; description: string }> = {
  tool_selection: {
    label: "Tool selection",
    description: "Pick the right tool, with the right arguments, among 10 to 200 tools.",
  },
  doc_qa: {
    label: "Document questions",
    description: "Combine facts from two passages among 20 to 100 Wikipedia paragraphs.",
  },
  long_conversation: {
    label: "Long conversation",
    description: "Recall a fact from early in a chat of 20 to 60 turns.",
  },
  mixed_intent: {
    label: "Mixed requests",
    description: "Tools, documents, chat memory or small talk, all in one app.",
  },
};
export const SUITES = Object.keys(SUITE_INFO);

/** The strategies drawn as lines, in the order of their colors. */
export const LINES = [
  { id: "contextanvil", label: "ContextAnvil", color: "var(--series-1)" },
  { id: "topk", label: "Top-k search", color: "var(--series-2)" },
  { id: "truncate", label: "Cut off", color: "var(--series-3)" },
] as const;
export type LineId = (typeof LINES)[number]["id"];

export interface SuiteChart {
  suite: string;
  questions: number;
  points: ({ budget: number } & Record<LineId, Row>)[];
  full: Row;
}

/** The numbers of one chart. Throws if the results lack one, so a gap stops the build. */
export function suiteChart(results: Results, suite: string): SuiteChart {
  const rows = results.summary.filter((r) => r.suite === suite);
  const find = (strategy: string, budget: number | null): Row => {
    const found = rows.find((r) => r.strategy === strategy && r.budget === budget);
    if (!found) throw new Error(`No result for ${suite}, ${strategy}, budget ${budget}`);
    return found;
  };
  const full = find("full", null);
  const budgets = [...new Set(rows.flatMap((r) => (r.budget === null ? [] : [r.budget])))];
  const points = budgets
    .sort((a, b) => a - b)
    .map((budget) => ({
      budget,
      contextanvil: find("contextanvil", budget),
      topk: find("topk", budget),
      truncate: find("truncate", budget),
    }));
  // `full` can have fewer: a prompt the model refused to take has no answer to count.
  const questions = Math.max(...points.map((p) => p.contextanvil.n));
  return { suite, questions, full, points };
}

/** The variants of the ablation run: ContextAnvil with one thing changed. */
export const VARIANTS = [
  { id: "contextanvil", label: "ContextAnvil", change: "the default settings" },
  {
    id: "contextanvil-no-compression",
    label: "No compression",
    change: "items are kept whole or dropped",
  },
  {
    id: "contextanvil-no-tools-retrieval",
    label: "No tool scoring",
    change: "every tool counts the same",
  },
  {
    id: "contextanvil-embedding",
    label: "Embeddings",
    change: "scores from a small neural model instead of word matching",
  },
  {
    id: "contextanvil-reranker",
    label: "Reranker",
    change: "embeddings, plus a second model that reads question and document together",
  },
  {
    id: "contextanvil-llmlingua",
    label: "LLMLingua-2",
    change: "a model shortens documents by leaving out words",
  },
  {
    id: "contextanvil-summary",
    label: "Chat summary",
    change: "old messages can be replaced by a summary",
  },
  { id: "topk", label: "Top-k search", change: "for comparison: not ContextAnvil" },
] as const;

export interface AblationTable {
  suites: string[];
  budgets: number[];
  questions: number;
  /** accuracy[variant][suite][budget] */
  accuracy: (variant: string, suite: string, budget: number) => number;
}

export function ablationTable(results: Results): AblationTable {
  const rows = results.summary.filter((r) => r.budget !== null);
  return {
    suites: SUITES.filter((s) => rows.some((r) => r.suite === s)),
    budgets: [...new Set(rows.map((r) => r.budget ?? 0))].sort((a, b) => a - b),
    questions: Math.max(...rows.map((r) => r.n)),
    accuracy: (variant, suite, budget) => {
      const found = rows.find(
        (r) => r.strategy === variant && r.suite === suite && r.budget === budget,
      );
      if (!found) throw new Error(`No ablation result for ${variant}, ${suite}, ${budget}`);
      return found.accuracy;
    },
  };
}
