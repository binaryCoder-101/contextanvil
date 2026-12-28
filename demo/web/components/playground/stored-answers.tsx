"use client";

import { useQueries } from "@tanstack/react-query";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { getAnswer, type Scenario } from "@/lib/api";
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

/** The answers a real model gave to an example, computed in advance for a few budgets. */
export function StoredAnswers({ scenarioId, scenario, budget, optionsChanged, enabled }: Props) {
  const answers = useQueries({
    queries: STRATEGIES.map((strategy) => ({
      queryKey: ["answer", scenarioId, budget, strategy],
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        getAnswer(scenarioId, budget, strategy, signal),
      enabled,
      // While the slider moves, the last answers of the same example stay in place.
      placeholderData: <T,>(last: T, query?: { queryKey: readonly unknown[] }) =>
        query?.queryKey[1] === scenarioId ? last : undefined,
    })),
  });
  const failed = answers.filter((a) => a.isError);
  const first = answers.find((a) => a.data)?.data;

  return (
    <div className="space-y-3">
      {first && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-muted-foreground">Model: {first.model}</span>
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
      {failed[0]?.error && (
        <RequestError
          error={failed[0].error}
          onRetry={() => failed.forEach((a) => void a.refetch())}
        />
      )}
      {STRATEGIES.map((strategy, i) => {
        const { data, isError } = answers[i] ?? {};
        if (isError) return null;
        if (!data) return <Skeleton key={strategy} className="h-32" />;
        return (
          <AnswerCard
            key={strategy}
            strategy={strategy}
            correct={data.correct}
            promptTokens={data.prompt_tokens}
            costUsd={data.cost_usd}
            latencyMs={data.latency_ms}
          >
            {data.answer}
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
