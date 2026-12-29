import { queryOptions, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { assemble, type PromptInput, type Report, sweep, type Toggles } from "@/lib/api";
import { toReports } from "@/lib/sweep";
import { useDebounced } from "@/lib/use-debounced";

/** Where the prompt comes from. `id` names it in the cache, instead of its whole content. */
export type Source =
  { kind: "scenario"; id: string } | { kind: "custom"; id: string; input: PromptInput };

const BUDGET_DELAY_MS = 120;

const prompt = (source: Source) =>
  source.kind === "custom" ? { custom: source.input } : { scenario_id: source.id };

/** One finished prompt with its report. */
export const assembleQuery = (source: Source, budget: number, toggles: Toggles) =>
  queryOptions({
    queryKey: ["assemble", source.id, budget, toggles],
    queryFn: ({ signal }) => assemble({ ...prompt(source), budget, toggles }, signal),
  });

/**
 * The report for a budget. The reports for all positions of the slider are loaded together, in the
 * background; from then on each one is there at once, and the page can follow the slider without
 * asking. Until then, and for a typed budget between two positions, the server is asked for a
 * single one as soon as the budget rests.
 */
export function useReport(source: Source, budget: number, toggles: Toggles, enabled: boolean) {
  const settledBudget = useDebounced(budget, BUDGET_DELAY_MS);
  const all = useQuery({
    queryKey: ["sweep", source.id, toggles],
    queryFn: async ({ signal }) => toReports(await sweep({ ...prompt(source), toggles }, signal)),
    // For your own prompt, the reranker would have to run again for every position.
    enabled: enabled && !(source.kind === "custom" && toggles.reranker),
    // Without it the page is only slower, so nobody has to read about it.
    meta: { quiet: true },
  });
  const one = useQuery({
    ...assembleQuery(source, settledBudget, toggles),
    enabled: enabled && !all.data?.has(settledBudget),
  });
  const report = all.data?.get(budget) ?? one.data?.report;

  // The last report of the same prompt stays until the next one is there. That way the cards are
  // still on the page and can move to their new places.
  const [last, setLast] = useState<{ id: string; report: Report }>();
  if (report && report !== last?.report) setLast({ id: source.id, report });

  return {
    report: report ?? (last?.id === source.id ? last.report : undefined),
    error: report ? null : one.error,
    retry: one.refetch,
  };
}
