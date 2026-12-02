"""Explore ▸ Open folder in editor (e): hand the project folder to the person's code editor."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from ster import editor_launch, lsp_setup, project

from ..choice_modal import ChoiceModal
from ..instructions_modal import InstructionsModal
from ._state import _AppState

# Typed as the literal because Textual's notify() takes one.
_WARNING: Literal["warning"] = "warning"

_CREATE = "create"
_AS_IT_IS = "as-is"
_NO_PROJECT_FILE = f"This folder has no {lsp_setup.PROJECT_FILE}: the toolkit shows nothing in it"
_CHOICES = [
    (f"Create {lsp_setup.PROJECT_FILE}, then open the folder", _CREATE),
    ("Open the folder as it is", _AS_IT_IS),
]


class _OpenEditorMixin(_AppState):
    """Mixin: the key that opens the project folder in VS Code or Zed, where the toolkit's findings show in the files."""

    def action_open_editor(self) -> None:  # noqa: V105  # Textual binds the action by name
        """Open the folder of the open file's project in a code editor; say which one, or why not.

        A folder without the toolkit's project file shows no findings in the editor, so ster offers to create it first.
        """
        if self._path is None:
            self.notify("There is no file open, so no folder to open.", severity=_WARNING)
            return
        found = editor_launch.find_editor()
        if found is None:
            self._explain_no_editor()
            return
        folder = project.home_of(self._path)
        if lsp_setup.has_project_file(folder):
            self._launch_editor(found, folder)
            return
        self.push_screen(
            ChoiceModal(_NO_PROJECT_FILE, _CHOICES),
            lambda choice: self._after_project_file_choice(choice, found, folder),
        )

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

    def _after_project_file_choice(
        self, choice: str | None, found: editor_launch.FoundEditor, folder: Path
    ) -> None:
        """Escape does nothing; otherwise the project file is written when asked for, and the folder is opened."""
        if choice is None:
            return
        if choice == _CREATE:
            try:
                written = lsp_setup.write_project_file(folder)
            except OSError as error:
                self.notify(
                    f"Couldn't write {lsp_setup.PROJECT_FILE} in {folder}: {error}",
                    severity="error",
                )
                return
            self.notify(f"Created {written}.")
        self._launch_editor(found, folder)

    def _launch_editor(self, found: editor_launch.FoundEditor, folder: Path) -> None:
        try:
            editor_launch.open_folder(found, folder)
        except OSError as error:
            self.notify(f"Couldn't start {found.label}: {error}", severity="error")
            return
        self.notify(f"Opened {folder} in {found.label}.")
