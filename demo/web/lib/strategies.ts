import type { Strategy } from "./api";

/** The four ways to build a prompt, ContextAnvil first. */
export const STRATEGIES: readonly Strategy[] = ["contextanvil", "topk", "truncate", "full"];

/** The ones the API asks a model about for a visitor's own prompt. */
export const LIVE_STRATEGIES: readonly Strategy[] = ["contextanvil", "truncate", "full"];

export const STRATEGY_INFO: Record<Strategy, { label: string; description: string }> = {
  contextanvil: {
    label: "ContextAnvil",
    description: "Scores every item and keeps the best mix that fits the budget.",
  },
  topk: {
    label: "Top-k search",
    description: "Newest messages first, then the best-matching documents, until it is full.",
  },
  truncate: {
    label: "Cut off",
    description: "Newest messages first, then the rest in its given order, until it is full.",
  },
  full: { label: "Send everything", description: "The whole prompt. It ignores the budget." },
};
