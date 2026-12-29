"use client";

import { useQuery } from "@tanstack/react-query";
import { LoaderCircle } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { Guide, GuideMark } from "@/components/guide";
import { PageIntro } from "@/components/page-intro";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { getScenario, getScenarios, type Toggles } from "@/lib/api";
import { BudgetPanel } from "./budget-panel";
import { DecisionPanel } from "./decision-panel";
import { InputPanel } from "./input-panel";
import { LiveAnswers } from "./live-answers";
import { DEFAULT_TOGGLES, isDefault } from "./options";
import { RequestError } from "./request-error";
import { StoredAnswers } from "./stored-answers";
import { useHealth } from "./use-health";
import { type Source, useReport } from "./use-report";
import { useSliding } from "./use-sliding";

/** On a small screen one panel is shown at a time; on a large one all three, without tabs. */
const PANEL = "data-[state=inactive]:hidden xl:data-[state=inactive]:block min-w-0 text-sm";

/** Whether an element that stays at the top of the window, below the header, does so right now. */
function useStuck<T extends HTMLElement>(ref: RefObject<T | null>) {
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    // It sticks 76 pixels below the top. One pixel more, and it is cut as soon as it sticks.
    const seen = new IntersectionObserver(
      ([entry]) =>
        element.toggleAttribute("data-stuck", (entry?.boundingClientRect.top ?? 100) < 77),
      { rootMargin: "-77px 0px 0px 0px", threshold: 1 },
    );
    seen.observe(element);
    return () => seen.disconnect();
  }, [ref]);
}

/** Tells the styles of the whole layout how tall one of its panels is, as a variable. */
function useTall(name: `--${string}`) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const size = new ResizeObserver(() =>
      element
        .closest<HTMLElement>("[data-slot=tabs]")
        ?.style.setProperty(name, `${element.offsetHeight}px`),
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
  const [sliding, slide] = useSliding();
  const budgetPanel = useTall("--budget-tall");
  const inputPanel = useTall("--input-tall");
  const answersPanel = useTall("--answers-tall");
  useStuck(budgetPanel);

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

  const isCustom = source.kind === "custom";
  const sent = useMemo(
    () => (isCustom ? { ...toggles, history_summary: false } : toggles),
    [isCustom, toggles],
  );
  const { report, error, retry } = useReport(source, budget, sent, enabled);
  const onRetry = useCallback(() => void retry(), [retry]);
  const changeBudget = (next: number) => {
    setBudget(next);
    slide();
  };

  return (
    <Guide size="wide">
      <div className="mx-auto max-w-screen-2xl px-4 pt-10 pb-6 sm:px-6">
        <PageIntro
          compact
          eyebrow="Try it"
          title="Playground"
          after="Every token has to earn its place."
        >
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
          className="instrument mt-8 gap-6 xl:grid xl:grid-cols-[minmax(0,1fr)_21rem] xl:gap-8"
        >
          <div className="contents xl:block">
            {/* Outside the tabs, so that it stays while you switch between them. */}
            <div ref={budgetPanel} className="budget-panel sticky top-2 z-20 text-sm sm:top-19">
              <BudgetPanel budget={budget} onChange={changeBudget} report={report} />
            </div>
            <TabsList className="h-10! w-full rounded-full p-1 xl:hidden *:rounded-full">
              <TabsTrigger value="input">Input</TabsTrigger>
              <TabsTrigger value="decisions">Decisions</TabsTrigger>
              <TabsTrigger value="answers">Answers</TabsTrigger>
            </TabsList>
            <div className="contents xl:mt-8 xl:grid xl:grid-cols-[19rem_minmax(0,1fr)] xl:gap-8">
              <TabsContent
                ref={inputPanel}
                value="input"
                forceMount
                className={`${PANEL} input-panel`}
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
              <TabsContent value="decisions" forceMount className={PANEL}>
                <h2 className="sr-only">Decisions</h2>
                <DecisionPanel
                  key={source.id}
                  report={report}
                  calm={sliding}
                  error={error}
                  onRetry={onRetry}
                  input={input}
                  source={source}
                  toggles={sent}
                />
              </TabsContent>
            </div>
          </div>
          <TabsContent
            ref={answersPanel}
            value="answers"
            forceMount
            className={`${PANEL} answers-panel`}
          >
            <h2 className="mb-3 text-base font-semibold">Answers</h2>
            {source.kind === "custom" ? (
              <LiveAnswers key={source.id} input={source.input} budget={budget} toggles={sent} />
            ) : (
              <StoredAnswers
                scenarioId={source.id}
                scenario={scenario.data}
                budget={budget}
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
