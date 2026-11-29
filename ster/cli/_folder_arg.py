"""A FOLDER given to ``ster show`` or ``ster serve``: it is opened whole, so there is no main file to name."""

from __future__ import annotations

from pathlib import Path

import typer

from ..session_files import SessionFiles, opening_remembered_folder


def files_of_folder(folder: Path, context_files: list[Path] | None) -> SessionFiles:
    """Every RDF file under *folder*, as the editor would open it; a usage error when that cannot be."""
    if context_files:
        raise typer.BadParameter(
            "A folder opens every RDF file under it: drop --context-files, or give a FILE."
        )
    files = opening_remembered_folder(folder)
    if files is None:
        raise typer.BadParameter(f"There is no RDF file under {folder}.")
    return files
