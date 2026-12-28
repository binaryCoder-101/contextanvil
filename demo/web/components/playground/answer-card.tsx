import { CircleAlert, CircleCheck, CircleX } from "lucide-react";
import type { ReactNode } from "react";
import type { Strategy } from "@/lib/api";
import { formatCostPer1000, formatMs, formatTokens } from "@/lib/format";
import { STRATEGY_INFO } from "@/lib/strategies";

interface Props {
  strategy: Strategy;
  /** Whether the answer is right; undefined where nobody knows, as with a visitor's question. */
  correct?: boolean;
  promptTokens?: number | null;
  costUsd?: number | null;
  latencyMs?: number | null;
  problem?: string | null;
  children: ReactNode;
}

/** What the model answered to one strategy's prompt, and what the prompt cost. */
export function AnswerCard(props: Props) {
  const { strategy, correct, promptTokens, costUsd, latencyMs, problem, children } = props;
  const { label, description } = STRATEGY_INFO[strategy];
  const facts = [
    promptTokens != null && `${formatTokens(promptTokens)} tokens`,
    costUsd != null && `${formatCostPer1000(costUsd)} per 1,000 requests`,
    latencyMs != null && formatMs(latencyMs),
  ].filter((fact) => fact !== false);
  return (
    <article
      aria-label={label}
      data-strategy={strategy}
      className={`rounded-lg border p-3 ${strategy === "contextanvil" ? "border-brand" : ""}`}
    >
      <h3 className="flex items-center justify-between gap-2 font-medium">
        {label}
        {correct === true && (
          <span className="flex items-center gap-1 text-xs text-good">
            <CircleCheck className="size-4" aria-hidden="true" /> Correct
          </span>
        )}
        {correct === false && (
          <span className="flex items-center gap-1 text-xs text-critical">
            <CircleX className="size-4" aria-hidden="true" /> Wrong
          </span>
        )}
      </h3>
      <p className="text-xs text-muted-foreground">{description}</p>
      <div className="mt-2 text-sm break-words whitespace-pre-wrap">{children}</div>
      {problem && (
        <p className="mt-2 flex gap-1.5 text-sm">
          <CircleAlert className="mt-0.5 size-4 shrink-0 text-critical" aria-hidden="true" />
          {problem}
        </p>
      )}
      {facts.length > 0 && (
        <p className="mt-2 text-xs text-muted-foreground tabular-nums">{facts.join(", ")}</p>
      )}
    </article>
  );
}
