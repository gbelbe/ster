"""Which RDF files ster offers when it starts in a folder.

One place for the folder search. It used to be written twice — once for the
home screen, once for the commands that need a file — and two copies of a
search are two answers waiting to disagree.

The top level is always searched. Subfolders are searched one level deep, and
only when asked: a project often keeps its vocabularies in folders of their
own, but anything deeper is more likely to be someone else's tree than part
of this project. Some folders are never searched at all: hidden ones (``.git``,
``.venv``, ``.ster``) and ``node_modules``.
"""

from __future__ import annotations

from pathlib import Path

from ..rdf_files import RDF_SUFFIXES, discover_rdf_files, subfolder_rdf_files

__all__ = ["RDF_SUFFIXES", "discover_rdf_files", "shown", "subfolder_rdf_files"]


def shown(path: Path) -> str:
    """*path* as the user should read it: relative to where ster was started.

    A file in a subfolder shows as ``vocab/gear.ttl``, so two files with the
    same name in different folders can be told apart.
    """
    try:
        return str(path.relative_to(Path.cwd()))
    except ValueError:
        return path.name
