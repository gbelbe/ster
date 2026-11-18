"""What was read beside a file last time, so choosing that file again ticks the same context.

It is kept where the command line keeps it, in the folder's ster project (``.ster/project.json``), so the two
ways of opening a file offer the same choice.
"""

from __future__ import annotations

from pathlib import Path

from ster.project import Project, _git_root


def remembered_context(main: Path) -> list[Path]:
    """The read-only files last chosen beside *main*, minus those no longer on disk."""
    project = Project.load(main.parent)
    return project.remembered_context(main) if project else []


def remember_context(main: Path, context: list[Path]) -> None:
    """Keep *context* as the choice beside *main*; a folder that cannot be written is left as it was.

    A folder that was never a project does not become one for an empty choice.
    """
    project = Project.load(main.parent)
    if project is None:
        if not context:
            return
        project = Project(root=_git_root(main.parent) or main.parent)
    project.remember_context(main, context)
    try:
        project.save()
    except OSError:
        pass  # remembering is a convenience: a read-only folder must not stop ster
