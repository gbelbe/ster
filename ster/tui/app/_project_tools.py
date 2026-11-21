"""The menu's housekeeping on the open file: save a copy, clear the saved graphs, set up CI."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Final

from .. import project_tools
from ..choice_modal import ChoiceModal
from ..uri_modal import UriModal
from ._constants import _READ_ONLY_MESSAGE
from ._state import _AppState

_WARNING: Final = "warning"
_ERROR: Final = "error"
_CONFIRM: Final = "yes"
_COPY_SUFFIX: Final = "-copy.ttl"


class _ProjectToolsMixin(_AppState):
    """Mixin: the File, Settings and Check menu entries that act on the project rather than the ontology."""

    def action_save_copy(self) -> None:  # noqa: V105  # Textual binds the action by name
        """File ▸ Save a copy as… → ask for a name next to the file; the format follows the extension."""
        path = self._path
        if path is None:
            self.notify(_READ_ONLY_MESSAGE, severity=_WARNING)
            return

        def _on_name(destination: str | None) -> None:
            if destination:
                self._run_tool(lambda: project_tools.current().save_copy(path, Path(destination)))

        self.push_screen(
            UriModal("Save a copy as…", f"{path.parent}/", f"{path.stem}{_COPY_SUFFIX}"), _on_name
        )

    def action_clear_saved_graphs(self) -> None:  # noqa: V105  # Textual binds the action by name
        """Settings ▸ Clear saved graphs → after a yes, delete the cached graphs; files are untouched."""

        def _on_choice(choice: str | None) -> None:
            if choice == _CONFIRM:
                self._run_tool(lambda: project_tools.current().clear_saved_graphs())

        self.push_screen(
            ChoiceModal(
                "Delete the saved graphs? Your files are not touched; ster rebuilds them on the next open.",
                [("Delete the saved graphs", _CONFIRM), ("Keep them", "no")],
            ),
            _on_choice,
        )

    def action_create_ci_workflow(self) -> None:  # noqa: V105  # Textual binds the action by name
        """Check ▸ Create CI workflow → write the GitHub Actions workflow beside the file; never overwrites."""
        path = self._path
        if path is None:
            self.notify(_READ_ONLY_MESSAGE, severity=_WARNING)
            return
        self._run_tool(lambda: project_tools.current().create_ci_workflow(path.parent))

    def _run_tool(self, tool: Callable[[], str]) -> None:
        """Run one tool and tell the person what happened, or why it could not."""
        try:
            self.notify(tool())
        except (ValueError, OSError) as error:
            self.notify(str(error), severity=_ERROR)
