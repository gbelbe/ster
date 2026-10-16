"""The pure parts of making a SPARQL answer small: windows, prefixes, top-N.

Nothing here knows a protocol, a token budget or where the rows came from. ``agent_view`` decides how much a
model gets; this module is how any of it is cut. A source that cannot say how many rows there are in all (a live
endpoint asked for one page) is a first-class case: :class:`Page` carries ``total=None`` and ``has_more``.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final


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


_IRI_REFERENCE = r"<[^<>\s]*>"
_STRING_LITERAL = r"\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'"
_IRI_REF = re.compile(_IRI_REFERENCE)
_STRING = re.compile(_STRING_LITERAL)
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


TERM_CAP: Final = 8  # names checked against the graph per query: a typo is among the first few, and each check costs a query
_SUGGESTION_CUTOFF: Final = 0.7  # how alike two names must be for one to be offered as the other


@dataclass(frozen=True)
class Term:
    """A name a query uses: as it was written (*text*) and as a full IRI (*iri*)."""

    text: str
    iri: str


_PREFIX_DECLARATION = re.compile(r"\bPREFIX\s+([a-z][\w.-]*)?:\s*<([^<>\s]*)>", re.IGNORECASE)
# One pass, left to right: a string, an IRI or a comment consumes its text, so nothing inside one is read as a name.
# Written as small named pieces joined into one alternation, rather than as one expression nobody can read.
_TOKENS = (
    ("string", _STRING_LITERAL),
    ("iri", _IRI_REFERENCE),
    ("comment", r"#[^\n]*"),
    ("name", r"(?<![\w:])(?P<prefix>[A-Za-z][\w-]*)?:(?P<local>\w[\w.-]*)"),
)
_SCAN = re.compile("|".join(f"(?P<{group}>{pattern})" for group, pattern in _TOKENS))


def query_terms(query: str, known: Mapping[str, str]) -> list[Term]:
    """The IRIs and prefixed names *query* uses, each once, in order of first use, at most ``TERM_CAP``.

    A prefix is expanded from the query's own ``PREFIX`` lines first, then from *known*; a prefix nobody knows
    is not a term (the engine reports it). The declarations themselves are not terms.
    """
    prefixes = {
        **known,
        **{m.group(1) or "": m.group(2) for m in _PREFIX_DECLARATION.finditer(query)},
    }
    body = _PREFIX_DECLARATION.sub(" ", query)
    found: dict[str, Term] = {}
    for match in _SCAN.finditer(body):
        term = _term_of(match, prefixes)
        if term is not None:
            found.setdefault(term.iri, term)
    return list(found.values())[:TERM_CAP]


def _term_of(match: re.Match[str], prefixes: Mapping[str, str]) -> Term | None:
    """The term a scan match is, or None for a string, a comment or a prefix nobody knows."""
    if match["iri"]:
        return Term(match["iri"], match["iri"][1:-1])
    if not match["name"]:
        return None
    prefix = match["prefix"] or ""
    if prefix not in prefixes:
        return None
    local = match["local"].rstrip(".")
    return Term(f"{prefix}:{local}", prefixes[prefix] + local)


def closest(name: str, candidates: Collection[str]) -> str | None:
    """The candidate *name* most likely meant, or None when nothing resembles it."""
    matches = difflib.get_close_matches(name, candidates, n=1, cutoff=_SUGGESTION_CUTOFF)
    return matches[0] if matches else None


_MASKED = re.compile(f"{_STRING_LITERAL}|{_IRI_REFERENCE}|#[^\\n]*")
_FORM = re.compile(r"\b(SELECT|ASK|CONSTRUCT|DESCRIBE)\b", re.IGNORECASE)
_PAGE_CLAUSE = re.compile(r"\b(LIMIT|OFFSET)\s+(\d+)\b", re.IGNORECASE)
_COMMENT = re.compile(r"#[^\n]*")


def _masked(query: str) -> str:
    """*query* with every string, IRI and comment blanked out, position for position: what is left is structure."""
    return _MASKED.sub(lambda match: " " * len(match.group()), query)


def query_form(query: str) -> str:
    """``SELECT``, ``ASK``, ``CONSTRUCT`` or ``DESCRIBE`` for a query; empty for anything else."""
    found = _FORM.search(_masked(query))
    return found.group(1).upper() if found else ""


def _end_of_group(masked: str) -> int | None:
    """Where the first top-level ``{ ... }`` of a masked query ends: the end of its ``WHERE`` group.

    None when the braces do not balance. Whatever follows may still hold more braces (a trailing ``VALUES``),
    which is for the caller to judge.
    """
    depth, end = 0, None
    for index, char in enumerate(masked):
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0 and end is None:
                end = index
            elif depth < 0:
                return None
    return end if depth == 0 else None


def windowed(query: str, window: Window) -> str | None:
    """*query* asking for *window* and one row more, as a ``LIMIT`` and an ``OFFSET`` at its very end.

    The spare row is how "there is more" is known without counting. The clauses go after ``ORDER BY`` and not
    around the query as a sub-select, where the order would not be guaranteed and the pages would not be stable.
    A ``LIMIT`` and an ``OFFSET`` the query already ends with are folded in: its rows are the ones paged through.
    Anything but a SELECT is returned as it is. None when the end of the query cannot be told (no group to end,
    or a ``VALUES`` block after the modifiers): the caller then reads the answer without a window.
    """
    if query_form(query) != "SELECT":
        return query
    masked = _masked(query)
    end = _end_of_group(masked)
    if end is None or any(brace in masked[end + 1 :] for brace in "{}"):  # pragma: no mutate
        return None
    own_limit: int | None = None
    own_offset = 0
    tail = query[end + 1 :]
    for clause in _PAGE_CLAUSE.finditer(masked[end + 1 :]):  # pragma: no mutate
        if clause.group(1).upper() == "LIMIT":
            own_limit = int(clause.group(2))
        else:
            own_offset = int(clause.group(2))
    # Drop the clauses and any trailing comment (the new clauses would end up inside it), last to first.
    cuts = [clause.span() for clause in _PAGE_CLAUSE.finditer(masked[end + 1 :])]
    cuts += [comment.span() for comment in _COMMENT.finditer(_masked_keep_comments(tail))]
    for start, stop in sorted(cuts, reverse=True):
        tail = tail[:start] + tail[stop:]
    limit = window.limit + 1
    if own_limit is not None:
        limit = min(limit, max(0, own_limit - window.offset))
    offset = own_offset + window.offset
    page = f" LIMIT {limit}" + (f" OFFSET {offset}" if offset else "")
    return (query[: end + 1] + tail).rstrip() + page


def _masked_keep_comments(text: str) -> str:
    """*text* with strings and IRIs blanked but comments kept: where a trailing comment starts."""
    return re.sub(f"{_STRING_LITERAL}|{_IRI_REFERENCE}", lambda m: " " * len(m.group()), text)
