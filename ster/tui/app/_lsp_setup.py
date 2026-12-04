"""Settings ▸ Language server for .ttl files…: write an editor's extension and show the steps to set it up."""

from __future__ import annotations

from ster import lsp_setup, paths

from .. import lint
from ..choice_modal import ChoiceModal
from ..instructions_modal import InstructionsModal
from ._state import _AppState

_PROMPT = "Show the steps to set up a .ttl language server in…"


class _LspSetupMixin(_AppState):
    """Mixin: the Settings entry that helps an editor show turtle-lsp's findings in .ttl files."""

    def action_lsp_setup(self) -> None:  # noqa: V105  # Textual binds the action by name
        """Pick an editor, then show its steps (its extension is written first, where it needs one)."""
        options = [(editor.label, editor.id) for editor in lsp_setup.EDITORS]
        self.push_screen(ChoiceModal(_PROMPT, options), self._show_lsp_steps)

    def _show_lsp_steps(self, editor_id: str | None) -> None:
        if editor_id is None:
            return
        folder = paths.config_dir() / "lsp" / editor_id
        try:
            lsp_setup.write_extension(editor_id, folder)
        except OSError as error:
            self.notify(f"Could not write the extension to {folder}: {error}", severity="error")
            return
        label = next(e.label for e in lsp_setup.EDITORS if e.id == editor_id)
        text = lsp_setup.instructions(
            editor_id,
            str(program) if (program := lint.current().server_program()) else None,
            folder,
        )
        self.push_screen(InstructionsModal(f".ttl language server · {label}", text))
