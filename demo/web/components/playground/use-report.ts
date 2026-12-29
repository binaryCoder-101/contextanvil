import { queryOptions, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import {
  assemble,
  getShortTexts,
  HAS_SERVER,
  type PromptInput,
  type Report,
  sweep,
  type Toggles,
} from "@/lib/api";
import { type Item, storedTextAfter, textAfter } from "@/lib/decisions";
import { toReports } from "@/lib/sweep";
import { useDebounced } from "@/lib/use-debounced";

/** Where the prompt comes from. `id` names it in the cache, instead of its whole content. */
export type Source =
  { kind: "scenario"; id: string } | { kind: "custom"; id: string; input: PromptInput };

const BUDGET_DELAY_MS = 120;

const prompt = (source: Source) =>
  source.kind === "custom" ? { custom: source.input } : { scenario_id: source.id };

/** One finished prompt with its report. */
const assembleQuery = (source: Source, budget: number, toggles: Toggles) =>
  queryOptions({
    queryKey: ["assemble", source.id, budget, toggles],
    queryFn: ({ signal }) => assemble({ ...prompt(source), budget, toggles }, signal),
  });

/**
 * The report for a budget. The reports for all positions of the slider are loaded together, in the
 * background; from then on each one is there at once, and the page can follow the slider without
 * asking. Until then, and for a typed budget between two positions, the server is asked for a
 * single one as soon as the budget rests. Without a server there are only the slider's positions.
 */
export function useReport(source: Source, budget: number, toggles: Toggles, enabled: boolean) {
  const settledBudget = useDebounced(budget, BUDGET_DELAY_MS);
  const all = useQuery({
    queryKey: ["sweep", source.id, toggles],
    queryFn: async ({ signal }) => toReports(await sweep({ ...prompt(source), toggles }, signal)),
    // For your own prompt, the reranker would have to run again for every position.
    enabled: enabled && !(source.kind === "custom" && toggles.reranker),
    // With a server the page is only slower without it, so nobody has to read about it.
    meta: { quiet: HAS_SERVER },
  });
  const one = useQuery({
    ...assembleQuery(source, settledBudget, toggles),
    enabled: HAS_SERVER && enabled && !all.data?.has(settledBudget),
  });
  const report = all.data?.get(budget) ?? one.data?.report;

  const { error, refetch } = HAS_SERVER ? one : all;

  // The last report of the same prompt stays until the next one is there. That way the cards are
  // still on the page and can move to their new places.
  const [last, setLast] = useState<{ id: string; report: Report }>();
  if (report && report !== last?.report) setLast({ id: source.id, report });

  return {
    report: report ?? (last?.id === source.id ? last.report : undefined),
    error: report ? null : error,
    retry: refetch,
  };
}

/**
 * The text of a shortened item as it stands in the prompt. The reports only say what was decided,
 * so it is loaded when somebody looks at it.
 */
export function useTextAfter(
  item: Item | undefined,
  input: PromptInput | undefined,
  source: Source,
  budget: number,
  toggles: Toggles,
) {
  const enabled = item?.column === "compressed" && input !== undefined;
  const prompt = useQuery({
    ...assembleQuery(source, budget, toggles),
    enabled: HAS_SERVER && enabled,
    select: (output) => (item && input ? textAfter(item, input, output) : null),
  });
  const stored = useQuery({
    queryKey: ["texts", source.id],
    queryFn: ({ signal }) => getShortTexts(source.id, signal),
    enabled: !HAS_SERVER && enabled,
    select: (texts) => (item ? storedTextAfter(item, texts) : null),
  });
  return HAS_SERVER ? prompt : stored;
}
