"""TaxonomyService — the single transactional pipeline for every mutation.

``execute`` runs one command (later: a batch) as a transaction:
per-file lock → optimistic-concurrency check → clone → apply → persist →
swap → bump version. A failure discards the clone, so the live model and the
file on disk are never left half-changed. (The validation gate lands in Phase 3,
between *apply* and *persist*.)
"""

from __future__ import annotations

import copy
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

from ..exceptions import SkostaxError
from ..model import Taxonomy
from .commands import Command
from .commands.base import renames_of
from .history import History, Step, depth_for, files_touched, label_for
from .locked_references import dangling_message, locked_references
from .ports import Persistence, Validator, Workspace
from .validation import ValidationReport

_FAILED: Final = "failed"  # a CommandResult status
_REJECTED: Final = "rejected"

# Told (path, {old URI: new URI}) after a committed command renames entities.
RenameListener = Callable[[Path, dict[str, str]], None]


@dataclass(frozen=True)
class CommandResult:
    """Outcome of a command: applied, rejected (stale version), or failed (domain/validation)."""

    status: Literal["ok", "failed", "rejected"]
    version: int | None = None
    affected_uris: tuple[str, ...] = ()
    error: str | None = None
    validation: ValidationReport | None = None  # delta issues (warnings on ok, errors on block)

    @property
    def ok(self) -> bool:
        return self.status == "ok"


class TaxonomyService:
    """Owns the loaded workspace as the single source of truth for mutations."""

    def __init__(
        self,
        workspace: Workspace,
        persistence: Persistence,
        validator: Validator | None = None,
    ) -> None:
        self._workspace = workspace
        self._persistence = persistence
        self._validator = validator
        self._versions: dict[Path, int] = {}
        self._locks: dict[Path, threading.Lock] = {}
        self._guard = threading.Lock()
        self._rename_listeners: list[RenameListener] = []
        self._history: dict[Path, History] = {}

    def add_rename_listener(self, listener: RenameListener) -> None:
        """Call *listener(path, {old: new})* after a committed command renames URIs.

        The service touches no file itself; this is how state keyed by URI outside
        the model (the remembered graph layout) follows a rename.
        """
        self._rename_listeners.append(listener)

    def _notify_renames(self, command: Command, before: Taxonomy, path: Path) -> None:
        self._tell_renames(path, renames_of(command, before))

    def version(self, path: Path) -> int:
        """Current optimistic-concurrency version for *path* (0 before any commit)."""
        return self._versions.get(path, 0)

    def _lock_for(self, path: Path) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(path, threading.Lock())

    def _validate_delta(self, before: Taxonomy, after: Taxonomy) -> ValidationReport | None:
        """Issues the change introduces (None when no validator is configured)."""
        if self._validator is None:
            return None
        return ValidationReport.delta(self._validator.check(before), self._validator.check(after))

    def execute(
        self, command: Command, *, base_version: int | None = None, persist: bool = True
    ) -> CommandResult:
        """Run *command* as a transaction; see module docstring for the pipeline.

        ``persist=False`` mutates + validates + swaps the in-memory authority but skips
        the (potentially slow) disk write — the caller is then responsible for persisting
        the new authority (e.g. the TUI writes it on a background worker so edits stay
        snappy on large ontologies)."""
        path = command.target_path
        with self._lock_for(path):
            current = self._versions.get(path, 0)
            if base_version is not None and base_version != current:
                return CommandResult(
                    _REJECTED,
                    version=current,
                    error=f"version conflict: based on {base_version}, current is {current}",
                )
            taxonomy = self._workspace.taxonomies.get(path)
            if taxonomy is None:
                return CommandResult(_FAILED, error=f"no taxonomy loaded for {path}")

            working = copy.deepcopy(taxonomy)
            try:
                affected = command.apply(working)
            except SkostaxError as exc:
                return CommandResult(_FAILED, error=str(exc))

            if (dangling := self._dangling_rename(command, taxonomy)) is not None:
                return CommandResult(_FAILED, error=dangling)

            report = self._validate_delta(taxonomy, working)
            if report is not None and report.blocks():
                return CommandResult(
                    _FAILED,
                    error=f"change introduces {len(report.errors)} validation error(s)",
                    validation=report,
                )

            if persist:
                self._persistence.save(working, path)
            self._workspace.taxonomies[path] = working  # atomic swap of the authority
            new_version = current + 1
            self._versions[path] = new_version
            self._remember(command, taxonomy, affected, path)
            self._notify_renames(command, taxonomy, path)
            return CommandResult(
                "ok", version=new_version, affected_uris=affected, validation=report
            )

    @staticmethod
    def _dangling_rename(command: Command, before: Taxonomy) -> str | None:
        """Why *command* must not run: it renames something a read-only file still refers to; None when it may."""
        renames = renames_of(command, before)
        found = locked_references(before, renames) if renames else {}
        return dangling_message(renames, found) if found else None

    # ── undo and redo ──────────────────────────────────────────────────────────

    def _remember(
        self, command: Command, before: Taxonomy, affected: tuple[str, ...], path: Path
    ) -> None:
        """Keep the model *command* replaced, so the change can be undone."""
        undone = {new: old for old, new in renames_of(command, before).items()}
        step = Step(before, label_for(command, affected), affected, undone)
        self._history.setdefault(path, History()).record(step, depth_for(before))

    def history(self, path: Path) -> tuple[list[str], list[str]]:
        """What undo would undo, and what redo would redo, most recent first."""
        history = self._history.get(path)
        return history.labels() if history is not None else ([], [])

    def clear_history(self, path: Path) -> None:
        """Forget what can be undone: the file changed under the session, or was replaced."""
        history = self._history.get(path)
        if history is not None:
            history.clear()

    def undo(
        self, path: Path, *, base_version: int | None = None, persist: bool = True
    ) -> CommandResult:
        """Put back the model the last change replaced. ``persist`` and ``base_version`` are as in :meth:`execute`."""
        return self._travel(path, base_version, persist, forward=False)

    def redo(
        self, path: Path, *, base_version: int | None = None, persist: bool = True
    ) -> CommandResult:
        """Do again the change that was last undone."""
        return self._travel(path, base_version, persist, forward=True)

    def _travel(
        self, path: Path, base_version: int | None, persist: bool, *, forward: bool
    ) -> CommandResult:
        """Undo or redo one change, as a committed change of its own: persisted, swapped in, version bumped."""
        word = "redo" if forward else "undo"
        with self._lock_for(path):
            version = self._versions.get(path, 0)
            if base_version is not None and base_version != version:
                return CommandResult(
                    _REJECTED,
                    version=version,
                    error=f"version conflict: based on {base_version}, current is {version}",
                )
            history = self._history.get(path)
            step = None
            if history is not None:
                step = history.next_redo() if forward else history.next_undo()
            current = self._workspace.taxonomies.get(path)
            if history is None or step is None or current is None:
                return CommandResult(_FAILED, error=f"nothing to {word}")
            refused = self._locked_by(step, current, path)
            if refused is not None:
                return CommandResult(
                    _FAILED,
                    error=f"{refused.name} is read-only now: unlock it to {word} this change",
                )
            # What is on disk and what may be edited belong to the session, not to the model put back.
            step.model.context_baseline = copy.deepcopy(current.context_baseline)
            step.model.set_unlocked(current.unlocked_files)
            if persist:
                self._persistence.save(step.model, path)
            self._workspace.taxonomies[path] = step.model
            self._versions[path] = version + 1
            (history.moved_forward if forward else history.moved_back)(current)
            self._tell_renames(path, step.renames)
            moved = (*step.renames, *step.renames.values())
            affected = tuple(dict.fromkeys((*step.affected, *moved)))
            return CommandResult("ok", version=version + 1, affected_uris=affected)

    @staticmethod
    def _locked_by(step: Step, current: Taxonomy, path: Path) -> Path | None:
        """A context file the change is in that is read-only now, if any."""
        uris = (*step.affected, *step.renames, *step.renames.values())
        touched = files_touched(current, step.model, uris, path)
        return next((f for f in sorted(touched) if not current.is_unlocked(f)), None)

    def _tell_renames(self, path: Path, renamed: dict[str, str]) -> None:
        if renamed:
            for listener in self._rename_listeners:
                listener(path, renamed)
