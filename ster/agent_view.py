"""What a model is given of a SPARQL answer and of the vocabulary: the policy, not the cutting.

``query_shaping`` knows how to cut; this module decides how much. Every row and every term lands in a model's
context window, so the numbers are small and the answer says how to ask for the rest. They live here, in one
place, so a different audience (a bigger budget, another model) is a different set of numbers and not a different
code path. Nothing here knows a protocol: the MCP adapter chooses to apply it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Final

from .query_shaping import Window, compress_uris, top_n

AGENT_ROW_LIMIT: Final = 25  # rows of a SELECT in a first answer: enough to see its shape
AGENT_ROW_LIMIT_MAX: Final = 1000  # the most a model may ask for in one call
AGENT_PREDICATES: Final = 30  # most-used predicates in a first vocabulary
AGENT_TYPES: Final = 15  # most-used types in a first vocabulary
AGENT_LINKS: Final = 40  # links between types, those of the types that hold data first
AGENT_ATTRIBUTES: Final = 40  # properties whose value is a literal, likewise
AGENT_CLASSES: Final = 30  # declared classes, by name

_PREDICATES: Final = "predicates"
_TYPES: Final = "types"
_NAMESPACES: Final = "namespaces"
_CLASSES: Final = "classes"


def agent_window(limit: int | None, offset: int | None) -> Window:
    """The rows a model gets: what it asked for, or the first page; never more than the maximum."""
    asked = AGENT_ROW_LIMIT if limit is None else limit
    return Window.of(asked, offset or 0, AGENT_ROW_LIMIT_MAX)


def shape_answer(payload: dict[str, Any], prefixes: Mapping[str, str]) -> dict[str, Any]:
    """*payload* with its URIs written as prefixed names, and the table of the prefixes that were used.

    The rows are already the window a model gets (``sparql_payload`` applied it), and carry their own paging keys;
    what is left to do for a model is to write them short.
    """
    rows, used = compress_uris(payload["rows"], prefixes)
    out = {**payload, "rows": rows}
    if used:
        out["prefixes"] = used
    return out


def shape_hits(hits: Sequence[Mapping[str, Any]], prefixes: Mapping[str, str]) -> dict[str, Any]:
    """Search hits with their URIs, and the types of the instances, written as prefixed names, and the table of
    the prefixes that were used."""
    rows, used = compress_uris(
        [[hit["uri"], hit.get("type", ""), *hit.get(_TYPES, [])] for hit in hits], prefixes
    )
    shaped = [_hit_written_short(hit, row) for hit, row in zip(hits, rows, strict=True)]
    return {"results": shaped, "prefixes": used} if used else {"results": shaped}


def _hit_written_short(hit: Mapping[str, Any], row: Sequence[str]) -> dict[str, Any]:
    """*hit* with the names of *row* (its address, then its type, then all its types) in place of its own."""
    written = {**hit, "uri": row[0]}
    if "type" in hit:
        written["type"] = row[1]
    if _TYPES in hit:
        written[_TYPES] = list(row[2:])
    return written


def unsent_prefixes(used: Mapping[str, str], sent: Mapping[str, str]) -> dict[str, str]:
    """The prefixes in *used* that *sent* does not already hold, for a session that was told those earlier."""
    return {
        prefix: namespace for prefix, namespace in used.items() if sent.get(prefix) != namespace
    }


def shape_vocabulary(
    vocabulary: dict[str, Any], predicates: int | None, types: int | None
) -> dict[str, Any]:
    """The vocabulary a model reads before composing a query: the most relevant terms, as names.

    Each term is the name a query writes (a prefixed name, or an ``<iri>`` when no prefix is bound); the order is
    the relevance, no count is given. A list that was cut says how many terms it left out. A failure is passed on
    as it is.
    """
    if "error" in vocabulary:
        return vocabulary
    unread = (
        vocabulary[_PREDICATES] is None
    )  # the predicates could not be read: told as unknown, not as none
    kept_predicates, more_predicates = top_n(vocabulary[_PREDICATES] or [], predicates)
    kept_types, more_types = top_n(vocabulary[_TYPES], types)
    out = {key: value for key, value in vocabulary.items() if key not in _CUT_KEYS}
    out[_PREDICATES] = None if unread else _names(kept_predicates)
    out[_TYPES] = _names(kept_types)
    if more_predicates:
        out["predicates_more"] = more_predicates
    if more_types:
        out["types_more"] = more_types
    out.update(_cut_sections(vocabulary))
    out[_NAMESPACES] = _namespaces_in_use(vocabulary[_NAMESPACES], out)
    return out


# The sections an endpoint (or a file) adds to a vocabulary, and how many of each a first answer holds; a section
# that was cut says what it left out, and one that could not be read stays unknown (None), not empty.
_SECTION_CAPS: Final = {
    "links": AGENT_LINKS,
    "attributes": AGENT_ATTRIBUTES,
    "classes": AGENT_CLASSES,
}
_CUT_KEYS: Final = (_PREDICATES, _TYPES, _NAMESPACES, *_SECTION_CAPS)


def _cut_sections(vocabulary: dict[str, Any]) -> dict[str, Any]:
    """The capped sections of *vocabulary*: classes as names, each with a ``<section>_more`` count when it was cut."""
    cut: dict[str, Any] = {}
    for key, cap in _SECTION_CAPS.items():
        if key not in vocabulary:
            continue
        entries = vocabulary[key]
        if entries is None:
            cut[key] = None
            continue
        kept, more = top_n(entries, cap)
        cut[key] = _names(kept) if key == _CLASSES else kept
        if more:
            cut[f"{key}_more"] = more
    return cut


def _names(entries: list[dict[str, Any]]) -> list[str]:
    return [entry["prefixed"] for entry in entries]


def _namespaces_in_use(namespaces: Mapping[str, str], shaped: dict[str, Any]) -> dict[str, str]:
    """The prefix bindings that the terms still shown actually write; the others are noise once terms are cut."""
    names = (shaped[_PREDICATES] or []) + shaped[_TYPES] + (shaped.get(_CLASSES) or [])
    names += shaped.get("label_predicates", []) + shaped.get("hierarchy_predicates", [])
    for section in ("links", "attributes"):
        names += [name for row in shaped.get(section) or [] for name in row.values()]
    written = {_prefix_of(name) for name in names}
    return {prefix: uri for prefix, uri in namespaces.items() if prefix in written}


def _prefix_of(name: str) -> str | None:
    """The prefix a term is written with, None for an ``<iri>``."""
    return None if name.startswith("<") else name.partition(":")[0]
