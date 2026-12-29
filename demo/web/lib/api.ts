/**
 * The only file that loads what the playground shows. Its types are made from the demo API's own
 * description (`npm run types`), so a change in the API that breaks the site shows up as a type error.
 *
 * There are two ways to run the site:
 *
 * - **Without a server** (the default): everything about the examples was stored in advance by
 *   `demo/api/export_examples.py`, and the site only loads files.
 * - **With the demo API**, if `NEXT_PUBLIC_API_BASE_URL` is its address. Visitors can then also
 *   paste a prompt of their own and ask a model live.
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

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").replace(/\/+$/, "");

/** Whether the site can ask the demo API. If not, it has the stored examples only. */
export const HAS_SERVER = API_BASE_URL !== "";

/** Made by `scripts/copy-data.mjs` before every build. */
const STORED = "/data/examples";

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
  let message = HAS_SERVER
    ? `The demo server answered with an error (${response.status}).`
    : `This example could not be loaded (error ${response.status}).`;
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
    response = await fetch((HAS_SERVER ? API_BASE_URL : STORED) + path, init);
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError(
      HAS_SERVER ? "The demo server can't be reached." : "The example could not be loaded.",
      0,
    );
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

/** Whether everything is ready. Files are always ready; a server may have to wake up first. */
export async function getHealth(signal?: AbortSignal): Promise<true> {
  if (HAS_SERVER) await getJson<Schemas["Health"]>("/health", signal);
  return true;
}

export const getScenarios = (signal?: AbortSignal) =>
  getJson<ScenarioSummary[]>(HAS_SERVER ? "/scenarios" : "/scenarios.json", signal);

export const getScenario = (id: string, signal?: AbortSignal) =>
  getJson<Scenario>(
    HAS_SERVER ? `/scenarios/${encodeURIComponent(id)}` : `/${id}/scenario.json`,
    signal,
  );

/** Needs the demo API. */
export async function assemble(
  request: AssembleRequest,
  signal?: AbortSignal,
): Promise<AssembleResponse> {
  return (await (await send("/assemble", post(request, signal))).json()) as AssembleResponse;
}

const SWITCHES = ["reranker", "tool_retrieval", "compression", "history_summary"] as const;

/** The file with the reports for these options; `name_of` in `export_examples.py` has the same rule. */
export function storedName(toggles: Toggles): string {
  // Without shortening there is no summary either, so only one of the two is stored.
  const on = SWITCHES.filter(
    (name) => toggles[name] && (name !== "history_summary" || toggles.compression),
  );
  return [...on, toggles.ordering].join("-");
}

/** The reports for all positions of the budget slider. */
export async function sweep(
  request: SweepRequest & { toggles: Toggles },
  signal?: AbortSignal,
): Promise<SweepResponse> {
  if (!HAS_SERVER) {
    return getJson(`/${request.scenario_id}/${storedName(request.toggles)}.json`, signal);
  }
  return (await (await send("/assemble/sweep", post(request, signal))).json()) as SweepResponse;
}

/** All stored answers of an example: every strategy at every budget step. */
export const getAnswers = (id: string, signal?: AbortSignal) =>
  getJson<StoredAnswer[]>(
    HAS_SERVER ? `/scenarios/${encodeURIComponent(id)}/answers` : `/${id}/answers.json`,
    signal,
  );

/** The shortened texts of a stored example, by section, id and size. */
export type ShortTexts = Record<string, string | PromptTool>;
export type PromptTool = Schemas["Tool"];

/** Only without a server; with one, they are in the finished prompt that `assemble` returns. */
export const getShortTexts = (id: string, signal?: AbortSignal) =>
  getJson<ShortTexts>(`/${id}/texts.json`, signal);

/**
 * Answers written by a real model right now, piece by piece. Needs the demo API. `apiKey` is sent,
 * never stored.
 */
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
