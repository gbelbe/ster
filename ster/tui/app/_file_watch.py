"""Follow the open files when another program changes them: reload the model and say what the change did."""

from __future__ import annotations

from pathlib import Path
from typing import Final, Literal

from ster import file_stamps

from ._state import _AppState

# How often the open files are looked at: a stat each, and the content only when one moved.
_WATCH_EVERY_S = 1.0
_INFO: Final = "information"  # the severity of a notice that asks nothing of the person


def change_notice(
    names: list[str], errors: int | None
) -> tuple[str, Literal["information", "warning"]]:
    """The message and severity shown once a change to *names* is in ster.

    *errors* is how many errors the check found after the reload; None when the check is off.
    """
    where = f"Change on {', '.join(names)} detected: updated in ster"
    if errors is None:
        return f"{where}.", _INFO
    if errors == 0:
        return f"{where}, no errors.", _INFO
    plural = "error" if errors == 1 else "errors"
    return f"{where}, with {errors} {plural}: press ! to fix.", "warning"


def unreadable_notice(names: list[str], reason: str) -> str:
    """The message shown when a changed file cannot be read: ster keeps what it had."""
    return f"Change on {', '.join(names)} detected but it cannot be read ({reason}): ster keeps the previous version."


class _FileWatchMixin(_AppState):
    """Mixin: look at the open files, and when another program changed one, reload and tell the person."""

    def _start_file_watch(self) -> None:
        """Begin watching the editable file and its context files (a session that reads a file only)."""
        if self._path is None or self._loader is not None or self._stamps is not None:
            return
        self._stamps = file_stamps.FileStamps([self._path, *(self._context_files or [])])
        if (
            self._watch_timer is None
        ):  # one poll for the life of the app, however often watching restarts
            self._watch_timer = self.set_interval(_WATCH_EVERY_S, self._poll_files)

    def _stop_file_watch(self) -> None:
        """Look at no file any more (the session reads an endpoint); :meth:`_start_file_watch` begins again."""
        self._stamps = None

    def _note_own_write(self) -> None:
        """ster just wrote its files: what they hold now is known, not somebody else's change."""
        if self._stamps is not None:
            self._stamps.accept()

    def _poll_files(self) -> None:
        """Reload when another program changed a watched file, unless ster is itself writing."""
        if (
            self._stamps is None
            or self._save_dirty
            or self._reloading
            or "save" in self._activities
        ):
            return
        if changed := self._stamps.changed():
            self._reloading = True
            self.run_worker(
                lambda: self._reload_worker(changed),
                thread=True,
                exclusive=True,
                group="ster-file-watch",
                name="ster-file-watch",
            )

    def _reload_worker(self, changed: list[Path]) -> None:
        """Read the files again off the UI thread; what comes back is handed to the UI thread."""
        from ..repository import current

        try:
            taxonomy = current().load(
                self._path, context=self._context_files, unlock=self._unlocked_files
            )
        except Exception as exc:  # noqa: BLE001  # any reason the file cannot be read is shown, never fatal
            self.call_from_thread(
                self._reload_failed,
                changed,
                str(exc).splitlines()[0] if str(exc) else type(exc).__name__,
            )
            return
        self.call_from_thread(self._reload_done, changed, taxonomy)

    def _reload_done(self, changed: list[Path], taxonomy: object) -> None:
        """Put the model read from the changed files in place, then tell the person what it holds."""
        self._reloading = False
        self._stamps.accept()
        self._swap_in_reloaded(taxonomy, keep_detail=True)
        self._push_to_web_views(taxonomy, [p.name for p in changed])
        errors = self._blocking_errors() if self._ontology_lint() is not None else None
        message, severity = change_notice(
            [p.name for p in changed], None if errors is None else len(errors)
        )
        self.notify(message, severity=severity)

    def _push_to_web_views(self, taxonomy: object, names: list[str]) -> None:
        """Give the open graph, map and timeline the reloaded model; their pages say which files changed."""
        from ster.tui.viewer_server import current  # noqa: PLC0415

        try:
            current().push_taxonomy(taxonomy, names)
        except Exception:  # noqa: BLE001  # a view of the old data is not worth failing the reload for
            pass

    def _reload_failed(self, changed: list[Path], reason: str) -> None:
        self._reloading = False
        self._stamps.accept()  # the broken text is known: say it once, not every second
        self.notify(unreadable_notice([p.name for p in changed], reason), severity="error")
