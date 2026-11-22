"""Which file a statement in the session graph came from.

ster models one flat graph, not named graphs, so the merged graph cannot answer
this by itself. The loader already keeps the answer on the side while merging
read-only context files — which entities a context file defined, and which
extra statements it contributed — because saving needs it to keep each file's
statements in their own file. This reads those same tables.

Anything they do not claim belongs to the editable file, including a statement
both files make: the loader counts that as the editable file's own, and this
agrees with it rather than inventing a second rule.

A statement whose value was *changed* is no longer the exact one the loader recorded, so it would fall to
the editable file and fork the entity: the new label there, the old one still in the context file. A literal
is therefore also placed by what it is about: the same subject, predicate and language (or datatype) as a
statement a context file contributed, unless the editable file says the same kind of thing too. A statement the tables do not claim and no key matches still belongs to
the file that defines its subject, else the editable file.

Blank nodes are the one thing that cannot be looked up: merging mints fresh
ones, so a context file's ``[ ... ]`` never compares equal to the one in the
merged graph. Callers follow a blank node from the statement that owns it.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from rdflib import Literal, URIRef

from .model import Taxonomy


@dataclass(frozen=True)
class Provenance:
    """The session's files, editable first, and a way to place a statement in one."""

    files: tuple[Path, ...]
    _main: Path | None
    _defined_by: dict[str, Path] = field(repr=False)
    _added_by: dict[tuple, Path] = field(repr=False)
    _keyed: dict[tuple, Path] = field(repr=False)

    def file_of(self, triple: tuple) -> Path | None:
        """The file *triple* came from; the editable file unless a context file claims it."""
        subject = triple[0]
        if isinstance(subject, URIRef) and str(subject) in self._defined_by:
            return self._defined_by[str(subject)]
        exact = self._added_by.get(tuple(triple[:3]))
        if exact is not None:
            return exact
        key = literal_key(triple)
        keyed = self._keyed.get(key) if key is not None else None
        return keyed if keyed is not None else self._main


def literal_key(triple: tuple) -> tuple | None:
    """What a literal statement is about: its subject, predicate and language (or datatype)."""
    subject, predicate, value = triple[:3]
    if not isinstance(value, Literal):
        return None
    return (str(subject), str(predicate), value.language or str(value.datatype or ""))


def _context_files(taxonomy: Taxonomy) -> list[Path]:
    """Context files in load order, then any the tables name that the list does
    not — a taxonomy built by hand rather than by ``load``."""
    ordered = dict.fromkeys(taxonomy.context_files)
    for table in (
        taxonomy.context_source.values(),
        taxonomy.context_statements,
        taxonomy.context_residue,
    ):
        ordered.update(dict.fromkeys(table))
    return list(ordered)


def provenance(taxonomy: Taxonomy) -> Provenance:
    """Where each of *taxonomy*'s statements came from."""
    main = taxonomy.file_path
    context = _context_files(taxonomy)
    order = {path: rank for rank, path in enumerate(context)}
    added: dict[tuple, Path] = {}
    # setdefault in load order: when two context files add the same statement,
    # the first one loaded keeps it — the same file its blocks appear under first.
    for table in (taxonomy.context_statements, taxonomy.context_residue):
        for path in sorted(table, key=order.__getitem__):
            for triple in table[path]:
                added.setdefault(tuple(triple[:3]), path)
    files = ([main] if main is not None else []) + [p for p in context if p != main]
    return Provenance(
        files=tuple(files),
        _main=main,
        _defined_by=dict(taxonomy.context_source),
        _added_by=added,
        _keyed=dict(taxonomy.context_keys),
    )


def partition(taxonomy: Taxonomy, triples: Iterable[tuple]) -> dict[Path | None, set[tuple]]:
    """*triples* sorted by the file each belongs to; the key is the editable file's path (None if it has none)."""
    owners = provenance(taxonomy)
    parts: dict[Path | None, set[tuple]] = {}
    for triple in triples:
        parts.setdefault(owners.file_of(triple), set()).add(tuple(triple[:3]))
    return parts
