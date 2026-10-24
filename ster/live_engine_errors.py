"""Telling an agent that an endpoint's own engine is failing, so it does not read that as a mistake in its SPARQL.

A live endpoint can answer a good query with a server error of its own (HTTP 500, "NOT YET IMPLEMENTED"). An
agent that takes it for a fault in the query keeps rewording the same shape. From the first such error the answer
says the engine failed and not the syntax; from the second in a row it suggests changing the structure.

The note only ever adds words: no query is refused because of it. An answer starts the count again; a timeout
or a client error neither counts nor clears it.
"""

from __future__ import annotations

import threading
from typing import Final

from . import sparql_endpoint as endpoint
from .sparql_endpoint import EndpointSource

_FIRST: Final = (
    "The endpoint's own engine failed (HTTP {status}). This is not a mistake in your SPARQL syntax."
)
_REPEATED: Final = (
    " It failed the same way again: changing ORDER BY, FILTER or VALUES is unlikely to help. "
    "Try one pattern per query, or leave out the `a <Type>` constraint and select by IRI pattern instead."
)

_counts: dict[str, int] = {}
_lock = threading.Lock()


def failed(
    source: EndpointSource, error: endpoint.EndpointServerError
) -> endpoint.EndpointServerError:
    """*error* with the note for the n-th server error in a row of *source*'s endpoint."""
    with _lock:
        _counts[source.shown] = _counts.get(source.shown, 0) + 1
        repeated = _counts[source.shown] > 1
    note = _FIRST.format(status=error.status) + (_REPEATED if repeated else "")
    return endpoint.EndpointServerError(f"{error} {note}", error.status)


def answered(source: EndpointSource) -> None:
    """*source*'s endpoint answered a query: its engine is well, so the count starts again."""
    with _lock:
        _counts.pop(source.shown, None)


def reset_counts() -> None:
    """Forget every endpoint's server errors (tests, and a session that is opened afresh)."""
    with _lock:
        _counts.clear()
