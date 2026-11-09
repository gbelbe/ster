"""What an endpoint adds to the handling of a failed query: the same for every kind of call made to it.

:func:`guarded` wraps any call to a live endpoint (a SELECT, an ASK, a CONSTRUCT, a schema read) with its overload
breaker and the note on its own engine's errors; :func:`fault_of` turns what that raises into the failure shared
with local queries (:mod:`ster.query_fault`). A new kind of call is one call to :func:`guarded`, and an improvement
to the handling is one edit here.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from . import live_breaker, live_engine_errors, live_watch
from . import sparql_endpoint as endpoint
from .query_fault import QUERY_ERROR, Failure, failure
from .sparql_endpoint import EndpointSource


def guarded[T](source: EndpointSource, counts: bool, call: Callable[[float], T], wait: float) -> T:
    """The result of *call*, made only if the endpoint is not being left alone, and counted for or against it.

    *call* takes the wait it may use; *wait* is the one the caller asks for. *counts* says whether a timeout means
    the endpoint cannot cope: true for a call that waited its full wait, false for a shorter one (a discovery
    question's own), which says little. A call that counts is not cut at *wait*: while the endpoint answers a
    trivial question it is given time up to a ceiling (see :mod:`ster.live_watch`). A server error of the
    endpoint's own engine is raised with the note on it (see :mod:`ster.live_engine_errors`).
    """
    breaker = live_breaker.breaker_for(source)
    if breaker.admit():
        _test_endpoint(source, breaker)
    started = time.monotonic()
    try:
        answer = live_watch.run(source, call) if counts else call(wait)
    except live_watch.QueryTooHeavy:
        breaker.inconclusive()  # the endpoint kept answering: the query was the problem
        raise
    except endpoint.EndpointTimeout:
        breaker.timed_out() if counts else breaker.inconclusive()
        raise
    except endpoint.EndpointRateLimited as exc:
        breaker.rate_limited(exc.retry_after_s)
        raise
    except endpoint.EndpointServerError as exc:
        breaker.inconclusive()
        raise live_engine_errors.failed(source, exc) from exc
    except endpoint.EndpointError:
        breaker.inconclusive()
        raise
    finally:
        breaker.release()
    breaker.answered()
    if time.monotonic() - started >= live_breaker.SLOW_ANSWER_S:
        breaker.slow()
    live_engine_errors.answered(source)
    return answer


def _test_endpoint(source: EndpointSource, breaker: live_breaker.OverloadBreaker) -> None:
    """The cool-down is over: ask the endpoint a trivial question before anything of the caller's is sent."""
    if live_watch.responsive(source):
        breaker.recovered()
        return
    breaker.timed_out()
    breaker.release()
    raise live_breaker.EndpointOverloaded(live_breaker.STILL_BUSY)


def fault_of(error: endpoint.EndpointError, *, generic: str = QUERY_ERROR) -> Failure:
    """*error* as a failure: the code it states (a timeout, a refusal), else *generic*, the asker's own name for it."""
    return failure(error.code or generic, str(error))
