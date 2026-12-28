"use client";

import { LoaderCircle, Play } from "lucide-react";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { PromptInput, Toggles } from "@/lib/api";
import { formatTokens } from "@/lib/format";
import { LIVE_STRATEGIES } from "@/lib/strategies";
import { AnswerCard } from "./answer-card";
import { RequestError } from "./request-error";
import { useLiveAnswers } from "./use-live-answers";

interface Props {
  input: PromptInput;
  budget: number;
  toggles: Toggles;
}

/** For a visitor's own prompt: a real model answers three versions of it, live. */
export function LiveAnswers({ input, budget, toggles }: Props) {
  const [apiKey, setApiKey] = useState("");
  const live = useLiveAnswers();
  const run = () => void live.run({ custom: input, budget, toggles }, apiKey.trim());

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        Ask a real model with three versions of your prompt: ContextAnvil, cut off, and everything.
      </p>
      <Button className="w-full" onClick={run} disabled={live.running}>
        {live.running ? <LoaderCircle className="animate-spin" /> : <Play />}
        {live.running ? "Running…" : "Run live"}
      </Button>
      <details className="text-sm">
        <summary className="w-fit cursor-pointer rounded text-muted-foreground hover:text-foreground">
          Use your own OpenAI key
        </summary>
        <label htmlFor="api-key" className="mt-2 block">
          API key
        </label>
        <Input
          id="api-key"
          type="password"
          autoComplete="off"
          value={apiKey}
          onChange={(event) => setApiKey(event.target.value)}
          aria-describedby="api-key-help"
          className="mt-1"
        />
        <p id="api-key-help" className="mt-1 text-xs text-muted-foreground">
          It is sent to the demo server with this request only, and gone when you close the page.
        </p>
      </details>
      {live.error && <RequestError error={live.error} onRetry={run} />}
      {live.budget !== null && live.budget !== budget && (
        <Badge variant="outline">answered at {formatTokens(live.budget)} tokens</Badge>
      )}
      {LIVE_STRATEGIES.map((strategy) => {
        const answer = live.answers[strategy];
        if (!answer && !live.running) return null;
        return (
          <AnswerCard
            key={strategy}
            strategy={strategy}
            promptTokens={answer?.promptTokens}
            costUsd={answer?.costUsd}
            latencyMs={answer?.latencyMs}
            problem={answer?.problem}
          >
            {answer?.text}
            {live.running && !answer?.done && (
              <span className="text-muted-foreground">{answer?.text ? " …" : "Waiting…"}</span>
            )}
          </AnswerCard>
        );
      })}
    </div>
  );
}
