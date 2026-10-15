"""Names a query uses that the graph does not contain at all, and what was probably meant.

A query that returns nothing is most often a query with a misspelt predicate or class. Whether a name is
anywhere in the graph (as a subject, a predicate or an object) is a fact the graph can answer; comparing the
name with the lists of predicates and types would flag every perfectly good subject. This only ever advises:
when the check cannot be made (the engine fails, the source raises) the name is not reported.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping

from .graph_source import GraphSource
from .query_shaping import closest, query_terms

_CHECK_TIMEOUT_S = 5.0


def unknown_terms(
    source: GraphSource, query: str, prefixes: Mapping[str, str], known: Collection[str]
) -> list[dict[str, str]]:
    """The names *query* uses that appear nowhere in the graph, each with the closest of *known* when one resembles it."""
    unknown: list[dict[str, str]] = []
    for term in query_terms(query, prefixes):
        if _is_in_graph(source, term.iri):
            continue
        entry = {"term": term.text}
        if suggestion := closest(term.text, known):
            entry["did_you_mean"] = suggestion
        unknown.append(entry)
    return unknown


def _is_in_graph(source: GraphSource, iri: str) -> bool:
    """True when *iri* is in the graph as a subject, a predicate or an object, and also when that cannot be told."""
    ask = f"ASK {{ {{ <{iri}> ?p ?o }} UNION {{ ?s <{iri}> ?o }} UNION {{ ?s ?p <{iri}> }} }}"
    try:
        answer = source.run(ask, None, _CHECK_TIMEOUT_S)
    except Exception:  # noqa: BLE001 - a check that cannot be made is not a finding
        return True
    return bool(answer.result.error) or answer.result.rows == [["true"]]
