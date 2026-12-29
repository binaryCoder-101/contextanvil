"use client";

import type { UseQueryResult } from "@tanstack/react-query";
import { Skeleton } from "@/components/ui/skeleton";
import { HAS_SERVER, type PromptInput, type ScenarioSummary, type Toggles } from "@/lib/api";
import { formatTokens, plural } from "@/lib/format";
import { CustomInput } from "./custom-input";
import { Options } from "./options";
import { RequestError } from "./request-error";
import type { Source } from "./use-report";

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
          <legend className="caps mb-3 flex w-full justify-between">
            Prompt <span aria-hidden="true">Tokens</span>
          </legend>
          <div className="divide-y overflow-hidden rounded-xl border bg-card">
            {scenarios.isError ? (
              <div className="p-2">
                <RequestError error={scenarios.error} onRetry={() => void scenarios.refetch()} />
              </div>
            ) : (
              (scenarios.data?.map((s) => (
                <label
                  key={s.id}
                  className="chosen-edge group block cursor-pointer px-4 py-2.5 transition-colors duration-300 hover:bg-secondary/50 has-checked:bg-secondary/70 has-focus-visible:ring-2 has-focus-visible:ring-ring has-focus-visible:ring-inset"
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
                    <span className="font-mono text-xs text-muted-foreground tabular-nums">
                      {formatTokens(s.tokens_full)}
                      <span className="sr-only"> tokens</span>
                    </span>
                  </span>
                  {/* Beside the cards there is only room for the text of the chosen one. */}
                  <span className="mt-1 block text-xs text-muted-foreground xl:hidden xl:group-has-checked:block">
                    {s.description}
                  </span>
                  <span className="mt-1 block text-xs text-muted-foreground">
                    {contents(s.counts)}
                  </span>
                </label>
              )) ??
              Array.from({ length: 4 }, (_, i) => (
                <Skeleton key={i} className="h-16 rounded-none" />
              )))
            )}
            {HAS_SERVER && (
              <CustomInput
                example={input}
                chosen={source.kind === "custom"}
                onSubmit={(own) =>
                  onSource({ kind: "custom", id: crypto.randomUUID(), input: own })
                }
              />
            )}
          </div>
        </fieldset>
      </div>
      <Options toggles={toggles} onChange={onToggles} isCustom={source.kind === "custom"} />
    </div>
  );
}
