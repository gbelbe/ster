"""Which files ster reads as RDF, and the RDF files directly inside one folder.

Shared by the command line, which searches the folder it was started in, and the terminal editor, whose
file chooser offers the same files. Neither may import the other, so the answer lives here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

RDF_SUFFIXES: Final = frozenset({".ttl", ".rdf", ".jsonld", ".owl", ".n3", ".trig", ".nt"})
NEVER_SEARCHED: Final = frozenset({"node_modules", "__pycache__"})


def is_rdf_file(path: Path) -> bool:
    """True when *path* is a file whose suffix ster reads as RDF (any letter case)."""
    return path.is_file() and path.suffix.lower() in RDF_SUFFIXES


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
