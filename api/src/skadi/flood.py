"""ASGI middleware: how many requests one caller may make in a minute, over all routes."""

import time
from collections.abc import Callable
from math import ceil

from fastapi import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from skadi.auth.throttle import caller_address
from skadi.config import Settings
from skadi.errors import problem
from skadi.logging import log

_WINDOW = 60.0
# The callers that are remembered. It bounds the memory when a flood comes from many networks.
_MOST_CALLERS = 10_000


class RequestLimit:
    """Refuses a caller above the limit before a route, a session, or the database is touched.

    It counts in memory, because one process serves the API. A restart forgets a minute at most.
    """

    def __init__(
        self, app: ASGIApp, settings: Settings, clock: Callable[[], float] = time.monotonic
    ) -> None:
        """Keep the downstream app and start without any caller."""
        self._app = app
        self._settings = settings
        self._clock = clock
        self._callers: dict[str, tuple[float, int]] = {}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Forward one call, or answer 429 with the time to wait."""
        if scope["type"] != "http" or not self._settings.requests_per_minute:
            await self._app(scope, receive, send)
            return
        wait = self._spend(caller_address(Request(scope), self._settings))
        if wait == 0:
            await self._app(scope, receive, send)
            return
        refused = problem(
            429, "too_many_requests", "Demasiados pedidos. Espera um pouco.", retry_after=wait
        )
        await refused(scope, receive, send)

    def _spend(self, caller: str) -> int:
        """Count one request. Return 0, or the seconds to wait when it is one too many."""
        now = self._clock()
        ends, count = self._callers.pop(caller, (now + _WINDOW, 0))
        if ends <= now:
            ends, count = now + _WINDOW, 0
        if len(self._callers) >= _MOST_CALLERS:
            del self._callers[next(iter(self._callers))]
        # The caller goes to the end, so the first one is the one that was quiet longest.
        self._callers[caller] = (ends, count + 1)
        most = self._settings.requests_per_minute
        if count < most:
            return 0
        if count == most:
            # Once in a window, so a flood does not fill the log.
            log("requests_blocked", kind="requests")
        return ceil(ends - now)
