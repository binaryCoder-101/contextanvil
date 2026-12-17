"""Create the configured router, and run any router without letting it break a build."""

from __future__ import annotations

import queue
import threading

from contextanvil.config import DEFAULT_PROFILE, RoutingConfig
from contextanvil.routing.base import (
    Inventory,
    NoopRouter,
    RouteDecision,
    Router,
    default_decision,
)
from contextanvil.routing.embedding import EmbeddingRouter
from contextanvil.routing.rules import RuleRouter
from contextanvil.routing.zeroshot import ZeroShotRouter


def build_router(config: RoutingConfig) -> Router:
    """The router selected by ``config.router``. Model-based routers load their model here."""
    if config.router == "rules":
        return RuleRouter(config.rules, config.profiles)
    if config.router == "embedding":
        return EmbeddingRouter(
            config.examples,
            config.profiles,
            model_name=config.embedding_model,
            neighbors=config.neighbors,
        )
    if config.router == "zeroshot":
        return ZeroShotRouter(config.profiles, model_name=config.zeroshot_model)
    return NoopRouter()


def _call_with_timeout(
    router: Router, query: str, inventory: Inventory, timeout_s: float
) -> object:
    """Run the router in its own thread and stop waiting after ``timeout_s``.

    Python cannot kill a thread, so a late router finishes in the background and its answer is
    ignored. The thread is a daemon: it never keeps the program from exiting.
    """
    results: queue.SimpleQueue[tuple[object, Exception | None]] = queue.SimpleQueue()

    def work() -> None:
        try:
            results.put((router.route(query, inventory), None))
        except Exception as exc:
            results.put((None, exc))

    threading.Thread(target=work, name="contextanvil-router", daemon=True).start()
    try:
        value, error = results.get(timeout=timeout_s)
    except queue.Empty:
        raise TimeoutError(f"no decision within {timeout_s * 1e3:g} ms") from None
    if error is not None:
        raise error
    return value


def run_router(
    router: Router, query: str, inventory: Inventory, config: RoutingConfig
) -> tuple[RouteDecision, list[str]]:
    """Return ``(decision, warnings)``. Never raises.

    An exception, a timeout, a wrong return type or a low confidence gives the default profile
    and a warning. The built-in rule router runs directly, without a timeout: it takes
    microseconds, less than starting a thread.
    """
    try:
        if isinstance(router, NoopRouter | RuleRouter):
            decision: object = router.route(query, inventory)
        else:
            decision = _call_with_timeout(router, query, inventory, config.timeout_ms / 1e3)
        if not isinstance(decision, RouteDecision):
            raise TypeError(f"expected a RouteDecision, got {type(decision).__name__}")
    except Exception as exc:
        problem = f"{type(router).__name__} failed ({type(exc).__name__}: {exc})"
    else:
        if decision.profile == DEFAULT_PROFILE or decision.confidence >= config.min_confidence:
            return decision, []
        problem = (
            f"confidence {decision.confidence:.2f} for {decision.profile!r} is below "
            f"{config.min_confidence:g}"
        )
    return default_decision(f"fallback: {problem}"), [
        f"Routing used the default profile: {problem}."
    ]
