"""Opening a session's files: the order of steps that replaces the open files with new ones.

A session loads several files; the first is read first and the rest beside it (see ``store.load``'s *context*
argument and ``Taxonomy.context_file_of``). Nothing is mutated here and nothing is parsed: the side effects are
injected, so the caller supplies *flush*, *load* and *apply*, and this module decides when each one runs. The
order is the whole risk: writing a pending edit *after* the files changed puts one file's model in another
file's path, and an order that is reachable only through a Textual worker can only be tested by racing it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

__all__ = [
    "MissingWorkingFile",
    "SwitchOutcome",
    "WorkingFileError",
    "open_session",
]


class WorkingFileError(ValueError):
    """A working-file switch that cannot be carried out."""


class MissingWorkingFile(WorkingFileError):
    """A file the session was asked to use is not on disk.

    Worth its own type: the session is not confused about which files it has,
    the file was deleted or moved underneath it, and the fix the user needs to
    hear about is a filesystem one.
    """


@dataclass(frozen=True)
class SwitchOutcome:
    """What a switch settled on, and whether it cost a reload."""

    editable: Path
    context: list[Path]
    reloaded: bool


class _Apply(Protocol):
    def __call__(self, taxonomy: object, editable: Path, context: list[Path]) -> None: ...


def open_session(
    editable: Path,
    context: list[Path],
    *,
    flush: Callable[[], None],
    load: Callable[[Path, list[Path]], object],
    apply: _Apply,
) -> SwitchOutcome:
    """Open *editable* with read-only *context* in place of whatever is open.

    Unlike :func:`switch`, the files need not be open already: this is how a
    person who picks files in the chooser changes the whole session. The same
    order holds, for the same reasons: every file is checked before anything
    is flushed or parsed, a pending edit is flushed before the roles move,
    and the new model is loaded before it replaces the old one.
    """
    for path in (editable, *context):
        if not path.exists():
            raise MissingWorkingFile(f"{path} is no longer on disk")
    flush()
    taxonomy = load(editable, context)
    apply(taxonomy, editable, context)
    return SwitchOutcome(editable, context, reloaded=True)
