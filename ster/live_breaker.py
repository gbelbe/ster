"""Leaving a live endpoint alone while it times out, so ster does not add to the load that is sinking it.

An endpoint that misses its wait on two queries in a row is overloaded or unwell, and every further query only
queues behind the ones it never gave up on. The breaker then refuses queries for a cool-down, saying so to the
agent, and lets a single probe through when it ends: an answer closes the breaker, a timeout opens it again.

Two things protect an endpoint that is struggling without being down. For a while after a timeout, a slow answer or a
canary that failed, only one query runs at a time: a second is refused at once, not queued behind the first. And
when the cool-down ends the first thing sent is not the caller's query, which may be another heavy one, but a
trivial test question of ster's own (see :mod:`ster.live_watch`).

It acts only on timeouts and slowness. An answer, a refused login, a bad query or a connection that cannot be made never
count, and a healthy endpoint is never held back. The two numbers can be changed in ``endpoint.json``
(``overload_after``, ``overload_cooldown_s``) or by the environment; ``overload_after`` of 0 switches it off.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

from . import sparql_endpoint as endpoint
from .query_fault import ENDPOINT_OVERLOADED
from .sparql_endpoint import EndpointSource

DEFAULT_AFTER: Final = 2
DEFAULT_COOLDOWN_S: Final = 60.0
SLOW_ANSWER_S: Final = (
    15.0  # an answer this late says the endpoint is struggling, though it did answer
)
WARY_FOR_S: Final = 120.0  # how long one query at a time lasts after a sign of trouble
_ENV_AFTER: Final = "STER_LIVE_OVERLOAD_AFTER"
_ENV_COOLDOWN: Final = "STER_LIVE_OVERLOAD_COOLDOWN"
_KEY_AFTER: Final = "overload_after"
_KEY_COOLDOWN: Final = "overload_cooldown_s"


_ONE_AT_A_TIME: Final = (
    "The endpoint has been slow, so only one query runs at a time and another is still running. "
    "Wait for it, then ask again: one question at a time."
)


STILL_BUSY: Final = (
    "The endpoint was tested after its cool-down and still did not answer a trivial question. "
    "Do not retry: ask the user, or try again later with a smaller question."
)


def _now() -> float:
    return time.monotonic()


class EndpointOverloaded(endpoint.EndpointError):
    """The endpoint is being left alone after timing out; nothing was sent to it."""

    code = ENDPOINT_OVERLOADED


@dataclass(frozen=True)
class _Rules:
    """The settings a breaker was made with: how many timeouts open it, for how long, and what tells the time."""

    after: int
    cooldown_s: float
    clock: Callable[[], float]


@dataclass
class _Caution:
    """One query at a time: until when it applies, and how many queries are running now."""

    until: float = 0.0
    running: int = 0


@dataclass
class _Hold:
    """How long an open breaker refuses, which is longer when the endpoint said how long (HTTP 429)."""

    seconds: float
    limited: bool = False


class OverloadBreaker:
    """Counts consecutive timeouts of one endpoint and refuses its queries for *cooldown_s* once *after* is reached."""

    def __init__(self, after: int, cooldown_s: float, clock: Callable[[], float] = _now) -> None:
        self._rules = _Rules(after, cooldown_s, clock)
        self._lock = threading.Lock()
        self._timeouts = 0
        self._opened_at: float | None = None
        self._probing = False
        self._caution = _Caution()
        self._hold = _Hold(cooldown_s)

    def admit(self) -> bool:
        """Let a query through, or raise :class:`EndpointOverloaded`; every admitted query is ended with :meth:`release`.

        True means the cool-down is over and this caller must first test the endpoint (:meth:`recovered` when it
        answers, :meth:`timed_out` when it does not): exactly one is sent, the others wait for its outcome. While the
        endpoint is wary of trouble a second query is refused at once instead of queued.
        """
        with self._lock:
            if self._rules.after > 0 and self._opened_at is not None:
                remaining = self._hold.seconds - (self._rules.clock() - self._opened_at)
                if remaining > 0 or self._probing:
                    raise EndpointOverloaded(self._refusal(max(remaining, 0.0)))
                self._probing = True
                self._caution.running += 1
                return True
            if (
                self._rules.after > 0
                and self._caution.running
                and self._rules.clock() < self._caution.until
            ):
                raise EndpointOverloaded(_ONE_AT_A_TIME)
            self._caution.running += 1
            return False

    def release(self) -> None:
        """An admitted query has ended, however it ended."""
        with self._lock:
            self._caution.running = max(0, self._caution.running - 1)

    def recovered(self) -> None:
        """The test question was answered: the endpoint is back, but still one query at a time for a while."""
        with self._lock:
            self._timeouts = 0
            self._opened_at = None
            self._probing = False
            self._hold.seconds = self._rules.cooldown_s
            self._hold.limited = False
            self._caution.until = self._rules.clock() + WARY_FOR_S

    def rate_limited(self, retry_after_s: float | None) -> None:
        """The endpoint said it is limiting this client: leave it alone as long as it asked, else for the cool-down."""
        with self._lock:
            self._probing = False
            self._timeouts = max(self._timeouts, self._rules.after)
            self._opened_at = self._rules.clock()
            self._hold.limited = True
            self._hold.seconds = max(self._rules.cooldown_s, retry_after_s or 0.0)

    def slow(self) -> None:
        """A query was answered, but late: do not send the next one beside it."""
        with self._lock:
            self._caution.until = self._rules.clock() + WARY_FOR_S

    def timed_out(self) -> None:
        """A query missed its full wait, or the endpoint could not answer a trivial one."""
        with self._lock:
            self._probing = False
            self._timeouts += 1
            self._caution.until = self._rules.clock() + WARY_FOR_S
            if self._timeouts >= self._rules.after:
                self._opened_at = self._rules.clock()

    def answered(self) -> None:
        """A query was answered: the endpoint is well."""
        with self._lock:
            self._timeouts = 0
            self._opened_at = None
            self._probing = False
            self._hold.seconds = self._rules.cooldown_s

    def inconclusive(self) -> None:
        """A query ended without telling whether the endpoint copes (an error, a short wait): free a probe."""
        with self._lock:
            self._probing = False

    def _refusal(self, remaining: float) -> str:
        left = (
            f"for {remaining:.0f} s more" if remaining > 0 else "until its test query is answered"
        )
        if self._hold.limited:
            return (
                f"The endpoint is limiting how often this client may ask (HTTP 429) and is being left alone {left}. "
                "Do not retry: ask the user, or try again later with a smaller question."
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
