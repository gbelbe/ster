"""The taxonomy repositories: the file adapter of :class:`~ster.core.ports.TaxonomyRepository`, and a fake in memory.

The core owns the port and imports neither; the composition root picks the repository a front-end gets.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Sequence
from pathlib import Path

from ..model import Taxonomy


class FileRepository:
    """Taxonomies in RDF files, read and written by :mod:`ster.store` (the write is atomic)."""

    def load(
        self,
        path: Path,
        progress: Callable[[int, str], None] | None = None,
        context: list[Path] | None = None,
        unlock: Sequence[Path] = (),
    ) -> Taxonomy:
        from .. import (
            store,  # noqa: PLC0415  # looked up per call, so a patched store.load is the one used
        )

        return store.load(path, progress_callback=progress, context=context, unlock=unlock)

    def save(self, taxonomy: Taxonomy, path: Path) -> None:
        from .. import (
            store,  # noqa: PLC0415  # looked up per call, so a patched store.save is the one used
        )

        store.save(taxonomy, path)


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
        unlock: Sequence[Path] = (),
    ) -> Taxonomy:
        if progress is not None:
            progress(100, "Done")
        try:
            taxonomy = copy.deepcopy(self._taxonomies[Path(path)])
        except KeyError:
            raise FileNotFoundError(path) from None
        taxonomy.unlocked_files = set(map(Path, unlock)) & set(
            map(Path, context or ())
        )  # as store.load
        return taxonomy

    def save(self, taxonomy: Taxonomy, path: Path) -> None:
        self._taxonomies[Path(path)] = copy.deepcopy(taxonomy)
