"""The vocabulary of one type: how it links to the others, what describes it, and what its instances carry.

A view of the vocabulary an agent already has, so a file and an endpoint answer it alike. The schema says what a
type may carry; one example instance says what it does, which is the one extra question: its own triples.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, Final

from . import entity_view
from .query_shaping import closest

IN_USE_PART: Final = "the predicates in use"
NO_EXAMPLE: Final = "no instance of this type was found, so none could be asked"
_NAMESPACES: Final = "namespaces"
_NOT_READ: Final = "not_read"
_ATTRIBUTES: Final = "attributes"
_ERROR: Final = "error"
_PROPERTIES: Final = "properties"
_FROM: Final = "from"
_TO: Final = "to"
_ROWS = Mapping[str, str]


def _local(name: str) -> str:
    """What follows the last ``:``, ``#`` or ``/`` of *name*."""
    return name.rstrip(">").replace("#", "/").replace(":", "/").rsplit("/", 1)[-1]


def _named(vocabulary: Mapping[str, Any]) -> list[str]:
    """Every name that can be asked for: the types that hold data, the classes, the types with an example."""
    ranked = [*vocabulary.get("types", []), *(vocabulary.get("classes") or [])]
    return list(
        dict.fromkeys([*(entry["prefixed"] for entry in ranked), *vocabulary.get("examples", {})])
    )


def _resolved(name: str, names: list[str], namespaces: Mapping[str, str]) -> str | None:
    """The name of *names* that *name* stands for: itself, the same address, or the same local name."""
    wanted = entity_view.expanded(name, namespaces)
    for each in names:
        if each == name or entity_view.expanded(each, namespaces) == wanted:
            return each
    if _local(name) == name:  # a bare name: any namespace, any case
        return next((each for each in names if _local(each).lower() == name.lower()), None)
    return None


def _unknown(name: str, names: list[str]) -> dict[str, Any]:
    by_local = {_local(each): each for each in names}
    near = closest(_local(name), list(by_local))
    return {
        "error": "unknown_type",
        "of": name,
        **({"did_you_mean": by_local[near]} if near else {}),
    }


def _rows(vocabulary: Mapping[str, Any], section: str, keep: Callable[[_ROWS], bool]):
    rows = vocabulary.get(section)
    return None if rows is None else [row for row in rows if keep(row)]


def _in_use(
    entity_of: Callable[[str], dict[str, Any]], example: str | None, namespaces: Mapping[str, str]
) -> tuple[list[str] | None, list[dict[str, str]]]:
    """The predicates the example carries, as short names, or why they are not known."""
    if example is None:
        return None, [{"part": IN_USE_PART, "reason": NO_EXAMPLE}]
    sheet = entity_of(example)
    if _ERROR in sheet:
        reason = str(sheet.get("message") or sheet[_ERROR])
        return None, [{"part": IN_USE_PART, "reason": reason}]
    short = entity_view.shortened({_PROPERTIES: sheet.get(_PROPERTIES, {})}, namespaces)
    return list(short[_PROPERTIES]), []


def _prefixes_of(answer: Mapping[str, Any], namespaces: Mapping[str, str]) -> dict[str, str]:
    """The prefixes of *namespaces* that the names in *answer* are written with."""
    written = [answer["type"], *(answer["in_use"] or [])]
    for section in ("links_from", "links_to", _ATTRIBUTES):
        written += [name for row in answer[section] or [] for name in row.values()]
    used = {name.split(":", 1)[0] for name in written if ":" in name and "//" not in name}
    return {prefix: space for prefix, space in namespaces.items() if prefix in used}


def of_type(
    vocabulary: Mapping[str, Any], entity_of: Callable[[str], dict[str, Any]], name: str
) -> dict[str, Any]:
    """The vocabulary of the type *name* stands for, from *vocabulary*; *entity_of* asks for an example's triples.

    A failure of the vocabulary is passed on, and a name that is no type is told with the closest one.
    """
    if _ERROR in vocabulary:
        return dict(vocabulary)
    namespaces = vocabulary.get(_NAMESPACES, {})
    names = _named(vocabulary)
    kind = _resolved(name, names, namespaces)
    if kind is None:
        return _unknown(name, names)
    example = vocabulary.get("examples", {}).get(kind)
    in_use, unread = _in_use(entity_of, example, namespaces)
    answer: dict[str, Any] = {
        "type": kind,
        "links_from": _rows(vocabulary, "links", lambda row: row[_FROM] == kind),
        "links_to": _rows(vocabulary, "links", lambda row: row[_TO] == kind and row[_FROM] != kind),
        _ATTRIBUTES: _rows(vocabulary, _ATTRIBUTES, lambda row: row[_FROM] == kind),
        "example": example,
        "in_use": in_use,
    }
    not_read = [*vocabulary.get(_NOT_READ, []), *unread]
    return {
        **answer,
        "prefixes": _prefixes_of(answer, namespaces),
        "mode": vocabulary.get("mode"),
        "complete": not not_read,
        _NOT_READ: not_read,
    }
