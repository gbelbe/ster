"""Carry the comments of a Turtle file over to the text a save writes.

A save rebuilds a file from the model, and the model has no place for ``#`` comments, so rdflib's output has
none. This module takes the text the file has now and the text rdflib produced, and builds the text to write:
every statement the save did not change stays as it was written (its comments with it); a changed statement
is rdflib's, under the comments written above it; a statement the model no longer has goes, with its comments;
a new one comes after the others. Whatever it cannot place safely, it gives up on and returns rdflib's text.

A file is read as units. A unit is one directive or statement with the blank lines and comments above it
(``lead``) and the comment that ends its line (``trail``). The units and the ``tail`` after the last one,
joined, are the text again.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urljoin

from rdflib import BNode, Graph, URIRef
from rdflib.compare import isomorphic
from rdflib.term import Node

_PREFIX = re.compile(r"(?:@prefix|prefix)\s+([^\s:]*):\s*<([^>]*)>", re.IGNORECASE)
_BASE = re.compile(r"(?:@base|base)\s*<([^>]*)>", re.IGNORECASE)
_SPARQL_DIRECTIVE = re.compile(r"(?:prefix|base)\s", re.IGNORECASE)
_LINE_COMMENT = re.compile(r"[ \t]*#[^\n]*")
_ESCAPE = re.compile(r"\\(.)")
_SPACE = " \t\r\n"


@dataclass(frozen=True)
class Unit:
    """A directive or a statement, with the comments around it."""

    lead: str
    body: str
    trail: str
    is_directive: bool

    @property
    def text(self) -> str:
        return self.lead + self.body + self.trail


def _line_end(text: str, i: int) -> int:
    j = text.find("\n", i)
    return len(text) if j < 0 else j


def _skip_iri(text: str, i: int) -> int:
    j = text.find(">", i)
    return len(text) if j < 0 else j + 1


def _skip_string(text: str, i: int) -> int:
    """The index after the string that starts at *i*; a short string stops at a line break."""
    quote, n = text[i], len(text)
    long = text.startswith(quote * 3, i)
    j = i + (3 if long else 1)
    while j < n:
        if text[j] == "\\":
            j += 2
        elif long and text.startswith(quote * 3, j):
            return j + 3
        elif not long and text[j] in (quote, "\n"):
            return j + 1
        else:
            j += 1
    return n


def _skip_term(text: str, i: int) -> int | None:
    """The index after the string, IRI or comment at *i*; None when *i* starts none of them."""
    c = text[i]
    if c in "\"'":
        return _skip_string(text, i)
    if c == "<":
        return _skip_iri(text, i)
    if c == "#":
        return _line_end(text, i)
    return None


def has_comments(text: str) -> bool:
    """Whether *text* has a ``#`` comment anywhere outside a string or an IRI."""
    i, n = 0, len(text)
    while i < n:
        if text[i] == "#":
            return True
        i = _skip_term(text, i) or i + 1
    return False


def _skip_gap(text: str, i: int) -> int:
    """The index of the next token: blanks and comments skipped."""
    n = len(text)
    while i < n:
        if text[i] == "#":
            i = _line_end(text, i)
        elif text[i] in _SPACE:
            i += 1
        else:
            break
    return i


def _statement_end(text: str, i: int) -> int:
    """The index after the full stop that ends the statement starting at *i*."""
    depth, n = 0, len(text)
    while i < n:
        skipped = _skip_term(text, i)
        if skipped is not None:
            i = skipped
            continue
        c = text[i]
        if c in "[(":
            depth += 1
        elif c in "])":
            depth -= 1
        elif c == "." and depth <= 0 and (i + 1 >= n or text[i + 1] in _SPACE + "#"):
            return i + 1
        i += 1
    return n


def _body_end(text: str, start: int) -> tuple[int, bool]:
    """Where the directive or statement at *start* ends, and whether it is a directive."""
    if text[start] == "@":
        return _statement_end(text, start), True
    if _SPARQL_DIRECTIVE.match(text, start):  # PREFIX and BASE have no full stop
        return _skip_iri(text, text.find("<", start)), True
    return _statement_end(text, start), False


def split(text: str) -> tuple[list[Unit], str]:
    """The units of *text* and what follows the last one; joined, they give *text* back."""
    units: list[Unit] = []
    pos, n = 0, len(text)
    while True:
        start = _skip_gap(text, pos)
        if start >= n:
            return units, text[pos:]
        end, directive = _body_end(text, start)
        trail = _LINE_COMMENT.match(text, end)
        stop = trail.end() if trail else end
        units.append(Unit(text[pos:start], text[start:end], text[end:stop], directive))
        pos = stop


def _declarations(units: list[Unit]) -> tuple[dict[str, str], str | None]:
    """The prefixes and the base the directives of a file declare."""
    prefixes: dict[str, str] = {}
    base = None
    for unit in units:
        if not unit.is_directive:
            continue
        if found := _PREFIX.match(unit.body):
            prefixes[found.group(1)] = found.group(2)
        elif found := _BASE.match(unit.body):
            base = found.group(1)
    return prefixes, base


def _subject(unit: Unit, prefixes: dict[str, str], base: str | None) -> str | None:
    """The IRI a statement is about; None for a blank node, a collection or a name it cannot expand."""
    head = unit.body.split(None, 1)[0]
    if head.startswith("<"):
        iri = head[1 : head.find(">")]
        return urljoin(base, iri) if base else iri
    prefix, colon, local = head.partition(":")
    if not colon or prefix == "_" or prefix not in prefixes:
        return None
    return prefixes[prefix] + _ESCAPE.sub(r"\1", local)


def _closure(graph: Graph, subject: URIRef) -> set[tuple]:
    """What *graph* says about *subject*, including the blank nodes it points to."""
    found: set[tuple] = set()
    todo: list[Node] = [subject]
    seen: set[Node] = {subject}
    while todo:
        for triple in graph.triples((todo.pop(), None, None)):
            found.add(triple)
            obj = triple[2]
            if isinstance(obj, BNode) and obj not in seen:
                seen.add(obj)
                todo.append(obj)
    return found


def _as_graph(triples: set[tuple]) -> Graph:
    graph = Graph()
    for triple in triples:
        graph.add(triple)
    return graph


def _same(old: Graph, new: Graph, subject: URIRef) -> bool:
    """Whether the two graphs say the same about *subject* (blank nodes compared by shape)."""
    before, after = _closure(old, subject), _closure(new, subject)
    if not any(isinstance(t[2], BNode) for t in before | after):
        return before == after
    return isomorphic(_as_graph(before), _as_graph(after))


def _new_directives(old: list[Unit], new: list[Unit]) -> list[Unit] | None:
    """The prefix directives only *new* has; None when a prefix means another namespace in each."""
    known, _ = _declarations(old)
    wanted, _ = _declarations(new)
    if any(known[p] != wanted[p] for p in known.keys() & wanted.keys()):
        return None
    return [
        u
        for u in new
        if u.is_directive and (m := _PREFIX.match(u.body)) and m.group(1) not in known
    ]


@dataclass
class _Keyed:
    """The statements of one file, each with the IRI it is about."""

    units: list[Unit]
    keys: list[str | None]

    @classmethod
    def of(cls, units: list[Unit]) -> _Keyed:
        prefixes, base = _declarations(units)
        keys = [None if u.is_directive else _subject(u, prefixes, base) for u in units]
        return cls(units, keys)

    def first_by_subject(self) -> dict[str, Unit]:
        found: dict[str, Unit] = {}
        for unit, key in zip(self.units, self.keys, strict=True):
            if key is not None:
                found.setdefault(key, unit)
        return found


def _statements_from_old(old: _Keyed, new: _Keyed, graphs: tuple[Graph, Graph]) -> list[str]:
    """Each old statement as it stays: as written, with rdflib's body under its comments, or gone."""
    new_by_subject, done, pieces = new.first_by_subject(), set(), []
    for unit, key in zip(old.units, old.keys, strict=True):
        if unit.is_directive or key in new_by_subject and _same(*graphs, URIRef(key)):
            pieces.append(unit.text)
        elif key in new_by_subject and key not in done:
            done.add(key)
            pieces.append(unit.lead + new_by_subject[key].body)
    return pieces


def _insert_directives(pieces: list[str], old: list[Unit], extra: list[Unit]) -> list[str]:
    """*pieces* with the *extra* directives placed after the last directive the old file had."""
    at = max((i + 1 for i, u in enumerate(old) if u.is_directive), default=0)
    return pieces[:at] + ["\n" + u.body for u in extra] + pieces[at:]


def _used(extra: list[Unit], units: list[Unit]) -> list[Unit]:
    """The *extra* directives whose prefix some statement of *units* uses (rdflib declares unused ones too)."""
    statements = " ".join(u.body for u in units if not u.is_directive)
    return [
        u for u in extra if (m := _PREFIX.match(u.body)) and f" {m.group(1)}:" in " " + statements
    ]


def carry_comments(old_text: str, new_text: str, new_graph: Graph) -> str:
    """The text to write: *new_text*, with what *old_text* says and *new_graph* still holds kept as written."""
    if not has_comments(old_text):
        return new_text
    old_units, tail = split(old_text)
    new_units, _ = split(new_text)
    extra = _new_directives(old_units, new_units)
    if extra is None:
        return new_text
    try:
        old_graph = Graph().parse(data=old_text, format="turtle")
    except Exception:  # noqa: BLE001  # rdflib raises several types for a file it cannot read
        return new_text
    old, new = _Keyed.of(old_units), _Keyed.of(new_units)
    pieces = _statements_from_old(old, new, (old_graph, new_graph))
    kept = set(old.keys)
    pieces += [
        u.lead + u.body
        for u, key in zip(new.units, new.keys, strict=True)
        if not u.is_directive and (key is None or key not in kept)
    ]
    pieces = _insert_directives(pieces, old_units, _used(extra, new.units))
    text = "".join(pieces) + tail
    return text if text.endswith("\n") else text + "\n"
