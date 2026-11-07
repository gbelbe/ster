"""Step definitions for keeping query traces tidy."""

from __future__ import annotations

import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster.query_trace import jsonl, retention
from ster.query_trace.jsonl import JsonlTraceRecorder
from ster.query_trace.retention import Policy

scenarios("../../features/mcp/trace_storage.feature")

TODAY = date(2026, 10, 10)
KB = 1024
MB = 1024 * KB
TEXT = "utf-8"


@pytest.fixture
def ctx(tmp_path) -> dict:
    return {"dir": tmp_path / "query-traces", "policy": Policy(days=30, max_bytes=100 * MB)}


def _day(root: Path, day: date, size: int = KB) -> Path:
    folder = root / f"{day.year:04d}" / f"{day.month:02d}" / f"{day.day:02d}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"run-{day.isoformat()}.jsonl").write_bytes(b"x" * size)
    return folder


@when(parsers.parse("a tool call is traced on {day}"))
def _traced_on(ctx, day, monkeypatch):
    stamp = f"{day}T10:00:00Z"
    monkeypatch.setattr(jsonl, "utc_now", lambda: stamp)
    ctx["ref"] = JsonlTraceRecorder(ctx["dir"]).start_run("q")


@when("a tool call is traced")
def _traced(ctx):
    ctx["ref"] = JsonlTraceRecorder(ctx["dir"]).start_run("q")


@when("ster starts recording")
def _starts(ctx):
    JsonlTraceRecorder(ctx["dir"]).start_run("q")


@given("trace files written before day folders existed")
def _flat(ctx):
    ctx["dir"].mkdir(parents=True)
    # recording starts with the real date and the default retention: a fixed day would age out one day
    written = datetime.now(UTC).replace(hour=9, minute=0, second=0, microsecond=0) - timedelta(
        days=3
    )
    path = ctx["dir"] / "run-a.jsonl"
    path.write_text("{}\n", encoding=TEXT)
    os.utime(path, (written.timestamp(), written.timestamp()))
    ctx["flat"] = {"run-a.jsonl": written.strftime("%Y/%m/%d")}


@given("traces from 40 days ago and from today")
def _old_and_new(ctx):
    _day(ctx["dir"], date(2026, 9, 1))
    _day(ctx["dir"], TODAY)


@given("three days of traces that together exceed the size limit")
def _three_days(ctx):
    for day in (date(2026, 10, 7), date(2026, 10, 8), date(2026, 10, 9)):
        _day(ctx["dir"], day, size=4 * KB)
    ctx["policy"] = Policy(days=30, max_bytes=9 * KB)


@given("today's traces alone exceed the size limit")
def _today_too_big(ctx):
    _day(ctx["dir"], TODAY, size=40 * KB)
    ctx["policy"] = Policy(days=30, max_bytes=KB)


@given("retention cannot delete a folder")
def _cannot_delete(monkeypatch):
    def boom(*_args):
        raise OSError("read-only")

    monkeypatch.setattr(jsonl.retention, "prune", boom)


@given(
    parsers.parse("the retention limits are set to {days:d} days and {mb:d} MB in the environment")
)
def _env(ctx, days, mb, monkeypatch):
    monkeypatch.setenv("STER_QUERY_TRACE_RETENTION_DAYS", str(days))
    monkeypatch.setenv("STER_QUERY_TRACE_MAX_MB", str(mb))
    ctx["expected"] = Policy(days=days, max_bytes=mb * MB)


@when("retention runs")
def _retention_runs(ctx):
    if "expected" in ctx:
        ctx["policy"] = retention.policy_from_environment()
        return
    ctx["deleted"] = retention.prune(ctx["dir"], ctx["policy"], TODAY)


@then(parsers.parse("its trace file is under {folder} in the trace folder"))
def _under(ctx, folder):
    assert (ctx["dir"] / folder / f"{ctx['ref'].run_id}.jsonl").is_file()


@then("each file is under the day it was written")
def _moved(ctx):
    for name, day in ctx["flat"].items():
        assert (ctx["dir"] / day / name).is_file()
    assert not list(ctx["dir"].glob("run-*.jsonl"))


@then("the old day is deleted and today is kept")
def _old_gone(ctx):
    assert not (ctx["dir"] / "2026" / "09").exists()
    assert (ctx["dir"] / "2026" / "10" / "10").is_dir()


@then("the oldest days are deleted until the folder is under the limit")
def _oldest_gone(ctx):
    left = sorted(p.name for p in ctx["dir"].glob("*/*/*") if p.is_dir())
    assert left == ["08", "09"]


@then("today's traces are kept")
def _today_kept(ctx):
    assert (ctx["dir"] / "2026" / "10" / "10").is_dir()


@then("the trace is still written")
def _written(ctx):
    assert list(ctx["dir"].rglob(f"{ctx['ref'].run_id}.jsonl"))


@then("those limits are used")
def _limits(ctx):
    assert ctx["policy"] == ctx["expected"]


@then("the trace folder ignores everything in it")
def _ignored(ctx):
    assert "*" in (ctx["dir"] / ".gitignore").read_text(encoding=TEXT).splitlines()
