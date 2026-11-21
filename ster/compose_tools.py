"""The housekeeping tools the terminal editor offers on the open file, built from the command line's own parts.

Saving a copy is ``ster convert``, clearing is ``ster cache clear``, and the CI workflow is ``ster init-ci``: the menu
runs the same code, so the two cannot say different things. This module is in the composition root because it
reaches the store and the project scaffolder, which the editor itself may not import.
"""

from __future__ import annotations

from pathlib import Path

from . import init_ci, store
from .store import _cache

_WORKFLOW = Path(".github") / "workflows" / "taxonomy-ci.yml"


class ProjectFiles:
    """:class:`~ster.core.ports.ProjectTools` over the store and the CI scaffolder."""

    def save_copy(self, source: Path, destination: Path) -> str:
        if destination.exists():
            raise ValueError(f"{destination.name} already exists; pick another name.")
        try:
            written = store.convert(source, destination)
        except ValueError as error:
            raise ValueError(str(error)) from error
        return f"Saved a copy as {written.name}"

    def clear_saved_graphs(self) -> str:
        removed = _cache.clear_merged_caches()
        return f"Cleared {removed} saved file{'s' if removed != 1 else ''}."

    def create_ci_workflow(self, folder: Path) -> str:
        written, _config = init_ci.scaffold(folder, include_config=True)
        if not written:
            return f"The CI workflow already exists: {_WORKFLOW}"
        return f"Created {_WORKFLOW}"
