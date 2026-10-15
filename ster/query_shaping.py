"""The pure parts of making a SPARQL answer small: windows, prefixes, top-N.

Nothing here knows a protocol, a token budget or where the rows came from. ``agent_view`` decides how much a
model gets; this module is how any of it is cut. A source that cannot say how many rows there are in all (a live
endpoint asked for one page) is a first-class case: :class:`Page` carries ``total=None`` and ``has_more``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Window:
    """The rows asked for: *limit* of them, after skipping *offset*."""

    limit: int
    offset: int = 0

    @classmethod
    def of(cls, limit: int, offset: int, maximum: int) -> Window:
        """A window with *limit* held to ``1..maximum`` and *offset* to zero or more."""
        return cls(limit=max(1, min(limit, maximum)), offset=max(0, offset))


@dataclass(frozen=True)
class Page:
    """One window of rows. *total* is None when the source did not say how many there are in all."""

    rows: list[Any]
    total: int | None
    has_more: bool
    offset: int


def slice_page(rows: Sequence[Any], window: Window) -> Page:
    """The window cut from rows that are all here, so the total is exact."""
    end = window.offset + window.limit
    return Page(
        rows=list(rows[window.offset : end]),
        total=len(rows),
        has_more=end < len(rows),
        offset=window.offset,
    )


def trim_page(rows: Sequence[Any], window: Window, total: int | None = None) -> Page:
    """A page from rows a source already windowed, asked for one more than the limit.

    The spare row is how a source that cannot count cheaply still tells whether there is more: it is dropped
    here, and its presence is ``has_more``.
    """
    return Page(
        rows=list(rows[: window.limit]),
        total=total,
        has_more=len(rows) > window.limit,
        offset=window.offset,
    )


_URI = re.compile(r"(?:https?://|urn:)")
_LOCAL_NAME = re.compile(
    r"\w[\w-]*", re.ASCII
)  # ASCII: a name that would not parse back stays whole


def compress_uris(
    rows: Sequence[Sequence[str]], prefixes: Mapping[str, str]
) -> tuple[list[list[str]], dict[str, str]]:
    """*rows* with each URI in a known namespace written as a prefixed name, and the prefixes that were used.

    A URI whose remainder is not a plain name (a path, a fragment, spaces) stays whole: a prefixed name that
    would not parse back is worse than a long one. The longest matching namespace wins.
    """
    by_length = sorted(prefixes.items(), key=lambda item: len(item[1]), reverse=True)
    used: dict[str, str] = {}

    def short(cell: str) -> str:
        if not _URI.match(cell):
            return cell
        for prefix, namespace in by_length:
            if cell.startswith(namespace) and _LOCAL_NAME.fullmatch(cell[len(namespace) :]):
                used[prefix] = namespace
                return f"{prefix}:{cell[len(namespace) :]}"
        return cell

    return [[short(cell) for cell in row] for row in rows], used


_IRI_REF = re.compile(r"<[^<>\s]*>")
_STRING = re.compile(r"\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'")
_DECLARED = re.compile(r"\bPREFIX\s+([a-z][\w.-]*)?:\s*<", re.IGNORECASE)
_USED = re.compile(r"(?<![\w:])([A-Za-z][\w-]*):(?=\w)")


def declare_prefixes(query: str, known: Mapping[str, str]) -> str:
    """*query* with a ``PREFIX`` line added for each known prefix it uses and does not declare.

    A prefix inside an IRI or a string literal is not a use. One nobody knows is left alone, for the engine to
    report: guessing a namespace would answer a different question.
    """
    declared = {m.group(1) or "" for m in _DECLARED.finditer(query)}
    bare = _STRING.sub('""', _IRI_REF.sub("<>", query))
    missing: list[str] = []
    for match in _USED.finditer(bare):
        prefix = match.group(1)
        if prefix in known and prefix not in declared and prefix not in missing:
            missing.append(prefix)
    if not missing:
        return query
    lines = "".join(f"PREFIX {prefix}: <{known[prefix]}>\n" for prefix in missing)
    return lines + query


def top_n[T](items: Sequence[T], n: int | None) -> tuple[list[T], int]:
    """The first *n* of *items* (all of them when *n* is None) and how many were left out."""
    if n is None:
        return list(items), 0
    return list(items[:n]), max(0, len(items) - n)


_NOT_PAGING: tuple[str, ...] = ("rows", "row_count")


def paged(payload: dict[str, Any], page: Page) -> dict[str, Any]:
    """*payload* with *page*'s rows, and the keys that say how to ask for the rest.

    The keys appear only when they say something, so an answer that fits is as small as it can be:
    ``truncated``, ``next_offset`` and a hint when more rows remain, ``offset`` on a later page, and
    ``row_count`` only when the source knew it.
    """
    out = {key: value for key, value in payload.items() if key not in _NOT_PAGING}
    out["rows"] = page.rows
    if page.total is not None:
        out["row_count"] = page.total
    if page.offset:
        out["offset"] = page.offset
    if page.has_more:
        out["truncated"] = True
        out["next_offset"] = page.offset + len(page.rows)
        out["truncation_hint"] = _more_hint(page)
    return out


def _more_hint(page: Page) -> str:
    """How to get the rest: the next offset, or a narrower query. Short, because it rides on every cut answer."""
    end = page.offset + len(page.rows)
    counted = f"{page.total} rows matched" if page.total is not None else "More rows exist"
    return (
        f"{counted}; showing {page.offset + 1}-{end}. Next page: offset={end}. "
        "Or filter, or aggregate (COUNT, GROUP BY)."
    )
