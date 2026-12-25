"""Run slow work (a model, an API call) with a time limit.

Python cannot kill a thread. When the limit passes we stop waiting, and the late call finishes
in the background with its result ignored. The threads are daemons, so they never keep the
program from exiting.

The work sees the caller's context variables, so spans it creates (for example of the call that
writes a summary) belong to the build that started it.
"""

from __future__ import annotations

import contextvars
import queue
import threading
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def _start(work: Callable[[], T]) -> tuple[threading.Thread, queue.SimpleQueue[Callable[[], T]]]:
    """Run ``work`` in a thread. The queue gets a function that returns or raises its outcome."""
    results: queue.SimpleQueue[Callable[[], T]] = queue.SimpleQueue()

    def run() -> None:
        try:
            value = work()
        except Exception as exc:
            error = exc

            def fail() -> T:
                raise error

            results.put(fail)
        else:
            results.put(lambda: value)

    context = contextvars.copy_context()
    thread = threading.Thread(
        target=lambda: context.run(run), name="contextanvil-worker", daemon=True
    )
    thread.start()
    return thread, results


class TimeLimit:
    """A time limit for one model that is called again and again.

    While a call that ran out of time is still busy in the background, new calls fail at once.
    Otherwise every build would add another thread to a model that is already too slow.

    Example:
        >>> TimeLimit(5.0).run(lambda: 1 + 1)
        2
    """

    def __init__(self, timeout_s: float) -> None:
        if timeout_s <= 0:
            raise ValueError("timeout_s must be positive")
        self.timeout_s = timeout_s
        self._late: threading.Thread | None = None

    def run(self, work: Callable[[], T]) -> T:
        """Return ``work()``, or raise ``TimeoutError``."""
        late = self._late
        if late is not None and late.is_alive():
            raise TimeoutError("an earlier call that ran out of time is still running")
        thread, results = _start(work)
        try:
            outcome = results.get(timeout=self.timeout_s)
        except queue.Empty:
            self._late = thread
            raise TimeoutError(f"no result within {self.timeout_s * 1e3:g} ms") from None
        return outcome()
