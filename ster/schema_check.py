"""Names a query uses that the graph does not contain at all, and what was probably meant.

A query that returns nothing is most often a query with a misspelt predicate or class. Whether a name is
anywhere in the graph (as a subject, a predicate or an object) is a fact the graph can answer; comparing the
name with the lists of predicates and types would flag every perfectly good subject. This only ever advises:
when the check cannot be made (the engine fails, the source raises) the name is not reported.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

from .graph_source import GraphSource, bounded
from .live_vocabulary import LiveFacts
from .query_shaping import closest, query_terms

CHECK_TIMEOUT_S = 5.0


@dataclass(frozen=True)
class TermsCheck:
    """What checking a query's names found: those the graph has never heard of, and those that could not be checked."""

    unknown: list[dict[str, str]] = field(default_factory=list)
    unchecked: list[str] = field(default_factory=list)


def check_terms(
    source: GraphSource, query: str, prefixes: Mapping[str, str], known: Collection[str]
) -> TermsCheck:
    """The names *query* uses that appear nowhere in the graph (each with the closest of *known* when one resembles
    it), and the names the graph could not be asked about: a doubt is never reported as a finding, but it is told."""
    unknown: list[dict[str, str]] = []
    unchecked: list[str] = []
    held = bounded(source, CHECK_TIMEOUT_S)
    for term in query_terms(query, prefixes):
        present = _is_in_graph(held, term.iri)
        if present is None:
            unchecked.append(term.text)
        elif not present:
            entry = {"term": term.text}
            if suggestion := closest(term.text, known):
                entry["did_you_mean"] = suggestion
            unknown.append(entry)
    return TermsCheck(unknown, unchecked)


def unknown_terms(
    source: GraphSource, query: str, prefixes: Mapping[str, str], known: Collection[str]
) -> list[dict[str, str]]:
    """The names *query* uses that appear nowhere in the graph, each with the closest of *known* when one resembles it."""
    return check_terms(source, query, prefixes, known).unknown


def _is_in_graph(source: GraphSource, iri: str) -> bool | None:
    """True when *iri* is in the graph as a subject, a predicate or an object; None when that cannot be told."""
    ask = f"ASK {{ {{ <{iri}> ?p ?o }} UNION {{ ?s <{iri}> ?o }} UNION {{ ?s ?p <{iri}> }} }}"
    try:
        answer = source.run(ask, None, CHECK_TIMEOUT_S)
    except Exception:  # noqa: BLE001  # a check that cannot be made is not a finding
        return None
    if answer.result.error:
        return None
    return answer.result.rows == [["true"]]


def _namespace(iri: str) -> str:
    return iri.rsplit("#", 1)[0] + "#" if "#" in iri else iri.rsplit("/", 1)[0] + "/"


def _declared_names(facts: LiveFacts) -> set[str]:
    """Every IRI the endpoint declared: its classes, its types, its object properties."""
    return {*(facts.classes or []), *facts.types, *(facts.predicates or [])}


def check_declared(query: str, prefixes: Mapping[str, str], facts: LiveFacts) -> TermsCheck:
    """The names *query* uses compared with the names an endpoint declares: no question is asked to do it.

    A name is unknown only when the endpoint declares others in its namespace and neither the classes nor the
    object properties were left unread; otherwise it is unchecked, which is told but not held against the query.
    """
    declared = _declared_names(facts)
    spaces = {_namespace(each) for each in declared}
    held_back = facts.classes is None or facts.predicates is None
    known_text = [_text_of(each, prefixes) for each in declared]
    unknown: list[dict[str, str]] = []
    unchecked: list[str] = []
    for term in query_terms(query, prefixes):
        if term.iri in declared:
            continue
        if held_back or _namespace(term.iri) not in spaces:
            unchecked.append(term.text)
            continue
        entry = {"term": term.text}
        # compared as the declared names are written, so a name given as an <iri> is matched with its short form
        if suggestion := closest(_text_of(term.iri, prefixes), known_text):
            entry["did_you_mean"] = suggestion
        unknown.append(entry)
    return TermsCheck(unknown, unchecked)


def _text_of(iri: str, prefixes: Mapping[str, str]) -> str:
    """*iri* as a query writes it: with one of *prefixes* when one is its namespace, else as an ``<iri>``."""
    covering = [(prefix, space) for prefix, space in prefixes.items() if iri.startswith(space)]
    if not covering:
        return f"<{iri}>"
    prefix, namespace = max(
        covering, key=lambda each: len(each[1])
    )  # a nested namespace beats its parent
    return f"{prefix}:{iri[len(namespace) :]}"
