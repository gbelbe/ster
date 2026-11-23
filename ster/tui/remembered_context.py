"""What was read beside a file last time, so choosing that file again ticks the same context.

It is kept where the command line keeps it, in the folder's ster project (``.ster/project.json``), so the two
ways of opening a file offer the same choice. The rules live in :mod:`ster.session_files`, which the HTTP API
reads too; these are the shapes the chooser asks for.
"""

from __future__ import annotations

from pathlib import Path

from ster.session_files import SessionFiles, recalled, remember


def remembered_context(main: Path) -> list[Path]:
    """The files last chosen beside *main*, minus those no longer on disk."""
    return list(recalled(main).context)


def remembered_unlocked(main: Path) -> list[Path]:
    """Of those, the files that were editable too."""
    return list(recalled(main).unlocked)


def remember_context(main: Path, context: list[Path], unlocked: list[Path] | None = None) -> None:
    """Keep *context*, and which of it was *unlocked*, as the choice beside *main*."""
    remember(SessionFiles(main, tuple(context), tuple(unlocked or ())))
