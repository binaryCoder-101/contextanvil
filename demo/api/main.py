"""The demo's web server.

    uv run --group demo uvicorn demo.api.main:app --reload --port 8000

Then open http://localhost:8000/docs. Settings are environment variables; see ``README.md``.
"""

from __future__ import annotations

import gc
import importlib
import logging
import threading
from collections import OrderedDict
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, TypeVar

import anyio
from benchmarks.cost import Prices
from benchmarks.strategies import make_strategy
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sse_starlette import EventSourceResponse
from starlette.middleware.body_limit import RequestBodyLimitMiddleware
from starlette.middleware.gzip import GZipMiddleware

import contextanvil
from contextanvil import AssemblyResult
from contextanvil.compressors.summarize import Completion
from contextanvil.errors import BudgetInfeasibleError, InputError
from contextanvil.scorers.reranker import PairModel
from demo.api import guards
from demo.api.answers import ANSWERS_FILE, Answers
from demo.api.engine import Engine, load_demo_reranker
from demo.api.guards import MemoryRedis, RateLimiter, Redis, Reservation, SpendCap
from demo.api.live import (
    LiteLLMModel,
    LiveModel,
    LivePrompt,
    answer_all,
    cost_usd,
    explain,
    highest_cost,
)
from demo.api.logs import REQUEST_ID_HEADER, RequestLog, set_up_logging
from demo.api.scenarios import SCENARIO_DIR, load_scenarios, prompt_sample
from demo.api.schemas import (
    Answer,
    AssembleRequest,
    AssembleResponse,
    Counts,
    Health,
    LiveEvent,
    LiveRequest,
    Problem,
    PromptInput,
    PromptMessage,
    Scenario,
    ScenarioSummary,
    StoredAnswer,
    StrategyName,
    SweepRequest,
    SweepResponse,
    Toggles,
    Tool,
)
from demo.api.settings import MAX_ANSWER_TOKENS, Settings
from demo.api.sweep import sweep

logger = logging.getLogger("contextanvil.demo")

T = TypeVar("T")

MAX_KEPT_RESPONSES = 512
WORKERS = 4
"""How many prompts are built at the same time; more would only slow each other down."""
WARM_UP_BUDGET = 4000
SUMMARY_TOKENS = 200


@dataclass
class State:
    """Everything the endpoints share. Built once, when the server starts."""

    settings: Settings
    scenarios: dict[str, Scenario]
    summaries: list[ScenarioSummary]
    answers: Answers
    engine: Engine
    model: LiveModel
    spend: SpendCap
    custom_limit: RateLimiter
    sweep_limit: RateLimiter
    live_limit: RateLimiter
    scenario_limit: RateLimiter
    workers: anyio.CapacityLimiter
    kept: KeptResponses

    async def run(self, work: Callable[[], T]) -> T:
        """Do slow work in a thread, so that the server can answer others meanwhile."""
        return await anyio.to_thread.run_sync(work, limiter=self.workers)


KeptKey = tuple[str, int | None, Toggles]
"""Scenario, budget and switches. The budget is ``None`` for a sweep, which has all of them."""


class KeptResponses:
    """The most recently used responses for scenarios, as finished JSON."""

    def __init__(self, maxsize: int = MAX_KEPT_RESPONSES) -> None:
        self._maxsize = maxsize
        self._entries: OrderedDict[KeptKey, bytes] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: KeptKey) -> bytes | None:
        with self._lock:
            if key in self._entries:
                self._entries.move_to_end(key)
            return self._entries.get(key)

    def set(self, key: KeptKey, body: bytes) -> None:
        with self._lock:
            self._entries[key] = body
            self._entries.move_to_end(key)
            while len(self._entries) > self._maxsize:
                self._entries.popitem(last=False)


def connect_redis(settings: Settings) -> Redis:
    if settings.redis_url is None or settings.redis_token is None:
        logger.warning("no Redis: the daily spending limit starts again at every restart")
        return MemoryRedis()
    upstash: Any = importlib.import_module("upstash_redis.asyncio")
    return upstash.Redis(
        url=settings.redis_url,
        token=settings.redis_token.get_secret_value(),
        allow_telemetry=False,
    )


def assemble_or_422(
    state: State,
    prompt: PromptInput,
    budget: int,
    toggles: Toggles,
    summarize: Completion | None = None,
) -> AssemblyResult:
    """Build a prompt; input that cannot work becomes a 422 error with the library's reason."""
    try:
        return state.engine.assemble(prompt, budget, toggles, summarize)
    except (BudgetInfeasibleError, InputError) as exc:
        reason = "Budget too small: " if isinstance(exc, BudgetInfeasibleError) else ""
        raise HTTPException(422, f"{reason}{exc}") from exc


def response_body(result: AssemblyResult) -> bytes:
    response = AssembleResponse(
        report=result.report,
        messages=[PromptMessage.model_validate(m) for m in result.messages],
        tools=[Tool.model_validate(t) for t in result.tools],
    )
    return response.model_dump_json().encode()


def scenario_response(state: State, scenario: Scenario, budget: int, toggles: Toggles) -> bytes:
    key = (scenario.id, budget, toggles)
    body = state.kept.get(key)
    if body is None:
        body = response_body(assemble_or_422(state, scenario, budget, toggles))
        state.kept.set(key, body)
    return body


def sweep_response(state: State, prompt: PromptInput, toggles: Toggles) -> bytes:
    key = (prompt.id, None, toggles) if isinstance(prompt, Scenario) else None
    body = state.kept.get(key) if key else None
    if body is None:
        try:
            result = sweep(lambda budget: state.engine.assemble(prompt, budget, toggles).report)
        except InputError as exc:
            raise HTTPException(422, str(exc)) from exc
        body = result.model_dump_json().encode()
        if key:
            state.kept.set(key, body)
    return body


def summarize_scenario(engine: Engine, scenario: Scenario) -> ScenarioSummary:
    return ScenarioSummary(
        id=scenario.id,
        title=scenario.title,
        description=scenario.description,
        counts=Counts(
            history=len(scenario.history), docs=len(scenario.docs), tools=len(scenario.tools)
        ),
        tokens_full=engine.tokens_full(scenario),
    )


def warm_up(state: State) -> None:
    """Build each scenario once, with the reranker if there is one, before the first visitor."""
    for scenario in state.scenarios.values():
        scenario_response(state, scenario, WARM_UP_BUDGET, Toggles())
        if state.engine.models_loaded:
            state.engine.assemble(scenario, WARM_UP_BUDGET, Toggles(reranker=True))


class PaidSummary:
    """Writes the summary of a visitor's chat and notes what it cost."""

    def __init__(self, model: LiveModel, api_key: str) -> None:
        self._model, self._api_key = model, api_key
        self.started = False
        self.cost: float | None = None

    def __call__(self, messages: list[dict[str, Any]], max_tokens: int) -> str:
        self.started = True
        try:
            text, usage = self._model.complete(messages, max_tokens, self._api_key)
        except Exception as exc:
            logger.warning("summary failed", extra={"error": type(exc).__name__})
            raise RuntimeError(explain(exc)) from None  # this text ends up in the report
        self.cost = cost_usd(self._model.prices, usage)
        return text


@dataclass(frozen=True)
class Payer:
    """The key that pays for a model call. The spending limit is only for the server's key."""

    api_key: str
    own_key: bool


def find_payer(state: State, user_key: str | None) -> Payer:
    if user_key and user_key.strip():
        return Payer(user_key.strip(), own_key=True)
    server_key = state.settings.server_key
    if server_key is None or state.model.prices is None:  # an unknown price cannot be limited
        raise HTTPException(503, "This needs a model. Please send an API key of your own.")
    return Payer(server_key.get_secret_value(), own_key=False)


async def reserve(state: State, payer: Payer, usd: Callable[[Prices], float]) -> Reservation | None:
    """Set aside ``usd(prices)``, unless the visitor pays."""
    prices = state.model.prices
    if payer.own_key or prices is None:  # find_payer() uses the server's key only with prices
        return None
    return await state.spend.reserve(usd(prices))


async def build_custom(
    state: State,
    prompt: PromptInput,
    tokens: int,
    body: AssembleRequest | LiveRequest,
    payer: Payer | None,
) -> AssemblyResult:
    """Build the prompt of a visitor. Only a summary costs money, and only then is ``payer`` set."""
    summarize: Completion | None = None
    paid: PaidSummary | None = None
    reservation: Reservation | None = None
    if payer is not None:
        summarize = paid = PaidSummary(state.model, payer.api_key)
        # The instructions around the chat are well below 200 tokens.
        reservation = await reserve(
            state, payer, lambda p: (tokens + 200) * p.input + SUMMARY_TOKENS * p.output
        )
    try:
        return await state.run(
            lambda: assemble_or_422(state, prompt, body.budget, body.toggles, summarize)
        )
    finally:
        if reservation is not None and paid is not None:
            if not paid.started:
                await reservation.settle(0.0)
            elif paid.cost is not None:
                await reservation.settle(paid.cost)
            # Started, but no price: it failed or takes too long. The reserved amount stays.


def wants_summary(toggles: Toggles, prompt: PromptInput) -> bool:
    return toggles.history_summary and toggles.compression and bool(prompt.history)


def create_app(
    settings: Settings | None = None,
    *,
    load_reranker: Callable[[], PairModel | None] = load_demo_reranker,
    model: LiveModel | None = None,
    redis: Redis | None = None,
    scenario_dir: Path = SCENARIO_DIR,
    answers_file: Path = ANSWERS_FILE,
) -> FastAPI:
    """Create the server. The arguments replace models and services, for tests."""
    config = settings if settings is not None else Settings.from_env()
    set_up_logging()

    def build_state() -> State:
        scenarios = load_scenarios(scenario_dir)
        engine = Engine(config.tokenizer_model, load_reranker())
        state = State(
            settings=config,
            scenarios=scenarios,
            summaries=[summarize_scenario(engine, s) for s in scenarios.values()],
            answers=Answers.load(answers_file, scenarios),
            engine=engine,
            model=model if model is not None else LiteLLMModel(config.model),
            spend=SpendCap(
                redis if redis is not None else connect_redis(config), config.daily_spend_cap_usd
            ),
            custom_limit=RateLimiter(guards.CUSTOM_PER_MINUTE, 60),
            sweep_limit=RateLimiter(guards.CUSTOM_SWEEPS_PER_MINUTE, 60),
            live_limit=RateLimiter(guards.LIVE_PER_HOUR, 3600),
            scenario_limit=RateLimiter(guards.SCENARIO_PER_MINUTE, 60),
            workers=anyio.CapacityLimiter(WORKERS),
            kept=KeptResponses(),
        )
        warm_up(state)
        return state

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        app.state.demo = build_state()
        # Python regularly stops everything to look for unused objects. With all the model
        # libraries loaded that took 100 to 550 ms, in the middle of a visitor's request. What
        # exists now stays until the end anyway, so it is left out of that search.
        gc.collect()
        gc.freeze()
        logger.info("ready")
        yield
        gc.unfreeze()

    app = FastAPI(
        title="ContextAnvil demo API",
        version=contextanvil.__version__,
        description="Fit prompts into a token budget, and see what was kept and why.",
        lifespan=lifespan,
    )
    # The last one added runs first: CORS, then the log, then the size limit, then compression.
    app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)
    app.add_middleware(RequestBodyLimitMiddleware, max_body_size=guards.MAX_BODY_BYTES)
    app.add_middleware(RequestLog)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.allowed_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-User-Api-Key"],
        expose_headers=[REQUEST_ID_HEADER, "Retry-After"],
    )
    app.add_exception_handler(RequestValidationError, explain_invalid_request)
    add_endpoints(app)
    return app


async def explain_invalid_request(request: Request, exc: Exception) -> JSONResponse:
    """The first few problems as one sentence. FastAPI's own answer would repeat the input."""
    assert isinstance(exc, RequestValidationError)
    problems = [
        f"{'.'.join(str(part) for part in e['loc'][1:]) or 'request'}: {e['msg']}"
        for e in exc.errors()[:5]
    ]
    return JSONResponse({"detail": "; ".join(problems)}, status_code=422)


def get_state(request: Request) -> State:
    state: State = request.app.state.demo
    return state


Demo = Annotated[State, Depends(get_state)]
UserKey = Annotated[
    str | None,
    Header(description="Your own API key. Used for this request only; never logged or stored."),
]


def problems(*codes: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": Problem} for code in codes}


def add_endpoints(app: FastAPI) -> None:
    @app.get("/health")
    async def health(state: Demo) -> Health:
        return Health(
            status="ok",
            version=contextanvil.__version__,
            models_loaded=state.engine.models_loaded,
        )

    @app.get("/scenarios")
    async def list_scenarios(state: Demo) -> list[ScenarioSummary]:
        return state.summaries

    @app.get("/scenarios/{scenario_id}", responses=problems(404))
    async def get_scenario(state: Demo, scenario_id: str) -> Scenario:
        return find_scenario(state, scenario_id)

    @app.post(
        "/assemble", response_model=AssembleResponse, responses=problems(404, 413, 422, 429, 503)
    )
    async def assemble(
        request: Request, state: Demo, body: AssembleRequest, x_user_api_key: UserKey = None
    ) -> Response:
        """Build a prompt for a scenario or for your own input."""
        address = guards.client_address(request, state.settings.trusted_proxies)
        if body.custom is None:
            state.scenario_limit.check(address)
            scenario = find_scenario(state, str(body.scenario_id))
            content = await state.run(
                lambda: scenario_response(state, scenario, body.budget, body.toggles)
            )
            return Response(content, media_type="application/json")
        prompt = body.custom
        paid = wants_summary(body.toggles, prompt)
        payer = find_payer(state, x_user_api_key) if paid else None
        state.custom_limit.check(address)
        tokens = await state.run(lambda: guards.check_tokens(state.engine, prompt))
        result = await build_custom(state, prompt, tokens, body, payer)
        return Response(response_body(result), media_type="application/json")

    @app.post(
        "/assemble/sweep",
        response_model=SweepResponse,
        responses=problems(404, 413, 422, 429),
    )
    async def assemble_sweep(request: Request, state: Demo, body: SweepRequest) -> Response:
        """Build a prompt for every position of the budget slider, and return all reports."""
        address = guards.client_address(request, state.settings.trusted_proxies)
        prompt = body.custom
        if prompt is None:
            state.scenario_limit.check(address)
            prompt = find_scenario(state, str(body.scenario_id))
        else:
            state.sweep_limit.check(address)
            custom = prompt
            await state.run(lambda: guards.check_tokens(state.engine, custom))
        content = await state.run(lambda: sweep_response(state, prompt, body.toggles))
        return Response(content, media_type="application/json")

    @app.get("/scenarios/{scenario_id}/answers", responses=problems(404))
    async def get_scenario_answers(state: Demo, scenario_id: str) -> list[StoredAnswer]:
        """All stored answers of a scenario: each strategy at each budget step."""
        return state.answers.all(find_scenario(state, scenario_id).id)

    @app.get("/answers", responses=problems(404, 422))
    async def get_answer(
        state: Demo,
        scenario_id: str,
        budget: Annotated[int, Query(gt=0)],
        strategy: StrategyName,
    ) -> Answer:
        """The stored answer for the closest budget step."""
        return state.answers.get(find_scenario(state, scenario_id).id, strategy, budget)

    @app.post(
        "/answers/live",
        response_class=EventSourceResponse,
        responses={
            200: {
                "model": LiveEvent,
                "description": "Server-sent events. The data of each one is a LiveEvent.",
            },
            **problems(413, 422, 429, 503),
        },
    )
    async def live_answers(
        request: Request, state: Demo, body: LiveRequest, x_user_api_key: UserKey = None
    ) -> EventSourceResponse:
        """Ask a model with three prompts built from your own input, and stream the answers."""
        payer = find_payer(state, x_user_api_key)
        state.live_limit.check(guards.client_address(request, state.settings.trusted_proxies))
        prompt = body.custom
        tokens = await state.run(lambda: guards.check_tokens(state.engine, prompt))
        paid = wants_summary(body.toggles, prompt)
        fitted = await build_custom(state, prompt, tokens, body, payer if paid else None)
        baselines = await state.run(lambda: baseline_prompts(state.engine, prompt, body.budget))
        prompts = [
            *baselines,
            LivePrompt("contextanvil", fitted.messages, fitted.tools, fitted.total_tokens),
        ]
        reservation = await reserve(state, payer, lambda p: highest_cost(p, prompts))

        async def events() -> AsyncIterator[dict[str, str]]:
            spent, unknown = 0.0, False
            async for event in answer_all(state.model, prompts, payer.api_key):
                spent += event.cost_usd or 0.0
                unknown = unknown or event.error is not None
                yield {"data": event.model_dump_json(exclude_none=True)}
            # After an error the price is not known, so the reserved amount stays counted.
            if reservation is not None and not unknown:
                await reservation.settle(spent)

        return EventSourceResponse(events())


def find_scenario(state: State, scenario_id: str) -> Scenario:
    scenario = state.scenarios.get(scenario_id)
    if scenario is None:
        raise HTTPException(404, "There is no such scenario. GET /scenarios lists them.")
    return scenario


def baseline_prompts(engine: Engine, prompt: PromptInput, budget: int) -> list[LivePrompt]:
    """The same input without the library: everything, and cut off at the budget."""
    sample = prompt_sample(prompt)
    names: tuple[StrategyName, ...] = ("full", "truncate")
    prompts: list[LivePrompt] = []
    for name in names:
        strategy = make_strategy(name, engine.model, MAX_ANSWER_TOKENS, _no_encoder)
        built = strategy.assemble(sample, budget)
        prompts.append(LivePrompt(name, built.messages, built.tools, built.prompt_tokens))
    return prompts


def _no_encoder() -> Any:
    raise RuntimeError("the baselines use no embedding model")


app = create_app()
