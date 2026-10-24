"""What an endpoint adds to the handling of a failed query: the same for every kind of call made to it.

:func:`guarded` wraps any call to a live endpoint (a SELECT, an ASK, a CONSTRUCT, a schema read) with its overload
breaker and the note on its own engine's errors; :func:`fault_of` turns what that raises into the failure shared
with local queries (:mod:`ster.query_fault`). A new kind of call is one call to :func:`guarded`, and an improvement
to the handling is one edit here.
"""

from __future__ import annotations

from collections.abc import Callable

from . import live_breaker, live_engine_errors
from . import sparql_endpoint as endpoint
from .query_fault import QUERY_ERROR, Failure, failure
from .sparql_endpoint import EndpointSource


def guarded[T](source: EndpointSource, counts: bool, call: Callable[[], T]) -> T:
    """The result of *call*, made only if the endpoint is not being left alone, and counted for or against it.

    *counts* says whether a timeout means the endpoint cannot cope: true for a call that waited its full wait,
    false for a shorter one (a discovery question's own), which says little. A server error of the endpoint's
    own engine is raised with the note on it (see :mod:`ster.live_engine_errors`).
    """
    breaker = live_breaker.breaker_for(source)
    breaker.admit()
    try:
        answer = call()
    except endpoint.EndpointTimeout:
        breaker.timed_out() if counts else breaker.inconclusive()
        raise
    except endpoint.EndpointServerError as exc:
        breaker.inconclusive()
        raise live_engine_errors.failed(source, exc) from exc
    except endpoint.EndpointError:
        breaker.inconclusive()
        raise
    breaker.answered()
    live_engine_errors.answered(source)
    return answer


def fault_of(error: endpoint.EndpointError, *, generic: str = QUERY_ERROR) -> Failure:
    """*error* as a failure: the code it states (a timeout, a refusal), else *generic*, the asker's own name for it."""
    return failure(error.code or generic, str(error))
