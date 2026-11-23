"""What can be done to a session's files, and in what order: the operations any front-end calls.

:mod:`ster.session_files` says what the files *are*; this module says how they change. The terminal editor
and the HTTP API both lock a file, unlock one, or place a new entity, and they must do it the same way, so
the steps and their order live here and each front-end supplies only what is its own (repainting, answering
a question). Like :mod:`ster.working_file`, effects are injected as arguments, so the order is testable
without a screen or a server.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from .edit_target import CREATE, Choice, Decision, Intent, choose_target
from .session_files import SessionFiles, file_facts, kind_of, remember

if TYPE_CHECKING:
    from .model import Taxonomy


def apply_roles(taxonomy: Taxonomy, files: SessionFiles) -> None:
    """Make *taxonomy* agree with *files* about which context files may be edited."""
    taxonomy.unlocked_files = set(files.unlocked)


def change_lock(
    files: SessionFiles,
    path: Path,
    *,
    locked: bool,
    flush: Callable[[], None],
    apply: Callable[[SessionFiles], None],
) -> SessionFiles:
    """Lock or unlock *path*, and return the session's files as they are now.

    The change is checked first, so a refusal (the main file, a file that is not open) changes nothing.
    Edits not yet written are flushed before the roles move, so locking a file never strands one; the
    choice is remembered last, once the change has been applied.
    """
    now = files.lock(path) if locked else files.unlock(path)
    flush()
    apply(now)
    remember(now)
    return now


def place_new(
    taxonomy: Taxonomy, files: SessionFiles, uri: str, last_edited: Path | None = None
) -> Decision:
    """Where the new entity *uri*, already in *taxonomy*, is saved: a file, a list to choose from, or a refusal.

    With no file beside the main one editable there is nothing to decide, and nothing is read.
    """
    if not files.unlocked:
        return Choice(files.main)
    intent = Intent(CREATE, new_uri=uri, entity_kind=kind_of(taxonomy, uri))
    return choose_target(
        intent, file_facts(taxonomy, files, uri), taxonomy.context_source.get, last_edited
    )


def record_placement(taxonomy: Taxonomy, files: SessionFiles, uri: str, target: Path) -> bool:
    """Save *uri* in *target*: True when that moves it out of the main file, which needs no record."""
    if target == files.main:
        return False
    taxonomy.context_source[uri] = target
    return True
