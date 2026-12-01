"""What the person picked in the file chooser, as plain values (no Textual).

The file chosen first is the one that can be edited; the files ticked after it are merged in read-only, as
``--context-files`` does on the command line.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from ster.rdf_files import is_rdf_file, is_searchable_folder


@dataclass(frozen=True)
class OpenChoice:  # noqa: V102  # a record of what the chooser hands back
    """The file to edit, the files shown beside it, and which of those may be edited too (the rest are read-only)."""

    first: Path
    context: tuple[Path, ...] = ()
    unlocked: tuple[
        Path, ...
    ] = ()  # the context files that may be edited too, a subset of *context*
    folder: Path | None = None  # the folder it was opened as a whole from, when it was


@dataclass(frozen=True)
class FolderPlan:  # noqa: V102  # a record of what opening a folder as a whole would do
    """What opening a folder as a whole starts from: its files, what was locked, the metamodel and whether asked."""

    files: tuple[Path, ...] = ()
    locked: tuple[Path, ...] = ()
    metamodel: Path | None = None
    asked: bool = True  # whether the metamodel question was already answered


def context_offered(
    editable: Path, beside: Iterable[Path], remembered: Iterable[Path]
) -> list[Path]:
    """The files the second question lists: the RDF files *beside* the one edited, by name, then those
    remembered from elsewhere (a file read beside it last time from another folder is still offered)."""
    nearby = sorted((path for path in beside if path != editable), key=lambda p: p.name.lower())
    elsewhere = dict.fromkeys(
        path for path in remembered if path != editable and path not in nearby
    )
    return [*nearby, *elsewhere]


def offered(path: Path) -> bool:
    """Whether the chooser lists *path*: a folder worth looking in, or a file ster reads as RDF."""
    return is_searchable_folder(path) or is_rdf_file(path)
