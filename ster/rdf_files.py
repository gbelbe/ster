"""Which files ster reads as RDF, and the RDF files directly inside one folder.

Shared by the command line, which searches the folder it was started in, and the terminal editor, whose
file chooser offers the same files. Neither may import the other, so the answer lives here.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

RDF_SUFFIXES: Final = frozenset({".ttl", ".rdf", ".jsonld", ".owl", ".n3", ".trig", ".nt"})
NEVER_SEARCHED: Final = frozenset({"node_modules", "__pycache__"})
#: A SHACL shapes file ends like this; it holds rules about the ontology, not ontology statements.
SHAPES_SUFFIX: Final = ".shapes.ttl"


def is_shapes_file(path: Path) -> bool:
    """True when *path* is named like a SHACL shapes file (any letter case)."""
    return path.name.lower().endswith(SHAPES_SUFFIX)


def is_rdf_file(path: Path) -> bool:
    """True when *path* is an ontology file: a suffix ster reads as RDF (any letter case), and not a shapes file."""
    return path.is_file() and path.suffix.lower() in RDF_SUFFIXES and not is_shapes_file(path)


def is_searchable_folder(path: Path) -> bool:
    """True when *path* is a folder worth looking in: not hidden (``.git``, ``.venv``) and not tooling."""
    return path.is_dir() and not path.name.startswith(".") and path.name not in NEVER_SEARCHED


def rdf_files_in(folder: Path) -> list[Path]:
    """The RDF files directly inside *folder*; none when it cannot be read."""
    try:
        entries = list(folder.iterdir())
    except OSError:
        return []
    return [path for path in entries if is_rdf_file(path)]


def _searchable_subfolders(root: Path) -> list[Path]:
    try:
        entries = list(root.iterdir())
    except OSError:
        return []
    return sorted(path for path in entries if is_searchable_folder(path))


def subfolder_rdf_files(root: Path) -> list[Path]:
    """The RDF files exactly one level below *root*, in folders ster searches."""
    return sorted(path for folder in _searchable_subfolders(root) for path in rdf_files_in(folder))


def discover_rdf_files(root: Path, *, include_subfolders: bool = False) -> list[Path]:
    """*root*'s RDF files, then — when asked — those one level down; each list sorted."""
    top = sorted(rdf_files_in(root))
    return top + subfolder_rdf_files(root) if include_subfolders else top


def rdf_files_under(root: Path) -> list[Path]:
    """Every RDF file under *root*, at any depth, listed by path; folders ster never searches are skipped."""
    found: list[Path] = []
    for folder, subfolders, names in os.walk(root):
        here = Path(folder)
        subfolders[:] = [name for name in subfolders if is_searchable_folder(here / name)]
        found.extend(path for path in map(here.joinpath, names) if is_rdf_file(path))
    return sorted(found)


def shapes_files_under(root: Path) -> list[Path]:
    """Every SHACL shapes file under *root*, at any depth, listed by path; folders ster never searches are skipped."""
    found: list[Path] = []
    for folder, subfolders, names in os.walk(root):
        here = Path(folder)
        subfolders[:] = [name for name in subfolders if is_searchable_folder(here / name)]
        found.extend(
            path for path in map(here.joinpath, names) if is_shapes_file(path) and path.is_file()
        )
    return sorted(found)
