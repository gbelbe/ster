"""What a live endpoint holds, learnt by asking it to count.

The graph stays at the endpoint, so its vocabulary cannot be walked: three small aggregate queries ask for the
most used predicates, the most used types and the language tags, and the answer is remembered for a while (the
endpoint is somebody else's server, and counting is its heaviest work). Only the first two are essential; if the
languages cannot be listed the vocabulary is given without them.
"""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass

from . import sparql_endpoint as endpoint
from .sparql_endpoint import EndpointSource

TERM_CAP = 200  # terms asked for per list: the most used ones; an agent is shown far fewer
LANGUAGE_CAP = 50
LIFETIME_S = 600.0  # how long counts are trusted; a live graph moves, a vocabulary barely does
QUERY_TIMEOUT_S = 30.0

_PREDICATES = f"SELECT ?p (COUNT(*) AS ?n) WHERE {{ ?s ?p ?o }} GROUP BY ?p ORDER BY DESC(?n) LIMIT {TERM_CAP}"
_TYPES = (
    f"SELECT ?t (COUNT(*) AS ?n) WHERE {{ ?s a ?t }} GROUP BY ?t ORDER BY DESC(?n) LIMIT {TERM_CAP}"
)
_LANGUAGES = (
    'SELECT DISTINCT (LANG(?o) AS ?l) WHERE { ?s ?p ?o . FILTER(isLiteral(?o) && LANG(?o) != "") } '
    f"LIMIT {LANGUAGE_CAP}"
)


@dataclass(frozen=True)
class LiveFacts:
    """The counts a live endpoint gave."""

    predicates: Counter
    types: Counter
    languages: list[str]


_MEMORY: dict[tuple[str, str | None], tuple[float, LiveFacts]] = {}


def _now() -> float:
    return time.monotonic()


def forget_all() -> None:
    """Drop everything remembered (for tests, and for a session that changes endpoint)."""
    _MEMORY.clear()


def _key(source: EndpointSource) -> tuple[str, str | None]:
    return (source.url, source.login)


def known(source: EndpointSource) -> LiveFacts | None:
    """The counts remembered for *source* if they are still fresh; never asks the endpoint."""
    remembered = _MEMORY.get(_key(source))
    if remembered is None or _now() - remembered[0] >= LIFETIME_S:
        return None
    return remembered[1]


def facts_of(source: EndpointSource) -> LiveFacts:
    """The counts of *source*, asked for at most once per :data:`LIFETIME_S`.

    Raises :class:`~ster.sparql_endpoint.EndpointError` when the endpoint cannot count predicates or types.
    """
    remembered = known(source)
    if remembered is not None:
        return remembered
    facts = LiveFacts(
        predicates=_counts(source, _PREDICATES, "p"),
        types=_counts(source, _TYPES, "t"),
        languages=_languages(source),
    )
    _MEMORY[_key(source)] = (_now(), facts)
    return facts


def failure(exc: endpoint.EndpointError) -> dict[str, str]:
    """The answer an agent is given when the endpoint cannot be asked to count."""
    return {"error": "endpoint_error", "message": str(exc)}


def _counts(source: EndpointSource, text: str, column: str) -> Counter:
    answer = endpoint.query(source, text, QUERY_TIMEOUT_S)
    index = answer.columns.index(column)
    counted = answer.columns.index("n")
    return Counter({row[index]: int(row[counted]) for row in answer.rows})


def _languages(source: EndpointSource) -> list[str]:
    try:
        answer = endpoint.query(source, _LANGUAGES, QUERY_TIMEOUT_S)
    except endpoint.EndpointError:
        return []
    return sorted({row[0] for row in answer.rows if row[0]})
