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

_PREDICATES: Final = "predicates"
_TYPES: Final = "types"
_NAMESPACES: Final = "namespaces"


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
    """Search hits with their URIs written as prefixed names, and the table of the prefixes that were used."""
    rows, used = compress_uris([[hit["uri"]] for hit in hits], prefixes)
    shaped = [{**hit, "uri": row[0]} for hit, row in zip(hits, rows, strict=True)]
    return {"results": shaped, "prefixes": used} if used else {"results": shaped}


def unsent_prefixes(used: Mapping[str, str], sent: Mapping[str, str]) -> dict[str, str]:
    """The prefixes in *used* that *sent* does not already hold, for a session that was told those earlier."""
    return {
        prefix: namespace for prefix, namespace in used.items() if sent.get(prefix) != namespace
    }


def shape_vocabulary(
    vocabulary: dict[str, Any], predicates: int | None, types: int | None
) -> dict[str, Any]:
    """The vocabulary a model reads before composing a query: the most used terms, compactly.

    Each term is ``[name, count]``: the name is already what a query writes (a prefixed name, or an ``<iri>``
    when no prefix is bound), so the full URI that used to sit beside it is a duplicate. A list that was cut says
    how many terms it left out. A failure is passed on as it is.
    """
    if "error" in vocabulary:
        return vocabulary
    kept_predicates, more_predicates = top_n(vocabulary[_PREDICATES], predicates)
    kept_types, more_types = top_n(vocabulary[_TYPES], types)
    out = {key: value for key, value in vocabulary.items() if key not in _CUT_KEYS}
    out[_PREDICATES] = _pairs(kept_predicates)
    out[_TYPES] = _pairs(kept_types)
    if more_predicates:
        out["predicates_more"] = more_predicates
    if more_types:
        out["types_more"] = more_types
    out[_NAMESPACES] = _namespaces_in_use(vocabulary[_NAMESPACES], out)
    return out


_CUT_KEYS: Final = (_PREDICATES, _TYPES, _NAMESPACES)


def _pairs(entries: list[dict[str, Any]]) -> list[list[Any]]:
    return [[entry["prefixed"], entry["count"]] for entry in entries]


def _namespaces_in_use(namespaces: Mapping[str, str], shaped: dict[str, Any]) -> dict[str, str]:
    """The prefix bindings that the terms still shown actually write; the others are noise once terms are cut."""
    names = [name for name, _count in shaped[_PREDICATES] + shaped[_TYPES]]
    names += shaped.get("label_predicates", []) + shaped.get("hierarchy_predicates", [])
    written = {_prefix_of(name) for name in names}
    return {prefix: uri for prefix, uri in namespaces.items() if prefix in written}


def _prefix_of(name: str) -> str | None:
    """The prefix a term is written with, None for an ``<iri>``."""
    return None if name.startswith("<") else name.partition(":")[0]
