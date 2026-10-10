"""Keeping the trace folder to a number of days and a size, oldest whole days first."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from ster.query_trace import jsonl, retention
from ster.query_trace.jsonl import JsonlTraceRecorder
from ster.query_trace.retention import Policy

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

TODAY = date(2026, 10, 10)
TEXT = "utf-8"
MB = 1024 * 1024
KB = 1024
STAMP = "2026-10-10T08:00:00Z"


def _day(root: Path, day: date, size: int = KB, runs: int = 1) -> Path:
    folder = root / f"{day.year:04d}" / f"{day.month:02d}" / f"{day.day:02d}"
    folder.mkdir(parents=True, exist_ok=True)
    for index in range(runs):
        (folder / f"run-{day.isoformat()}-{index}.jsonl").write_bytes(b"x" * size)
    return folder


def _days_left(root: Path) -> list[str]:
    return sorted(p.name for p in root.glob("*/*/*") if p.is_dir())


def test_days_older_than_the_limit_are_deleted(tmp_path):
    _day(tmp_path, date(2026, 8, 31))
    _day(tmp_path, TODAY)
    retention.prune(tmp_path, Policy(days=30, max_bytes=MB), TODAY)
    assert _days_left(tmp_path) == ["10"]
    assert (tmp_path / "2026" / "10" / "10").is_dir()


def test_the_last_day_inside_the_limit_is_kept(tmp_path):
    _day(tmp_path, date(2026, 9, 11))  # exactly 29 days back: inside a 30-day window
    _day(tmp_path, date(2026, 9, 10))  # 30 days back: outside
    retention.prune(tmp_path, Policy(days=30, max_bytes=MB), TODAY)
    assert (tmp_path / "2026" / "09" / "11").is_dir()
    assert not (tmp_path / "2026" / "09" / "10").exists()


def test_oldest_days_are_deleted_until_under_the_size_cap(tmp_path):
    for offset in (3, 2, 1):
        _day(tmp_path, date(2026, 10, 10 - offset), size=4 * KB)
    _day(tmp_path, TODAY, size=KB)
    retention.prune(tmp_path, Policy(days=30, max_bytes=9 * KB), TODAY)
    assert _days_left(tmp_path) == ["08", "09", "10"]


def test_today_is_never_deleted_even_when_over_the_cap(tmp_path):
    _day(tmp_path, date(2026, 10, 9), size=4 * KB)
    _day(tmp_path, TODAY, size=40 * KB)
    deleted = retention.prune(tmp_path, Policy(days=30, max_bytes=KB), TODAY)
    assert _days_left(tmp_path) == ["10"]
    assert [d.name for d in deleted] == ["09"]


def test_empty_year_and_month_folders_are_removed(tmp_path):
    _day(tmp_path, date(2025, 1, 5))
    _day(tmp_path, TODAY)
    retention.prune(tmp_path, Policy(days=30, max_bytes=MB), TODAY)
    assert not (tmp_path / "2025").exists()


def test_only_day_folders_are_touched(tmp_path):
    (tmp_path / "answers").mkdir()
    (tmp_path / "answers" / "a.json").write_bytes(b"x" * 50 * KB)
    (tmp_path / "notes").mkdir()
    (tmp_path / "2019").mkdir()  # a year folder with no month/day inside is not a day
    _day(tmp_path, TODAY)
    retention.prune(tmp_path, Policy(days=1, max_bytes=KB), TODAY)
    assert (tmp_path / "answers" / "a.json").is_file()
    assert (tmp_path / "notes").is_dir()


def test_a_folder_that_is_not_there_is_not_an_error(tmp_path):
    assert retention.prune(tmp_path / "nope", Policy(days=1, max_bytes=1), TODAY) == []


def test_a_file_vanishing_during_pruning_is_ignored(tmp_path, monkeypatch):
    _day(tmp_path, date(2026, 8, 1), runs=3)
    real = Path.unlink

    def racing(self, *args, **kwargs):
        real(self, *args, **kwargs)
        raise FileNotFoundError(self)

    monkeypatch.setattr(Path, "unlink", racing)
    retention.prune(tmp_path, Policy(days=30, max_bytes=MB), TODAY)


def test_the_limits_come_from_the_environment():
    policy = retention.policy_from_environment(
        {"STER_QUERY_TRACE_RETENTION_DAYS": "7", "STER_QUERY_TRACE_MAX_MB": "10"}
    )
    assert policy == Policy(days=7, max_bytes=10 * MB)


@pytest.mark.parametrize("bad", ["", "abc", "0", "-3", "1.5"])
def test_invalid_limits_fall_back_to_the_defaults(bad):
    policy = retention.policy_from_environment(
        {"STER_QUERY_TRACE_RETENTION_DAYS": bad, "STER_QUERY_TRACE_MAX_MB": bad}
    )
    assert policy == Policy(days=30, max_bytes=100 * MB)


def test_recording_prunes_at_the_first_run_and_then_once_per_day(tmp_path, monkeypatch):
    pruned: list[date] = []
    monkeypatch.setattr(jsonl.retention, "prune", lambda d, p, today: pruned.append(today) or [])
    stamps = iter([STAMP, STAMP, "2026-10-11T00:00:05Z"])
    monkeypatch.setattr(jsonl, "utc_now", lambda: next(stamps))
    recorder = JsonlTraceRecorder(tmp_path)
    recorder.start_run("a")
    recorder.start_run("b")
    recorder.start_run("c")
    assert pruned == [date(2026, 10, 10), date(2026, 10, 11)]


def test_a_failing_prune_does_not_stop_recording(tmp_path, monkeypatch):
    def boom(*_args):
        raise OSError("disk says no")

    monkeypatch.setattr(jsonl.retention, "prune", boom)
    ref = JsonlTraceRecorder(tmp_path).start_run("q")
    assert any(p.name == f"{ref.run_id}.jsonl" for p in tmp_path.rglob("*.jsonl"))


def test_starting_to_record_moves_flat_files_and_ignores_the_folder_in_git(tmp_path):
    (tmp_path / "run-old.jsonl").write_text("{}\n", encoding=TEXT)
    JsonlTraceRecorder(tmp_path).start_run("q")
    assert not (tmp_path / "run-old.jsonl").exists()
    assert (tmp_path / ".gitignore").is_file()
