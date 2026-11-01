"""The taxonomy repositories: the file adapter of :class:`~ster.core.ports.TaxonomyRepository`, and a fake in memory.

The core owns the port and imports neither; the composition root picks the repository a front-end gets.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path

from ..model import Taxonomy


class FileRepository:
    """Taxonomies in RDF files, read and written by :mod:`ster.store` (the write is atomic)."""

    def load(
        self,
        path: Path,
        progress: Callable[[int, str], None] | None = None,
        context: list[Path] | None = None,
    ) -> Taxonomy:
        from ._load_save import load  # noqa: PLC0415

        return load(path, progress_callback=progress, context=context)

    def save(self, taxonomy: Taxonomy, path: Path) -> None:
        from ._load_save import save  # noqa: PLC0415

        save(taxonomy, path)


class InMemoryRepository:
    """Taxonomies kept by path in memory, for tests: no file, no format, no cache.

    Like a file, it hands out a fresh copy on every load and keeps a snapshot on every save, so a taxonomy edited
    after a save is not what the next load returns.
    """

    def __init__(self, taxonomies: dict[Path, Taxonomy] | None = None) -> None:
        self._taxonomies = {Path(path): copy.deepcopy(t) for path, t in (taxonomies or {}).items()}

    def load(
        self,
        path: Path,
        progress: Callable[[int, str], None] | None = None,
        context: list[Path] | None = None,
    ) -> Taxonomy:
        if progress is not None:
            progress(100, "Done")
        try:
            return copy.deepcopy(self._taxonomies[Path(path)])
        except KeyError:
            raise FileNotFoundError(path) from None

    def save(self, taxonomy: Taxonomy, path: Path) -> None:
        self._taxonomies[Path(path)] = copy.deepcopy(taxonomy)
