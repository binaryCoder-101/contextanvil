/**
 * The only file that talks to the demo API. Its types are made from the API's own description
 * (`npm run types`), so a change in the API that breaks the site shows up as a type error.
 */
import type { components } from "./api-types";
import { readEvents } from "./sse";

type Schemas = components["schemas"];

export type AssembleRequest = Schemas["AssembleRequest"];
export type AssembleResponse = Schemas["AssembleResponse"];
export type Report = Schemas["Report"];
export type ItemDecision = Schemas["ItemDecision"];
export type Section = Schemas["Section"];
export type Toggles = Required<Schemas["Toggles"]>;
export type PromptInput = Schemas["PromptInput"];
export type Scenario = Schemas["Scenario"];
export type ScenarioSummary = Schemas["ScenarioSummary"];
export type StoredAnswer = Schemas["StoredAnswer"];
export type SweepRequest = Schemas["SweepRequest"];
export type SweepResponse = Schemas["SweepResponse"];
export type LiveEvent = Schemas["LiveEvent"];
export type LiveRequest = Schemas["LiveRequest"];
export type Strategy = LiveEvent["strategy"];

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");

/** A request that failed, with a message a visitor can read. `status` is 0 without an answer. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    /** Seconds to wait before trying again, if the API said so. */
    readonly retryAfter: number | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** The API's own words for a problem. A proxy in front of it may answer without JSON. */
async function problem(response: Response): Promise<ApiError> {
  let message = `The demo server answered with an error (${response.status}).`;
  try {
    const body: unknown = await response.json();
    if (typeof body === "object" && body !== null && "detail" in body) {
      if (typeof body.detail === "string") message = body.detail;
    }
  } catch {
    if (response.status === 413) message = "This input is too large for the demo.";
  }
  const seconds = Number(response.headers.get("Retry-After") ?? NaN);
  return new ApiError(message, response.status, Number.isFinite(seconds) ? seconds : null);
}

async function send(path: string, init: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(API_BASE_URL + path, init);
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError("The demo server can't be reached.", 0);
  }
  if (!response.ok) throw await problem(response);
  return response;
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  return (await (await send(path, { signal })).json()) as T;
}

function post(body: unknown, signal?: AbortSignal, headers: Record<string, string> = {}) {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json", ...headers },
    body: JSON.stringify(body),
    signal,
  } satisfies RequestInit;
}

export const getHealth = (signal?: AbortSignal) => getJson<Schemas["Health"]>("/health", signal);

export const getScenarios = (signal?: AbortSignal) =>
  getJson<ScenarioSummary[]>("/scenarios", signal);

export const getScenario = (id: string, signal?: AbortSignal) =>
  getJson<Scenario>(`/scenarios/${encodeURIComponent(id)}`, signal);

export async function assemble(
  request: AssembleRequest,
  signal?: AbortSignal,
): Promise<AssembleResponse> {
  return (await (await send("/assemble", post(request, signal))).json()) as AssembleResponse;
}

/** The reports for all positions of the budget slider. */
export async function sweep(request: SweepRequest, signal?: AbortSignal): Promise<SweepResponse> {
  return (await (await send("/assemble/sweep", post(request, signal))).json()) as SweepResponse;
}

/** All stored answers of an example: every strategy at every budget step. */
export const getAnswers = (id: string, signal?: AbortSignal) =>
  getJson<StoredAnswer[]>(`/scenarios/${encodeURIComponent(id)}/answers`, signal);

/** Answers written by a real model right now, piece by piece. `apiKey` is sent, never stored. */
export async function* streamAnswers(
  request: LiveRequest,
  apiKey: string,
  signal: AbortSignal,
): AsyncGenerator<LiveEvent> {
  const headers: Record<string, string> = apiKey ? { "X-User-Api-Key": apiKey } : {};
  const response = await send("/answers/live", post(request, signal, headers));
  if (!response.body) throw new ApiError("The demo server sent no answer.", response.status);
  for await (const data of readEvents(response.body)) yield JSON.parse(data) as LiveEvent;
}
