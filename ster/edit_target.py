"""Which open file an edit belongs in: a decision made from facts, with no file touched.

A session can hold several files. An edit to something a file defines belongs in that file; something new
belongs where it fits. :func:`choose_target` answers with one of three things: the file (:class:`Choice`),
a short list to choose from (:class:`Ask`), or a reason nothing can be written (:class:`Refuse`).

The rules, in order:

* Editing, deleting or renaming an entity, or adding something under it (a subclass, a narrower concept, an
  individual): the file that defines it. No question. If that file is read-only, refuse and name it.
* Adding a new entity: the writable file whose namespace the new URI belongs to (the longest match). With no
  namespace match, the writable file already holding the most entities of that kind. A tie goes to the file
  edited last when it is one of the tied files; otherwise the tied files are offered.

Everything here is a pure function of its arguments, so the editor, the API and the tests reach the same answer.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

EDIT: Final = "edit"  # change, delete or rename something a file defines
ADD_UNDER: Final = "add_under"  # add something beneath an existing entity
CREATE: Final = "create"  # add a new entity of its own


@dataclass(frozen=True)
class FileFacts:
    """What the decision needs to know about one open file."""

    path: Path
    writable: bool = True
    namespaces: tuple[str, ...] = ()  # the URI prefixes its ontology owns
    counts: Mapping[str, int] = field(default_factory=dict)  # entities it holds, by kind


@dataclass(frozen=True)
class Intent:
    """What the person is doing: the kind, the entity involved, or what is being created."""

    kind: str
    subject: str = ""  # the entity edited, or the parent of an addition
    new_uri: str = ""  # what a CREATE introduces
    entity_kind: str = ""  # "class", "property"... for a CREATE


@dataclass(frozen=True)
class Choice:
    """The edit goes in this file."""

    file: Path


@dataclass(frozen=True)
class Ask:
    """No file stands out: choose between these."""

    candidates: tuple[Path, ...]


@dataclass(frozen=True)
class Refuse:
    """The edit cannot be placed, and why."""

    reason: str


Decision = Choice | Ask | Refuse
OwnerOf = Callable[[str], Path | None]


def choose_target(
    intent: Intent,
    files: Sequence[FileFacts],
    owner_of: OwnerOf,
    last_edited: Path | None = None,
) -> Decision:
    """The file *intent* belongs in, a list to choose from, or why there is none."""
    if intent.kind == CREATE:
        return _place_new(intent, [f for f in files if f.writable], last_edited)
    return _follow_owner(intent.subject, files, owner_of)


def _follow_owner(subject: str, files: Sequence[FileFacts], owner_of: OwnerOf) -> Decision:
    """An existing entity is edited where it is defined; one nothing defines goes to the first writable file."""
    owner = owner_of(subject)
    if owner is None:
        writable = [f for f in files if f.writable]
        return Choice(writable[0].path) if writable else Refuse("No open file can be written.")
    facts = next((f for f in files if f.path == owner), None)
    if facts is not None and not facts.writable:
        return Refuse(f"{owner.name} is read-only, and it defines this.")
    return Choice(owner)


def _place_new(intent: Intent, writable: Sequence[FileFacts], last_edited: Path | None) -> Decision:
    """A new entity goes where its namespace says, else where its kind already lives."""
    if not writable:
        return Refuse("No open file can be written.")
    if len(writable) == 1:
        return Choice(writable[0].path)
    best = _best(writable, lambda f: _namespace_match(f, intent.new_uri))
    if best is None:
        best = _best(writable, lambda f: f.counts.get(intent.entity_kind, 0))
    return _settle(best if best is not None else writable, last_edited)


def _best(files: Sequence[FileFacts], score: Callable[[FileFacts], int]) -> list[FileFacts] | None:
    """The files with the top score, or None when nobody scores above zero."""
    top = max(score(f) for f in files)
    return [f for f in files if score(f) == top] if top > 0 else None


def _namespace_match(facts: FileFacts, uri: str) -> int:
    """How long a namespace of this file *uri* starts with; 0 when none."""
    return max((len(ns) for ns in facts.namespaces if uri.startswith(ns)), default=0)


def _settle(tied: Sequence[FileFacts], last_edited: Path | None) -> Decision:
    """One file wins outright; among several, the one edited last wins, otherwise they are offered."""
    paths = tuple(f.path for f in tied)
    if len(paths) == 1:
        return Choice(paths[0])
    if last_edited in paths:
        return Choice(last_edited)
    return Ask(paths)
