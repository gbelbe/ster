"""Leaving a live endpoint alone while it times out, so ster does not add to the load that is sinking it.

An endpoint that misses its wait on two queries in a row is overloaded or unwell, and every further query only
queues behind the ones it never gave up on. The breaker then refuses queries for a cool-down, saying so to the
agent, and lets a single probe through when it ends: an answer closes the breaker, a timeout opens it again.

It acts only on timeouts. An answer, a refused login, a bad query or a connection that cannot be made never
count, and a healthy endpoint is never held back. The two numbers can be changed in ``endpoint.json``
(``overload_after``, ``overload_cooldown_s``) or by the environment; ``overload_after`` of 0 switches it off.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from typing import Any, Final

from . import sparql_endpoint as endpoint
from .query_fault import ENDPOINT_OVERLOADED
from .sparql_endpoint import EndpointSource

DEFAULT_AFTER: Final = 2
DEFAULT_COOLDOWN_S: Final = 60.0
_ENV_AFTER: Final = "STER_LIVE_OVERLOAD_AFTER"
_ENV_COOLDOWN: Final = "STER_LIVE_OVERLOAD_COOLDOWN"
_KEY_AFTER: Final = "overload_after"
_KEY_COOLDOWN: Final = "overload_cooldown_s"


def _now() -> float:
    return time.monotonic()


class EndpointOverloaded(endpoint.EndpointError):
    """The endpoint is being left alone after timing out; nothing was sent to it."""

    code = ENDPOINT_OVERLOADED


class OverloadBreaker:
    """Counts consecutive timeouts of one endpoint and refuses its queries for *cooldown_s* once *after* is reached."""

    def __init__(self, after: int, cooldown_s: float, clock: Callable[[], float] = _now) -> None:
        self._after = after
        self._cooldown_s = cooldown_s
        self._clock = clock
        self._lock = threading.Lock()
        self._timeouts = 0
        self._opened_at: float | None = None
        self._probing = False

    def admit(self) -> None:
        """Let a query through, or raise :class:`EndpointOverloaded` when the endpoint is being left alone.

        When the cool-down is over exactly one query is admitted as a probe, and the others wait for its outcome.
        """
        with self._lock:
            if self._after <= 0 or self._opened_at is None:
                return
            remaining = self._cooldown_s - (self._clock() - self._opened_at)
            if remaining <= 0 and not self._probing:
                self._probing = True
                return
            raise EndpointOverloaded(self._refusal(max(remaining, 0.0)))

    def timed_out(self) -> None:
        """A query missed its full wait."""
        with self._lock:
            self._probing = False
            self._timeouts += 1
            if self._timeouts >= self._after:
                self._opened_at = self._clock()

    def answered(self) -> None:
        """A query was answered: the endpoint is well."""
        with self._lock:
            self._timeouts = 0
            self._opened_at = None
            self._probing = False

    def inconclusive(self) -> None:
        """A query ended without telling whether the endpoint copes (an error, a short wait): free a probe."""
        with self._lock:
            self._probing = False

    def _refusal(self, remaining: float) -> str:
        left = (
            f"for {remaining:.0f} s more" if remaining > 0 else "until its test query is answered"
        )
        return (
            f"The endpoint timed out on its last {self._timeouts} queries and is being left alone {left}. "
            "Do not retry: ask the user, or try again later with a smaller question."
        )


_breakers: dict[str, OverloadBreaker] = {}
_registry_lock = threading.Lock()


def breaker_for(source: EndpointSource) -> OverloadBreaker:
    """The breaker of *source*'s endpoint, made with the settings in force when it is first asked for."""
    with _registry_lock:
        if source.shown not in _breakers:
            _breakers[source.shown] = OverloadBreaker(
                overload_after(), overload_cooldown_s(), lambda: _now()
            )
        return _breakers[source.shown]


def reset_breakers() -> None:
    """Forget every endpoint's timeouts (tests, and a session that is opened afresh)."""
    with _registry_lock:
        _breakers.clear()


def overload_after() -> int:
    """How many timeouts in a row open the breaker; 0 switches it off."""
    return _setting(_ENV_AFTER, _KEY_AFTER, int, _is_count, DEFAULT_AFTER)


def overload_cooldown_s() -> float:
    """How long, in seconds, an open breaker refuses queries."""
    return float(_setting(_ENV_COOLDOWN, _KEY_COOLDOWN, float, _is_duration, DEFAULT_COOLDOWN_S))


def _is_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_duration(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and value > 0


def _setting(
    env: str,
    key: str,
    cast: Callable[[str], int | float],
    valid: Callable[[object], bool],
    default: float,
) -> Any:
    """The environment's value if usable, else the settings file's, else *default*."""
    try:
        from_env = cast(os.environ[env])
    except (KeyError, ValueError):
        from_env = None
    if from_env is not None and valid(from_env):
        return from_env
    saved = endpoint.saved_setting(key)
    return saved if valid(saved) else default
