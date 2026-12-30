"use client";

import { useQuery } from "@tanstack/react-query";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { getAnswers, type Scenario } from "@/lib/api";
import { nearestStep } from "@/lib/budget";
import { formatTokens } from "@/lib/format";
import { STRATEGIES } from "@/lib/strategies";
import { AnswerCard } from "./answer-card";
import { RequestError } from "./request-error";

interface Props {
  scenarioId: string;
  scenario: Scenario | undefined;
  budget: number;
  /** Whether an option differs from the settings the answers were computed with. */
  optionsChanged: boolean;
  enabled: boolean;
}

/**
 * The answers a real model gave to an example, computed in advance for a few budgets. All of them
 * are loaded at once, so that the right ones are there while the slider moves.
 */
export function StoredAnswers({ scenarioId, scenario, budget, optionsChanged, enabled }: Props) {
  const { data, error, refetch } = useQuery({
    queryKey: ["answers", scenarioId],
    queryFn: ({ signal }) => getAnswers(scenarioId, signal),
    enabled,
  });
  const step = nearestStep(budget, data?.map((a) => a.budget_step) ?? []);
  const answers = data?.filter((a) => a.budget_step === step);
  const first = answers?.[0];

  return (
    <div className="space-y-3">
      {first && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-pretty text-muted-foreground">
            Recorded with {first.model}. The library works with any model.
          </span>
          {first.budget_step !== budget && (
            <Badge variant="outline">
              answer computed at {formatTokens(first.budget_step)} tokens
            </Badge>
          )}
          {optionsChanged && <Badge variant="outline">computed with the default options</Badge>}
          {first.placeholder && <Badge variant="outline">sample text, not a real answer</Badge>}
        </div>
      )}
      {scenario && (
        <p className="text-sm">
          <span className="text-muted-foreground">Question: </span>
          {scenario.query}
          <span className="mt-1 block">
            <span className="text-muted-foreground">Right answer: </span>
            <Expected expected={scenario.expected} />
          </span>
        </p>
      )}
      {error && <RequestError error={error} onRetry={() => void refetch()} />}
      {STRATEGIES.map((strategy) => {
        const answer = answers?.find((a) => a.strategy === strategy);
        if (!answer) return error ? null : <Skeleton key={strategy} className="h-32" />;
        return (
          <AnswerCard
            key={strategy}
            strategy={strategy}
            correct={answer.correct}
            promptTokens={answer.prompt_tokens}
            costUsd={answer.cost_usd}
            latencyMs={answer.latency_ms}
          >
            {answer.answer}
          </AnswerCard>
        );
      })}
    </div>
  );
}

/** Of a tool call, every argument comes with the values that count as right; "" means optional. */
function Expected({ expected }: { expected: Scenario["expected"] }) {
  if (typeof expected === "string") return expected;
  const args = Object.entries(expected.arguments)
    .filter(([, accepted]) => !accepted.includes(""))
    .map(([name, accepted]) => `${name}: ${accepted.map((v) => JSON.stringify(v)).join(" or ")}`);
  return `${expected.tool_name}(${args.join(", ")})`;
}
