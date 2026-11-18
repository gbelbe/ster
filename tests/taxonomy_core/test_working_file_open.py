"""Opening files in place of the open session (``ster.working_file.open_session``).

Like the switch, this is about *when* each injected side effect runs, so the effects are recorded in order.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.working_file import MissingWorkingFile, SwitchOutcome, open_session

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

FLUSH, LOAD, APPLY = "flush", "load", "apply"


class _Recorder:
    def __init__(self, taxonomy: object = "model") -> None:
        self.calls: list[str] = []
        self.taxonomy = taxonomy
        self.loaded_with: tuple[Path, list[Path]] | None = None
        self.applied_with: tuple[object, Path, list[Path]] | None = None
        self.fail_load = False

    def flush(self) -> None:
        self.calls.append(FLUSH)

    def load(self, editable: Path, context: list[Path]) -> object:
        self.calls.append(LOAD)
        self.loaded_with = (editable, context)
        if self.fail_load:
            raise ValueError("unreadable")
        return self.taxonomy

    def apply(self, taxonomy: object, editable: Path, context: list[Path]) -> None:
        self.calls.append(APPLY)
        self.applied_with = (taxonomy, editable, context)


def _files(tmp_path: Path, *names: str) -> list[Path]:
    paths = [tmp_path / name for name in names]
    for path in paths:
        path.write_text("x")
    return paths


def _open(rec: _Recorder, editable: Path, context: list[Path]) -> SwitchOutcome:
    return open_session(editable, context, flush=rec.flush, load=rec.load, apply=rec.apply)


def test_the_pending_edit_is_flushed_then_the_files_are_read_then_installed(tmp_path: Path) -> None:
    gear, parts = _files(tmp_path, "gear.ttl", "parts.ttl")
    rec = _Recorder()
    _open(rec, gear, [parts])
    assert rec.calls == [FLUSH, LOAD, APPLY]


def test_the_files_are_read_and_installed_with_the_roles_asked_for(tmp_path: Path) -> None:
    gear, parts, more = _files(tmp_path, "gear.ttl", "parts.ttl", "more.ttl")
    rec = _Recorder(taxonomy="the-model")
    _open(rec, gear, [parts, more])
    assert rec.loaded_with == (gear, [parts, more])
    assert rec.applied_with == ("the-model", gear, [parts, more])


def test_the_outcome_names_the_roles_and_says_a_reload_happened(tmp_path: Path) -> None:
    gear, parts = _files(tmp_path, "gear.ttl", "parts.ttl")
    assert _open(_Recorder(), gear, [parts]) == SwitchOutcome(gear, [parts], reloaded=True)


def test_one_file_with_no_context_is_opened(tmp_path: Path) -> None:
    (gear,) = _files(tmp_path, "gear.ttl")
    rec = _Recorder()
    outcome = _open(rec, gear, [])
    assert (outcome.editable, outcome.context) == (gear, [])
    assert rec.calls == [FLUSH, LOAD, APPLY]


def test_a_missing_file_to_edit_refuses_before_anything_runs(tmp_path: Path) -> None:
    rec = _Recorder()
    with pytest.raises(MissingWorkingFile, match="gone.ttl is no longer on disk"):
        _open(rec, tmp_path / "gone.ttl", [])
    assert rec.calls == []


def test_a_missing_context_file_refuses_before_anything_runs(tmp_path: Path) -> None:
    (gear,) = _files(tmp_path, "gear.ttl")
    rec = _Recorder()
    with pytest.raises(MissingWorkingFile, match="gone.ttl is no longer on disk"):
        _open(rec, gear, [tmp_path / "gone.ttl"])
    assert rec.calls == []


def test_a_file_that_cannot_be_read_leaves_the_session_as_it_was(tmp_path: Path) -> None:
    gear, parts = _files(tmp_path, "gear.ttl", "parts.ttl")
    rec = _Recorder()
    rec.fail_load = True
    with pytest.raises(ValueError, match="unreadable"):
        _open(rec, gear, [parts])
    assert rec.calls == [FLUSH, LOAD]  # flushed (the old session is safe), never installed
