import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, type LiveRequest, type Strategy, streamAnswers } from "@/lib/api";
import { formatWait } from "@/lib/format";
import { showToast } from "@/lib/toast";

export interface LiveAnswer {
  text: string;
  promptTokens?: number | null;
  costUsd?: number | null;
  latencyMs?: number | null;
  done: boolean;
  problem?: string | null;
}

export interface LiveState {
  running: boolean;
  /** The budget the answers were asked for; the slider may have moved since. */
  budget: number | null;
  answers: Partial<Record<Strategy, LiveAnswer>>;
  error: Error | null;
}

const EMPTY: LiveState = { running: false, budget: null, answers: {}, error: null };

function readable(error: unknown): Error {
  if (error instanceof ApiError && error.status === 429 && error.retryAfter !== null) {
    const wait = formatWait(error.retryAfter);
    return new Error(`You have used all live runs for now. Please try again in ${wait}.`);
  }
  if (error instanceof ApiError) return error;
  return new Error("The connection broke off before the answers were complete.");
}

/** Asks the model and collects the pieces of all answers as they arrive. */
export function useLiveAnswers() {
  const [state, setState] = useState<LiveState>(EMPTY);
  const current = useRef<AbortController | null>(null);

  useEffect(() => () => current.current?.abort(), []); // leaving the page stops the stream

  const run = useCallback(async (request: LiveRequest, apiKey: string) => {
    current.current?.abort();
    const controller = new AbortController();
    current.current = controller;
    setState({ ...EMPTY, running: true, budget: request.budget });
    let error: Error | null = null;
    try {
      for await (const event of streamAnswers(request, apiKey, controller.signal)) {
        setState((state) => {
          const last = state.answers[event.strategy] ?? { text: "", done: false };
          const answer: LiveAnswer = {
            ...last,
            text: last.text + (event.delta ?? ""),
            ...(event.done && {
              done: true,
              promptTokens: event.prompt_tokens,
              costUsd: event.cost_usd,
              latencyMs: event.latency_ms,
            }),
            ...(event.error && { done: true, problem: event.error }),
          };
          return { ...state, answers: { ...state.answers, [event.strategy]: answer } };
        });
      }
    } catch (caught) {
      error = readable(caught);
    }
    if (controller.signal.aborted) return; // a newer run owns the state now
    if (error) showToast(error.message);
    setState((state) => ({ ...state, running: false, error }));
  }, []);

  return { ...state, run };
}
