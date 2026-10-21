"""What a live endpoint holds, learnt by asking for names, never for counts.

The graph stays at the endpoint, so its vocabulary cannot be walked, and counting it is the heaviest thing one can
ask a store (on a virtual one, a full scan of the warehouse behind it). An agent needs to know what it can write,
not how much of it there is, so three kinds of small, bounded question are asked instead: which types exist, then,
for the first few of them, which predicates their instances carry (an Ontop-style store then unfolds one mapping,
not all of them). The answer is remembered for a while: the endpoint is somebody else's server.
"""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from . import sparql_endpoint as endpoint
from .live_source import LIVE_TIMEOUT_S
from .sparql_endpoint import EndpointSource

TERM_CAP = 200  # names asked for per list; an agent is shown far fewer
PROBED_TYPES = 8  # how many types are asked which predicates their instances carry
PROBE_WORKERS = 4  # how many of those questions are in flight at once
LIFETIME_S = 600.0  # how long names are trusted; a live graph moves, a vocabulary barely does

_IRI = re.compile(
    r"[A-Za-z][A-Za-z0-9+.-]*:[^\s<>\"{}|\\^`]*"
)  # an absolute IRI, writable as <iri>; not a blank node
_TYPES = f"SELECT DISTINCT ?t WHERE {{ ?s a ?t }} LIMIT {TERM_CAP}"
_ANY_PREDICATE = f"SELECT DISTINCT ?p WHERE {{ ?s ?p ?o }} LIMIT {TERM_CAP}"


@dataclass(frozen=True)
class LiveFacts:
    """The names a live endpoint gave, in the order it gave them."""

    predicates: list[str]
    types: list[str]


_MEMORY: dict[tuple[str, str | None], tuple[float, LiveFacts]] = {}


def _now() -> float:
    return time.monotonic()


def forget_all() -> None:
    """Drop everything remembered (for tests, and for a session that changes endpoint)."""
    _MEMORY.clear()


def _key(source: EndpointSource) -> tuple[str, str | None]:
    return (source.url, source.login)


def known(source: EndpointSource) -> LiveFacts | None:
    """The names remembered for *source* if they are still fresh; never asks the endpoint."""
    remembered = _MEMORY.get(_key(source))
    if remembered is None or _now() - remembered[0] >= LIFETIME_S:
        return None
    return remembered[1]


def facts_of(source: EndpointSource) -> LiveFacts:
    """The names of *source*, asked for at most once per :data:`LIFETIME_S`.

    Raises :class:`~ster.sparql_endpoint.EndpointError` when the endpoint cannot list its types or, with no type
    to ask about, its predicates.
    """
    remembered = known(source)
    if remembered is not None:
        return remembered
    types = _names(source, _TYPES)
    facts = LiveFacts(predicates=_predicates(source, types), types=types)
    _MEMORY[_key(source)] = (_now(), facts)
    return facts


def failure(exc: endpoint.EndpointError) -> dict[str, str]:
    """The answer an agent is given when the endpoint cannot be asked."""
    return {"error": "endpoint_error", "message": str(exc)}


def _names(source: EndpointSource, text: str) -> list[str]:
    answer = endpoint.query(source, text, LIVE_TIMEOUT_S)
    return [row[0] for row in answer.rows if row and row[0]]


def _own_types(types: list[str]) -> list[str]:
    """The types worth asking about: absolute IRIs, those of the reader's domain before the meta-vocabularies.

    An endpoint that infers its own schema lists ``rdf:Property``, ``owl:Class``, ``rdfs:Datatype`` and the like
    among its first types, and asking what their instances carry is the slowest question there is (every property
    of the graph) while telling an agent nothing about the domain. They are asked about only when the endpoint
    names nothing else.
    """
    from rdflib.namespace import OWL, RDF, RDFS, XSD  # noqa: PLC0415

    meta = tuple(str(namespace) for namespace in (RDF, RDFS, OWL, XSD))
    asked = [t for t in types if _IRI.fullmatch(t)]
    return ([t for t in asked if not t.startswith(meta)] or asked)[:PROBED_TYPES]


def _predicates_of(source: EndpointSource, each: str) -> list[str]:
    """The predicates carried by the instances of *each*; none when that type cannot be asked about."""
    try:
        return _names(
            source, f"SELECT DISTINCT ?p WHERE {{ ?s a <{each}> ; ?p ?o }} LIMIT {TERM_CAP}"
        )
    except endpoint.EndpointError:
        return []


def _predicates(source: EndpointSource, types: list[str]) -> list[str]:
    """The predicates carried by the instances of the first types, each type asked about on its own, together.

    A type that cannot be asked about is skipped (the others still tell); with no type at all the predicates
    are asked for directly. The answers are put back in the order the types were named.
    """
    if not types:
        return _names(source, _ANY_PREDICATE)
    asked = _own_types(types)
    with ThreadPoolExecutor(max_workers=PROBE_WORKERS) as pool:
        answers = list(pool.map(lambda each: _predicates_of(source, each), asked))
    found: dict[str, None] = {}
    for names in answers:
        found.update(dict.fromkeys(names))
    return list(found)
