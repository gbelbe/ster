"""Explore ▸ Open folder in editor (ctrl+e): hand the project folder to the person's code editor."""

from __future__ import annotations

from typing import Literal

from ster import editor_launch, project

from ._state import _AppState

# Typed as the literal because Textual's notify() takes one.
_WARNING: Literal["warning"] = "warning"


class _OpenEditorMixin(_AppState):
    """Mixin: the key that opens the project folder in VS Code or Zed, where the toolkit's findings show in the files."""

    def action_open_editor(self) -> None:  # noqa: V105  # Textual binds the action by name
        """Open the folder of the open file's project in a code editor; say which one, or why not."""
        if self._path is None:
            self.notify("There is no file open, so no folder to open.", severity=_WARNING)
            return
        found = editor_launch.find_editor()
        if found is None:
            self.notify(editor_launch.NOT_FOUND, severity=_WARNING)
            return
        folder = project.home_of(self._path)
        try:
            editor_launch.open_folder(found, folder)
        except OSError as error:
            self.notify(f"Couldn't start {found.label}: {error}", severity="error")
            return
        self.notify(f"Opened {folder} in {found.label}.")
