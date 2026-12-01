"""Where a new entity is written when the session holds several files.

A new class, property or concept belongs in one file. :func:`ster.edit_target.choose_target` decides from the
facts: the file whose namespace the new URI belongs to, else the one holding most entities of that kind, with
the file edited last as the tiebreaker. Only when that leaves several files does the person choose. With no
editable file beside the first one there is nothing to decide, and the entity stays in the first file. A
question the person leaves unanswered is not a silent default: they are told where the entity stays.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

from ster.edit_target import Ask, Choice
from ster.session import place_new, record_placement
from ster.session_files import SessionFiles

from ..choice_modal import ChoiceModal
from ._state import _AppState

_SAVE_TO: Final = "Save it to…"


class _PlacementMixin(_AppState):
    """Mixin: record which file a freshly created entity is saved in."""

    def _place_created(self, uri: str) -> None:
        """Put the new entity *uri* in the file the policy chooses, asking only when it cannot."""
        files = self.session_files()
        if files is None:
            return
        decision = place_new(self.tax, files, uri, self._last_edited_file)
        if isinstance(decision, Choice):
            self._save_in(uri, decision.file, files)
        elif isinstance(decision, Ask):
            self._ask_where(uri, decision.candidates, files)

    def _ask_where(self, uri: str, candidates: tuple[Path, ...], files: SessionFiles) -> None:
        """Nothing stands out: the person chooses among *candidates*, or says where it stays when they do not."""
        home = (
            files.first.parent
        )  # relative to the first file, so two files of one name are told apart
        options = [
            (os.path.relpath(path, home), str(index)) for index, path in enumerate(candidates)
        ]

        def chosen(value: str | None) -> None:
            if value is not None:
                self._save_in(uri, candidates[int(value)], files)
                return
            self._last_edited_file = files.first
            self.notify(f"{files.first.name} keeps this new entity.", title="Files")

        self.push_screen(ChoiceModal(_SAVE_TO, options), chosen)

    def _save_in(self, uri: str, target: Path, files: SessionFiles) -> None:
        """Record that *uri* is saved in *target* (the first file needs no record), and say so."""
        self._last_edited_file = target
        if not record_placement(self.tax, files, uri, target):
            return
        self._schedule_save()
        self.notify(f"{target.name} will hold this new entity.", title="Files")
