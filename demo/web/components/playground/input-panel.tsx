"use client";

import type { UseQueryResult } from "@tanstack/react-query";
import { Skeleton } from "@/components/ui/skeleton";
import type { PromptInput, ScenarioSummary, Toggles } from "@/lib/api";
import { formatTokens, plural } from "@/lib/format";
import { CustomInput } from "./custom-input";
import { Options } from "./options";
import { RequestError } from "./request-error";
import type { Source } from "./playground";

interface Props {
  scenarios: UseQueryResult<ScenarioSummary[]>;
  source: Source;
  onSource: (source: Source) => void;
  input: PromptInput | undefined;
  toggles: Toggles;
  onToggles: (toggles: Toggles) => void;
}

function contents({ history, docs, tools }: ScenarioSummary["counts"]): string {
  return [
    history && plural(history, "message"),
    docs && plural(docs, "document"),
    tools && plural(tools, "tool"),
  ]
    .filter(Boolean)
    .join(", ");
}

export function InputPanel(props: Props) {
  const { scenarios, source, onSource, input, toggles, onToggles } = props;
  return (
    <div className="space-y-8 xl:space-y-5">
      <div>
        <fieldset>
          <legend className="mb-3 font-medium">Prompt</legend>
          {scenarios.isError ? (
            <RequestError error={scenarios.error} onRetry={() => void scenarios.refetch()} />
          ) : (
            <div className="space-y-2 xl:space-y-1.5">
              {scenarios.data?.map((s) => (
                <label
                  key={s.id}
                  className="group block cursor-pointer rounded-xl border bg-card p-3.5 xl:py-2.5 transition-colors duration-300 hover:border-foreground/25 has-checked:border-brand/60 has-checked:bg-secondary has-focus-visible:ring-3 has-focus-visible:ring-ring/50"
                >
                  <input
                    type="radio"
                    name="scenario"
                    className="sr-only"
                    checked={source.kind === "scenario" && source.id === s.id}
                    onChange={() => onSource({ kind: "scenario", id: s.id })}
                  />
                  <span className="flex items-baseline justify-between gap-2">
                    <span className="font-medium">{s.title}</span>
                    <span className="text-xs text-muted-foreground tabular-nums">
                      {formatTokens(s.tokens_full)} tokens
                    </span>
                  </span>
                  {/* Beside the cards there is only room for the text of the chosen one. */}
                  <span className="mt-1 block text-xs text-muted-foreground xl:hidden xl:group-has-checked:block">
                    {s.description}
                  </span>
                  <span className="mt-1 block text-xs">{contents(s.counts)}</span>
                </label>
              )) ?? Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-24" />)}
            </div>
          )}
        </fieldset>
        <div className="mt-3 xl:mt-2">
          <CustomInput
            example={input}
            onSubmit={(own) => onSource({ kind: "custom", id: crypto.randomUUID(), input: own })}
          />
          {source.kind === "custom" && (
            <p className="mt-2 text-center text-xs text-muted-foreground">
              Your own prompt is shown.
            </p>
          )}
        </div>
      </div>
      <Options toggles={toggles} onChange={onToggles} isCustom={source.kind === "custom"} />
    </div>
  );
}
