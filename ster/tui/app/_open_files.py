"""Choosing which files to open: at startup when there are none, and from the keyboard later.

The one rule is the same for every way ster is started: a session with no file, no model and no endpoint
asks which file to open (``_needs_file``), whether it was started from a terminal or from a launcher.
Picking files while a session is open replaces it: the pending edit is flushed, the new files are loaded,
and only then applied.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Final

from ster.working_file import open_session

from ..open_choice import OpenChoice
from ..open_files_modal import OpenFilesModal
from ..remembered_context import (
    folder_choice,
    folder_plan,
    remember_context,
    remember_metamodel,
    remembered_context,
    remembered_unlocked,
)
from ._state import _AppState

_ASKING: Final = "Choose a file to open."


class _OpenFilesMixin(_AppState):
    """Mixin: the file chooser, as the way in when there is nothing to open and as the ``o`` action."""

    def _ask_for_file(self) -> None:
        """Nothing to open: say so on the loading screen and ask."""
        self._set_loading_message(_ASKING)
        self.action_open_files()

    def action_open_files(self) -> None:
        """Open the chooser (the ``o`` binding), beside the open file or in the working folder."""
        if self._loader is not None:
            self.notify(
                "This session reads an endpoint; there is no file to open.", severity="warning"
            )
            return
        start = self._path.parent if self._path is not None else Path.cwd()
        self.push_screen(
            OpenFilesModal(
                start,
                remembered_context,
                remembered_unlocked,
                plan=folder_plan,
                remember_metamodel=remember_metamodel,
                folder_choice=folder_choice,
            ),
            self._on_files_chosen,
        )

    def _on_files_chosen(self, choice: OpenChoice | None) -> None:
        if choice is None:
            if self._needs_file:  # nothing was opened and nothing is open: leave
                self.exit()
            return
        # offered ticked, and marked editable, the next time it is chosen
        remember_context(choice.first, list(choice.context), list(choice.unlocked), choice.folder)
        if self._needs_file:
            self._begin_first_load(choice)
        else:
            self._unlocked_files = list(choice.unlocked)
            self._replace_session(choice)

    def _begin_first_load(self, choice: OpenChoice) -> None:
        """The session was waiting for a file: it is read now exactly as a file given at the start."""
        self._needs_file = False
        self._path = choice.first
        self._context_files = list(choice.context) or None
        self._unlocked_files = list(choice.unlocked)
        self.source = choice.first.name
        self.lang = self._lang_for(choice.first, self.lang)
        self.configured_langs = self._load_configured_langs(choice.first, self.lang)
        self._loading_from_file = True
        self._set_loading_message(f"Loading {choice.first.name}...")
        self._start_spinner()
        self._start_load_worker()

    def _replace_session(self, choice: OpenChoice) -> None:
        """Open *choice* in place of the open files, reading it off the UI thread."""
        self.run_worker(
            partial(self._open_worker, choice),
            thread=True,
            exclusive=True,
            group="working-file-switch",
            name="ster-open-files",
        )

    def _open_worker(self, choice: OpenChoice) -> None:
        self._change_session(
            partial(
                open_session,
                choice.first,
                list(choice.context),
                flush=self._flush_save,
                load=self._load_for_switch,
                apply=self._apply_from_worker,
            ),
            done=f"Opened {choice.first.name}.",
            failed=f"Could not read {choice.first.name}",
        )
