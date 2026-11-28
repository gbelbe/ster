"""Which RDF files ster offers when it starts in a folder.

One place for the folder search. It used to be written twice — once for the
home screen, once for the commands that need a file — and two copies of a
search are two answers waiting to disagree.

The commands that need one file look at the top level. Opening a folder in the editor reads every
RDF file under it, at any depth (``rdf_files.rdf_files_under``). Some folders are never searched at
all: hidden ones (``.git``, ``.venv``, ``.ster``) and ``node_modules``.
"""

from __future__ import annotations

from pathlib import Path

from ..rdf_files import RDF_SUFFIXES, discover_rdf_files

__all__ = ["RDF_SUFFIXES", "discover_rdf_files", "shown"]


def shown(path: Path) -> str:
    """*path* as the user should read it: relative to where ster was started.

    A file in a subfolder shows as ``vocab/gear.ttl``, so two files with the
    same name in different folders can be told apart.
    """
    try:
        return str(path.relative_to(Path.cwd()))
    except ValueError:
        return path.name
