"""What was read beside a file last time, so choosing that file again ticks the same context.

It is kept where the command line keeps it, in the folder's ster project (``.ster/project.json``), so the two
ways of opening a file offer the same choice. The rules live in :mod:`ster.session_files`, which the HTTP API
reads too; these are the shapes the chooser asks for.
"""

from __future__ import annotations

from pathlib import Path

from ster.project import Project, _git_root
from ster.rdf_files import rdf_files_under
from ster.session_files import SessionFiles, opening_folder, recalled, remember

from .open_choice import FolderPlan, OpenChoice


def remembered_context(first: Path) -> list[Path]:
    """The files last chosen beside *first*, minus those no longer on disk."""
    return list(recalled(first).context)


def remembered_unlocked(first: Path) -> list[Path]:
    """Of those, the files that were editable too."""
    return list(recalled(first).unlocked)


def remember_context(
    first: Path,
    context: list[Path],
    unlocked: list[Path] | None = None,
    folder: Path | None = None,
) -> None:
    """Keep *context*, and which of it was *unlocked*, as the choice beside *first* (in *folder*'s project)."""
    remember(SessionFiles(first, tuple(context), tuple(unlocked or ())), folder)


def folder_plan(folder: Path) -> FolderPlan:
    """What opening *folder* as a whole starts from: its files, the locked ones, the metamodel, and whether asked."""
    files = tuple(rdf_files_under(folder))
    project = Project.load(folder)
    if project is None:
        return FolderPlan(files, (), None, False)
    return FolderPlan(
        files,
        tuple(project.remembered_locked()),
        project.remembered_metamodel(),
        project.metamodel_answered,
    )


def remember_metamodel(folder: Path, metamodel: Path | None) -> None:
    """Keep the metamodel chosen for *folder*'s project, or that there is none, so it is not asked again."""
    project = Project.load(folder) or Project(root=_git_root(folder) or folder)
    project.remember_metamodel(metamodel)
    try:
        project.save()
    except OSError:
        pass  # remembering is a convenience: a read-only folder must not stop ster


def folder_choice(folder: Path, metamodel: Path | None) -> OpenChoice | None:
    """The choice that opens *folder* as a whole with *metamodel* read first; None when it holds no RDF file."""
    files = opening_folder(folder, metamodel=metamodel, locked=folder_plan(folder).locked)
    if files is None:
        return None
    return OpenChoice(files.first, files.context, files.unlocked, folder)
