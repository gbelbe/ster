"""Finding a name at an endpoint: the declared names first, then the instances, each bounded and told apart.

The declared names (classes, types, properties) are already known and cost nothing. The instances are looked for
with one pattern, a filter and a limit, only when the declared names do not answer or when a type was named; an
endpoint without index can scan for a long time, so the wait is short and a search that ran out of time says so
instead of answering as if nothing were called that.
"""

from __future__ import annotations

import difflib
import re
from typing import Any, Final

from . import sparql_endpoint as endpoint
from .live_source import ask
from .live_vocabulary import LiveFacts, facts_of
from .search_result import SearchResult
from .sparql_endpoint import EndpointSource

LIVE: Final = "live"
SEARCH_TIMEOUT_S: Final = (
    15.0  # a name is looked for while an agent waits, not for the minute a query may take
)
SEARCHED_DECLARED: Final = "the classes, types and properties the endpoint declares"
SEARCHED_BY_LABEL: Final = "the instances, by label"
INSTANCES_PART: Final = "the instances"
TYPES_PART: Final = "the types of the hits"
TYPES_TIMEOUT_S: Final = (
    8.0  # a hit is useful without its type, so this question is not waited for long
)
TYPE_ROWS_CAP: Final = 200  # types asked for all the hits at once
NO_LABEL_PREDICATE: Final = "no standard label predicate was found at the endpoint, so the instances cannot be searched by label"
SUGGESTIONS: Final = 3  # the closest declared names offered for a name that found nothing
_SUGGESTION_CUTOFF: Final = 0.7
_IRI: Final = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:[^\s<>\"{}|\\^`]*")
_TYPE = "type"


def _local_name(uri: str) -> str:
    return uri.rsplit("#", 1)[-1].rsplit("/", 1)[-1]


def _declared(facts: LiveFacts, needle: str) -> list[dict[str, str]]:
    """The declared names that contain *needle*, classes first, each once."""
    seen: dict[str, str] = {}
    for kind, names in (
        ("class", facts.classes),
        ("type", facts.types),
        ("property", facts.predicates),
    ):
        for uri in names or []:
            if needle in uri.lower():
                seen.setdefault(uri, kind)
    return [
        {"uri": uri, "label": _local_name(uri), "kind": kind, "source": "schema"}
        for uri, kind in seen.items()
    ]


def _type_named(facts: LiveFacts, within: str) -> str | None:
    """The type or class *within* names, by IRI or by local name; the text itself when it is an IRI."""
    known = [*(facts.classes or []), *facts.types]
    if within in known:
        return within
    named = [each for each in known if _local_name(each).lower() == within.lower()]
    if named:
        return named[0]
    return within if _IRI.fullmatch(within) else None


def _quoted(needle: str) -> str:
    return needle.replace("\\", "\\\\").replace('"', '\\"')


def _label_question(label: str, needle: str, within: str | None, limit: int) -> str:
    typed = f"?s a <{within}> . " if within else ""
    return (
        f"SELECT ?s ?l WHERE {{ {typed}?s <{label}> ?l . "
        f'FILTER(CONTAINS(LCASE(STR(?l)), "{_quoted(needle)}")) }} LIMIT {limit}'
    )


def search(source: EndpointSource, query: str, limit: int, within: str | None) -> SearchResult:
    """The declared names that match *query*, and when they do not answer (or a type was named), the instances
    whose label does. A blank query asks nothing, not even for the declared names."""
    needle = query.strip().lower()
    if not needle:
        return SearchResult([], LIVE, [], complete=True)
    try:
        facts = facts_of(source)
    except endpoint.EndpointError as exc:
        return SearchResult(
            [], LIVE, [], complete=False, not_read=[_missing(str(exc), "the endpoint")]
        )
    hits = _declared(facts, needle)
    searched = [SEARCHED_DECLARED]
    not_read: list[dict[str, str]] = []
    complete = False  # only a label search that ran in full, and was not cut, is
    if within is not None or not hits:
        found, asked, missing = _instances(source, facts, needle, limit, within)
        hits += found
        searched.append(asked)
        not_read += missing
        complete = not missing and len(found) < limit
    close = [] if hits else _close_names(facts, needle)
    return SearchResult(
        hits[:limit], LIVE, searched, complete=complete, not_read=not_read, did_you_mean=close
    )


def _close_names(facts: LiveFacts, needle: str) -> list[str]:
    """The local names the endpoint declares that *needle* nearly spells, closest first."""
    names = {
        _local_name(uri)
        for uri in [*(facts.classes or []), *facts.types, *(facts.predicates or [])]
    }
    by_lower = {name.lower(): name for name in names}
    close = difflib.get_close_matches(
        needle, list(by_lower), n=SUGGESTIONS, cutoff=_SUGGESTION_CUTOFF
    )
    return [by_lower[name] for name in close]


def _instances(
    source: EndpointSource, facts: LiveFacts, needle: str, limit: int, within: str | None
) -> tuple[list[dict[str, str]], str, list[dict[str, str]]]:
    """The instances labelled with *needle*, what was asked, and why they could not be had when they could not."""
    typed = None if within is None else _type_named(facts, within)
    asked = SEARCHED_BY_LABEL if typed is None else f"the instances of {typed}"
    if within is not None and typed is None:
        return [], asked, [_missing(f"{within} is not a type or class the endpoint declares")]
    if not facts.label_predicates:
        return [], asked, [_missing(NO_LABEL_PREDICATE)]
    text = _label_question(facts.label_predicates[0], needle, typed, limit)
    try:
        answer = ask(source, text, SEARCH_TIMEOUT_S)
    except endpoint.EndpointError as exc:
        return [], asked, [_missing(str(exc))]
    rows = [
        {"uri": uri, "label": label, "kind": "individual", "source": "endpoint"}
        for uri, label, *_ in answer.rows
    ]
    rows, untyped = _with_types(source, rows, typed)
    return rows, asked, untyped


def _with_types(
    source: EndpointSource, hits: list[dict[str, str]], known: str | None
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """*hits* with their type: the one searched within when there is one, else what one question about all of
    them says. When that question fails the hits are given without a type, and the failure is told."""
    if not hits:
        return hits, []
    if known is not None:
        return [{**hit, _TYPE: known} for hit in hits], []
    subjects = " ".join(f"<{hit['uri']}>" for hit in hits if _IRI.fullmatch(hit["uri"]))
    text = f"SELECT ?s ?t WHERE {{ VALUES ?s {{ {subjects} }} ?s a ?t }} LIMIT {TYPE_ROWS_CAP}"
    try:
        answer = ask(source, text, TYPES_TIMEOUT_S)
    except endpoint.EndpointError as exc:
        return hits, [_missing(str(exc), TYPES_PART)]
    types: dict[str, list[str]] = {}
    for subject, kind, *_ in answer.rows:
        types.setdefault(subject, []).append(kind)
    return [_typed(hit, types.get(hit["uri"], [])) for hit in hits], []


def _typed(hit: dict[str, str], kinds: list[str]) -> dict[str, Any]:
    """*hit* with its first type, and all of them when it has several."""
    if not kinds:
        return hit
    return {**hit, _TYPE: kinds[0], **({"types": kinds} if len(kinds) > 1 else {})}


def _missing(reason: str, part: str = INSTANCES_PART) -> dict[str, str]:
    return {"part": part, "reason": reason}
