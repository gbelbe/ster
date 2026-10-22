"""An entity sheet as an agent reads it: the names written short, and a short name taken back as its address.

The prefixes are the ones the session's vocabulary gives, so a sheet, a search and a query write a name the same
way. What is shortened is what is read (the predicates, the types and the values that are a name in a known
namespace); the address of the entity stays whole, because it is what is handed back to ask for the next sheet,
and :func:`expanded` takes a short name back for the agent that hands that back instead.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .query_shaping import compress_uris

_PROPERTIES = "properties"
_TYPES = "types"


def shortened(sheet: dict[str, Any], prefixes: Mapping[str, str]) -> dict[str, Any]:
    """*sheet* with its predicates, types and values written with *prefixes*, and the prefixes it used.

    A failure, or an answer with no sheet, is passed on as it is; the sheet given is not changed.
    """
    if _PROPERTIES not in sheet:
        return sheet
    rows = [[predicate, *values] for predicate, values in sheet[_PROPERTIES].items()]
    short_rows, used = compress_uris(rows, prefixes)
    [types], used_by_types = compress_uris([sheet.get(_TYPES, [])], prefixes)
    told = {
        **sheet,
        _PROPERTIES: {row[0]: row[1:] for row in short_rows},
        _TYPES: types,
    }
    used = {**used, **used_by_types}
    return {**told, "prefixes": used} if used else told


def expanded(uri: str, prefixes: Mapping[str, str]) -> str:
    """The address *uri* stands for: a short name with a known prefix is taken back, anything else is left alone."""
    bare = uri[1:-1] if uri.startswith("<") and uri.endswith(">") else uri
    prefix, separator, local = bare.partition(":")
    if separator and not local.startswith("//") and prefix in prefixes:
        return prefixes[prefix] + local
    return bare
