"""Explore ▸ Open folder in editor (e): hand the project folder to the person's code editor."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from ster import editor_extension, editor_launch, lsp_setup, project

from .. import lint
from ..choice_modal import ChoiceModal
from ..instructions_modal import InstructionsModal
from ._state import _AppState

# Typed as the literal because Textual's notify() takes one.
_WARNING: Literal["warning"] = "warning"
_PROMPT = "Open the folder in…"
_SET_UP, _AS_IT_IS = "setup", "open"
_NO_NODE = (
    "{editor} does not have turtle-lsp's extension, and building it needs Node.js (npm and npx), which ster did not "
    "find. Settings ▸ Language server for .ttl files… has the steps."
)
_NO_SERVER = (
    "{editor} does not have turtle-lsp's extension, but ster did not find the turtle-lsp program to put in it. "
    "Settings ▸ Language server for .ttl files… says where to get it."
)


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
            self._open_in(found[0], folder)
        else:
            self._choose_editor(found, folder)

    def _choose_editor(self, found: list[editor_launch.FoundEditor], folder: Path) -> None:
        """Several editors are on PATH: ask which one gets the folder (escape starts none)."""
        options = [(editor.label, str(position)) for position, editor in enumerate(found)]

        def chosen(position: str | None) -> None:
            if (
                position is not None
            ):  # a label has spaces, which a widget id cannot, so the value is the position
                self._open_in(found[int(position)], folder)

        self.push_screen(ChoiceModal(_PROMPT, options), chosen)

    def _open_in(self, found: editor_launch.FoundEditor, folder: Path) -> None:
        """Open *folder* in *found*; a VS Code editor is first asked what it has, which takes a moment, off the UI thread."""
        editor = lsp_setup.editor_by_label(found.label)
        if editor is None or editor.family != lsp_setup.VSCODE:
            self._launch_editor(found, folder)
            return

        def ask() -> None:
            missing = editor_extension.is_missing(found.command)
            self.call_from_thread(self._after_asking, editor, found, folder, missing)

        self.run_worker(ask, thread=True, group="editor-extension", exclusive=True)

    def _after_asking(
        self,
        editor: lsp_setup.Editor,
        found: editor_launch.FoundEditor,
        folder: Path,
        missing: bool,
    ) -> None:
        """The editor has turtle-lsp's extension: open. It lacks it: offer to put it there, when that can be done."""
        if not missing:
            self._launch_editor(found, folder)
        elif editor_extension.missing_tools():
            self.notify(_NO_NODE.format(editor=editor.label), severity=_WARNING)
            self._launch_editor(found, folder)
        elif lint.current().server_program() is None:
            self.notify(_NO_SERVER.format(editor=editor.label), severity=_WARNING)
            self._launch_editor(found, folder)
        else:
            options = [("Set up and open", _SET_UP), ("Open as it is", _AS_IT_IS)]

            def chosen(choice: str | None) -> None:
                if choice == _SET_UP:
                    self._set_up_extension(editor, found, folder)
                elif choice == _AS_IT_IS:
                    self._launch_editor(found, folder)

            prompt = f"{editor.label} does not show turtle-lsp's findings yet. Set it up first?"
            self.push_screen(ChoiceModal(prompt, options), chosen)

    def _set_up_extension(
        self, editor: lsp_setup.Editor, found: editor_launch.FoundEditor, folder: Path
    ) -> None:
        """Write, build and install the extension off the UI thread, saying each step; then open the folder."""
        program = lint.current().server_program()
        server = str(program) if program else None

        def work() -> None:
            problem = editor_extension.set_up(
                editor,
                found.command,
                editor_extension.extension_folder(editor.id),
                server,
                lambda text: self.call_from_thread(self.notify, text),
            )
            self.call_from_thread(self._after_set_up, editor, found, folder, problem)

        self.run_worker(work, thread=True, group="editor-extension", exclusive=True)

    def _after_set_up(
        self,
        editor: lsp_setup.Editor,
        found: editor_launch.FoundEditor,
        folder: Path,
        problem: str | None,
    ) -> None:
        if problem is None:
            self.notify(
                f"turtle-lsp's extension is installed in {editor.label}. "
                'In a window that was already open, run "Developer: Reload Window".'
            )
        else:
            self.notify(
                f"Could not set up turtle-lsp in {editor.label}: {problem}. Opening the folder anyway.",
                severity="error",
            )
        self._launch_editor(found, folder)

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
