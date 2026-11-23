"""Where a new entity is written when the session holds several files.

A new class, property or concept belongs in one file. :func:`ster.edit_target.choose_target` decides from the
facts: the file whose namespace the new URI belongs to, else the one holding most entities of that kind, with
the file edited last as the tiebreaker. Only when that leaves several files does the person choose. With no
editable file beside the main one there is nothing to decide, and the entity stays in the main file.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from ster.edit_target import CREATE, Ask, Choice, Intent, choose_target
from ster.session_files import SessionFiles, file_facts, kind_of

from ..choice_modal import ChoiceModal
from ._state import _AppState

_SAVE_TO: Final = "Save it to…"


class _PlacementMixin(_AppState):
    """Mixin: record which file a freshly created entity is saved in."""

    def _place_created(self, uri: str) -> None:
        """Put the new entity *uri* in the file the policy chooses, asking only when it cannot."""
        files = self.session_files()
        if files is None or not files.unlocked:
            return
        decision = choose_target(
            Intent(CREATE, new_uri=uri, entity_kind=kind_of(self.tax, uri)),
            file_facts(self.tax, files, uri),
            self.tax.context_source.get,
            self._last_edited_file,
        )
        if isinstance(decision, Choice):
            self._save_in(uri, decision.file, files)
        elif isinstance(decision, Ask):
            self._ask_where(uri, decision.candidates, files)

    def _ask_where(self, uri: str, candidates: tuple[Path, ...], files: SessionFiles) -> None:
        """Nothing stands out: it stays in the main file unless one of *candidates* is chosen."""
        options = [(path.name, str(index)) for index, path in enumerate(candidates)]

        def chosen(value: str | None) -> None:
            if value is not None:
                self._save_in(uri, candidates[int(value)], files)

        self.push_screen(ChoiceModal(_SAVE_TO, options), chosen)

    def _save_in(self, uri: str, target: Path, files: SessionFiles) -> None:
        """Record that *uri* is saved in *target* (the main file needs no record), and say so."""
        self._last_edited_file = target
        if target == files.main:
            return
        self.tax.context_source[uri] = target
        self._schedule_save()
        self.notify(f"{target.name} will hold this new entity.", title="Files")
