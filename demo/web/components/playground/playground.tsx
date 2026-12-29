"use client";

import { useQuery } from "@tanstack/react-query";
import { LoaderCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Guide, GuideMark } from "@/components/guide";
import { PageIntro } from "@/components/page-intro";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { assemble, getScenario, getScenarios, type PromptInput, type Toggles } from "@/lib/api";
import { useDebounced } from "@/lib/use-debounced";
import { BudgetSlider } from "./budget-slider";
import { DecisionPanel } from "./decision-panel";
import { InputPanel } from "./input-panel";
import { LiveAnswers } from "./live-answers";
import { DEFAULT_TOGGLES, isDefault } from "./options";
import { RequestError } from "./request-error";
import { StoredAnswers } from "./stored-answers";
import { useHealth } from "./use-health";

/** Where the prompt comes from. `id` names it in the cache, instead of its whole content. */
export type Source =
  { kind: "scenario"; id: string } | { kind: "custom"; id: string; input: PromptInput };

const BUDGET_DELAY_MS = 120;

/** On a small screen one panel is shown at a time; on a large one all three, without tabs. */
const PANEL =
  "data-[state=inactive]:hidden xl:data-[state=inactive]:block xl:row-start-1 min-w-0 text-sm";

/** Tells the styles of the whole layout how tall one of its panels is, as a variable. */
function useTall(name: `--${string}`) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const size = new ResizeObserver(() =>
      element.parentElement?.style.setProperty(name, `${element.offsetHeight}px`),
    );
    size.observe(element);
    return () => size.disconnect();
  }, [name]);
  return ref;
}

export function Playground() {
  const [source, setSource] = useState<Source>({ kind: "scenario", id: "support-bot" });
  const [budget, setBudget] = useState(2_000);
  const [toggles, setToggles] = useState<Toggles>(DEFAULT_TOGGLES);
  const [tab, setTab] = useState("decisions");
  const settledBudget = useDebounced(budget, BUDGET_DELAY_MS);
  const inputPanel = useTall("--input-tall");
  const answersPanel = useTall("--answers-tall");

  const health = useHealth();
  const enabled = health.isSuccess;
  const scenarios = useQuery({
    queryKey: ["scenarios"],
    queryFn: ({ signal }) => getScenarios(signal),
    enabled,
  });
  const scenario = useQuery({
    queryKey: ["scenario", source.id],
    queryFn: ({ signal }) => getScenario(source.id, signal),
    enabled: enabled && source.kind === "scenario",
  });
  const input = source.kind === "custom" ? source.input : scenario.data;

  const sent: Toggles = source.kind === "custom" ? { ...toggles, history_summary: false } : toggles;
  const result = useQuery({
    queryKey: ["assemble", source.id, settledBudget, sent],
    queryFn: ({ signal }) =>
      assemble(
        {
          ...(source.kind === "custom" ? { custom: source.input } : { scenario_id: source.id }),
          budget: settledBudget,
          toggles: sent,
        },
        signal,
      ),
    enabled,
    // The last result of the same prompt stays until the new one is there. That way the cards
    // are still on the page and can move to their new places.
    placeholderData: (last, query) => (query?.queryKey[1] === source.id ? last : undefined),
  });

  return (
    <Guide size="wide">
      <div className="mx-auto max-w-screen-2xl px-4 pt-10 pb-6 sm:px-6">
        <PageIntro eyebrow="Try it" title="Playground">
          <p>
            Move the budget and see which parts of the prompt stay, and whether the model still
            answers correctly.
          </p>
        </PageIntro>
        {health.isWakingUp && (
          <p role="status" className="mt-4 flex items-center gap-2 surface p-3.5 text-sm">
            <LoaderCircle className="size-4 shrink-0 animate-spin" aria-hidden="true" />
            Waking up the demo server… It sleeps when nobody uses it, and needs up to a minute.
          </p>
        )}
        {health.isError && (
          <div className="mt-4">
            <RequestError error={health.error} onRetry={() => void health.refetch()} />
          </div>
        )}
        <div className="relative">
          <GuideMark className="top-4" />
        </div>
        <Tabs
          value={tab}
          onValueChange={setTab}
          className="mt-8 gap-6 xl:grid xl:grid-cols-[19rem_minmax(0,1fr)_21rem] xl:gap-8"
        >
          {/* Outside the tabs, and always in view, so that you see the cards while the slider moves. */}
          <div className="surface sticky top-2 z-10 p-4 text-sm sm:top-19 budget-panel xl:col-start-1">
            <BudgetSlider budget={budget} onChange={setBudget} />
          </div>
          <TabsList className="h-10! w-full rounded-full p-1 xl:hidden *:rounded-full">
            <TabsTrigger value="input">Input</TabsTrigger>
            <TabsTrigger value="decisions">Decisions</TabsTrigger>
            <TabsTrigger value="answers">Answers</TabsTrigger>
          </TabsList>
          <TabsContent
            ref={inputPanel}
            value="input"
            forceMount
            className={`${PANEL} input-panel xl:col-start-1`}
          >
            <h2 className="sr-only">Input</h2>
            <InputPanel
              scenarios={scenarios}
              source={source}
              onSource={setSource}
              input={input}
              toggles={toggles}
              onToggles={setToggles}
            />
          </TabsContent>
          <TabsContent value="decisions" forceMount className={`${PANEL} xl:col-start-2`}>
            <h2 className="sr-only">Decisions</h2>
            <DecisionPanel key={source.id} result={result} input={input} />
          </TabsContent>
          <TabsContent
            ref={answersPanel}
            value="answers"
            forceMount
            className={`${PANEL} answers-panel xl:col-start-3`}
          >
            <h2 className="mb-3 text-base font-semibold">Answers</h2>
            {source.kind === "custom" ? (
              <LiveAnswers
                key={source.id}
                input={source.input}
                budget={settledBudget}
                toggles={sent}
              />
            ) : (
              <StoredAnswers
                scenarioId={source.id}
                scenario={scenario.data}
                budget={settledBudget}
                optionsChanged={!isDefault(toggles)}
                enabled={enabled}
              />
            )}
          </TabsContent>
        </Tabs>
      </div>
    </Guide>
  );
}
