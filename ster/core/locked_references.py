"""Renames that would leave a read-only file pointing at the old URI.

A rename follows every reference in the files that may be edited, and a save writes them. A read-only file is never
written, so a statement in it that mentions the old URI would still say it after the rename: a reference to something
that no longer exists. This module finds those files, so the service can refuse the rename and say what to unlock.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path

from ..model import Taxonomy

_SEPARATORS = ("#", "/")


def _mentions(triple: Iterable[object], old_uris: frozenset[str]) -> bool:
    """Whether the subject, predicate or object of *triple* is one of *old_uris*."""
    return any(str(term) in old_uris for term in tuple(triple)[:3])


def locked_references(taxonomy: Taxonomy, renames: Mapping[str, str]) -> dict[Path, int]:
    """Each read-only file that mentions a URI *renames* moves, with how many of its statements do.

    Read from what each file owned when it was loaded and the statements it keeps aside (those with a blank node),
    in the order the files were loaded. A file that may be edited is left out: the rename writes it.
    """
    old_uris = frozenset(renames)
    found: dict[Path, int] = {}
    for path in taxonomy.context_files:
        if taxonomy.is_unlocked(path):
            continue
        statements = [
            *taxonomy.context_baseline.get(path, ()),
            *taxonomy.context_residue.get(path, ()),
        ]
        count = sum(1 for triple in statements if _mentions(triple, old_uris))
        if count:
            found[path] = count
    return found


def _short_name(uri: str) -> str:
    """The part of *uri* after its last ``#`` or ``/``."""
    for separator in _SEPARATORS:
        uri = uri.rpartition(separator)[2]
    return uri


def _statements(count: int) -> str:
    return f"{count} statement" if count == 1 else f"{count} statements"


def _joined(names: list[str]) -> str:
    """``a``, ``a and b``, ``a, b and c``."""
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def dangling_message(renames: Mapping[str, str], found: Mapping[Path, int]) -> str:
    """What the refusal says: which statements would be left behind, where, and what to unlock."""
    several_renames = len(renames) > 1
    subject = "This rename" if several_renames else f"Renaming {_short_name(next(iter(renames)))}"
    left = _joined([f"{_statements(count)} in {path.name}" for path, count in found.items()])
    old = "the old names" if several_renames else "the old name"
    files = [path.name for path in found]
    if len(files) == 1:
        read_only = f"{files[0]} is read-only. Unlock it first."
    else:
        read_only = "they are read-only. Unlock them first."
    return f"{subject} would leave {left} pointing at {old}, and {read_only}"
