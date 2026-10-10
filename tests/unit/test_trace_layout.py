"""Where a run's trace file goes: one folder per day, one file per run."""

from __future__ import annotations

import os
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

from ster.query_trace import jsonl, layout
from ster.query_trace.jsonl import JsonlTraceRecorder, read_events
from ster.query_trace.model import Event

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

DAY = "2026-10-09T23:59:59.500000Z"
NEXT_DAY = "2026-10-10T00:00:01.000000Z"
TEXT = "utf-8"
TRACE_ID = re.compile(r"[0-9a-f]{32}")


def _clock(monkeypatch, *stamps: str) -> None:
    ticks = iter(stamps)
    monkeypatch.setattr(jsonl, "utc_now", lambda: next(ticks))


def _start(directory: Path):
    return JsonlTraceRecorder(directory).start_run("q")


def test_the_run_file_is_under_the_day_it_started(tmp_path, monkeypatch):
    _clock(monkeypatch, DAY, DAY)
    ref = _start(tmp_path)
    assert (tmp_path / "2026" / "10" / "09" / f"{ref.run_id}.jsonl").is_file()


def test_the_day_is_the_utc_day_of_the_timestamp():
    assert layout.day_dir(Path("t"), "2026-01-02T23:30:00+02:00") == Path("t/2026/01/02")
    assert layout.day_dir(Path("t"), "2026-01-02T23:30:00Z") == Path("t/2026/01/02")


def test_a_run_that_crosses_midnight_stays_in_one_file(tmp_path, monkeypatch):
    _clock(monkeypatch, DAY, DAY, NEXT_DAY)
    recorder = JsonlTraceRecorder(tmp_path)
    ref = recorder.start_run("q")
    recorder.finish(ref)
    assert len(layout.run_files(tmp_path)) == 1
    assert [e.event for e in read_events(layout.run_files(tmp_path)[0])] == [
        "run_started",
        "run_completed",
    ]


def test_run_files_are_found_in_day_folders_and_in_the_flat_folder(tmp_path):
    (tmp_path / "2026" / "10" / "09").mkdir(parents=True)
    (tmp_path / "2026" / "10" / "09" / "run-a.jsonl").write_text("{}", encoding=TEXT)
    (tmp_path / "run-b.jsonl").write_text("{}", encoding=TEXT)
    assert {p.name for p in layout.run_files(tmp_path)} == {"run-a.jsonl", "run-b.jsonl"}


def test_run_files_ignore_the_answers_folder_and_other_files(tmp_path):
    (tmp_path / "answers").mkdir()
    (tmp_path / "answers" / "a1.json").write_text("{}", encoding=TEXT)
    (tmp_path / "notes.jsonl").write_text("{}", encoding=TEXT)
    assert layout.run_files(tmp_path) == []


def test_run_files_of_a_missing_folder_is_empty(tmp_path):
    assert layout.run_files(tmp_path / "nope") == []


def test_path_for_finds_a_run_in_a_day_folder(tmp_path, monkeypatch):
    _clock(monkeypatch, DAY, DAY)
    recorder = JsonlTraceRecorder(tmp_path)
    ref = recorder.start_run("q")
    assert recorder.path_for(ref.run_id).parent == tmp_path / "2026" / "10" / "09"


def test_path_for_finds_a_run_in_another_recorders_day_folder(tmp_path, monkeypatch):
    _clock(monkeypatch, DAY, DAY)
    ref = _start(tmp_path)
    assert JsonlTraceRecorder(tmp_path).path_for(ref.run_id).is_file()


def test_path_for_an_unknown_run_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        JsonlTraceRecorder(tmp_path).path_for("run-nope")


def _flat(directory: Path, name: str, when: datetime) -> Path:
    path = directory / name
    path.write_text("{}\n", encoding=TEXT)
    stamp = when.timestamp()
    os.utime(path, (stamp, stamp))
    return path


def test_flat_files_are_moved_into_the_day_they_were_written(tmp_path):
    _flat(tmp_path, "run-a.jsonl", datetime(2026, 10, 8, 12, tzinfo=UTC))
    _flat(tmp_path, "run-b.jsonl", datetime(2026, 10, 9, 1, tzinfo=UTC))
    assert layout.migrate_flat(tmp_path) == 2  # noqa: PLR2004
    assert (tmp_path / "2026" / "10" / "08" / "run-a.jsonl").is_file()
    assert (tmp_path / "2026" / "10" / "09" / "run-b.jsonl").is_file()
    assert not list(tmp_path.glob("run-*.jsonl"))


def test_moving_is_done_once_and_leaves_an_existing_day_file_alone(tmp_path):
    day = tmp_path / "2026" / "10" / "08"
    day.mkdir(parents=True)
    (day / "run-a.jsonl").write_text("keep", encoding=TEXT)
    _flat(tmp_path, "run-a.jsonl", datetime(2026, 10, 8, 12, tzinfo=UTC))
    layout.migrate_flat(tmp_path)
    assert (day / "run-a.jsonl").read_text(encoding=TEXT) == "keep"
    assert layout.migrate_flat(tmp_path) == 0


def test_the_trace_id_is_a_w3c_trace_id_and_the_run_id_keeps_its_prefix(tmp_path):
    ref = _start(tmp_path)
    assert TRACE_ID.fullmatch(ref.trace_id)
    assert ref.run_id.startswith("run-")


def test_traces_with_the_old_trace_id_shape_are_still_read(tmp_path):
    path = tmp_path / "run-old.jsonl"
    event = Event("run_started", "run-old", "trace-abc", 1)
    path.write_text(__import__("json").dumps(event.as_dict()) + "\n", encoding=TEXT)
    assert next(iter(read_events(path))).trace_id == "trace-abc"


def test_the_folder_ignores_itself_in_git_and_the_file_is_never_overwritten(tmp_path):
    layout.ensure_gitignore(tmp_path)
    ignore = tmp_path / ".gitignore"
    assert "*" in ignore.read_text(encoding=TEXT).splitlines()
    ignore.write_text("# mine\n", encoding=TEXT)
    layout.ensure_gitignore(tmp_path)
    assert ignore.read_text(encoding=TEXT) == "# mine\n"


def test_a_folder_that_cannot_be_written_does_not_raise(tmp_path):
    (tmp_path / "file").write_text("x", encoding=TEXT)
    layout.ensure_gitignore(tmp_path / "file" / "child")  # a folder cannot be made below a file


def test_the_trace_root_of_a_journal_in_a_day_folder_is_the_trace_folder(tmp_path):
    assert layout.trace_root(tmp_path / "2026" / "10" / "09" / "run-a.jsonl") == tmp_path


def test_the_trace_root_of_a_loose_journal_is_its_own_folder(tmp_path):
    assert layout.trace_root(tmp_path / "run-a.jsonl") == tmp_path


def test_a_folder_that_only_looks_a_little_like_a_day_is_not_one(tmp_path):
    assert layout.trace_root(tmp_path / "x" / "10" / "09" / "run-a.jsonl") == tmp_path / "x/10/09"
    assert layout.trace_root(tmp_path / "26" / "10" / "09" / "run-a.jsonl") == tmp_path / "26/10/09"


def test_exports_are_kept_beside_the_trace_folder_not_inside_a_day(tmp_path):
    from ster.plugins.query_trace.sessions import TraceSession, materialized_path

    journal = tmp_path / "2026" / "10" / "09" / "run-a.jsonl"
    session = TraceSession("run-a", "t", "q", "completed", "s", "e", journal, 2)
    assert materialized_path(session) == tmp_path / "materialized" / "run-a.prov.trig"
