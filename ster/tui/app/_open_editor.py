"""Explore ▸ Open folder in editor (e): hand the project folder to the person's code editor."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from ster import editor_launch, project

from ..choice_modal import ChoiceModal
from ..instructions_modal import InstructionsModal
from ._state import _AppState

# Typed as the literal because Textual's notify() takes one.
_WARNING: Literal["warning"] = "warning"
_PROMPT = "Open the folder in…"


class _OpenEditorMixin(_AppState):
    """Mixin: the key that opens the project folder in a code editor, where turtle-lsp's findings show in the files."""

    def action_open_editor(self) -> None:  # noqa: V105  # Textual binds the action by name
        """Open the folder of the open file's project in a code editor; say which one, or why not."""
        if self._path is None:
            self.notify("There is no file open, so no folder to open.", severity=_WARNING)
            return
        found = editor_launch.find_editors()
        folder = project.home_of(self._path)
        if not found:
            self._explain_no_editor()
        elif len(found) == 1:
            self._launch_editor(found[0], folder)
        else:
            self._choose_editor(found, folder)

    def _choose_editor(self, found: list[editor_launch.FoundEditor], folder: Path) -> None:
        """Several editors are on PATH: ask which one gets the folder (escape starts none)."""
        options = [(editor.label, str(position)) for position, editor in enumerate(found)]

        def chosen(position: str | None) -> None:
            if (
                position is not None
            ):  # a label has spaces, which a widget id cannot, so the value is the position
                self._launch_editor(found[int(position)], folder)

        self.push_screen(ChoiceModal(_PROMPT, options), chosen)

    def _explain_no_editor(self) -> None:
        """No editor command on PATH: when one is installed as an application, give the command that puts it there."""
        installed = editor_launch.find_installed_editor()
        if installed is None:
            self.notify(editor_launch.NOT_FOUND, severity=_WARNING)
            return
        self.push_screen(
            InstructionsModal(
                f"Add {installed.label} to PATH", editor_launch.not_on_path_steps(installed)
            )
        )

    def _launch_editor(self, found: editor_launch.FoundEditor, folder: Path) -> None:
        try:
            editor_launch.open_folder(found, folder)
        except OSError as error:
            self.notify(f"Couldn't start {found.label}: {error}", severity="error")
            return
        self.notify(f"Opened {folder} in {found.label}.")
