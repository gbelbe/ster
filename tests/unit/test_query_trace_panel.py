"""The Config panel's list of recorded runs: capped, grouped by local day, with a summary."""

from __future__ import annotations

import asyncio
import json
import time
from datetime import date
from pathlib import Path

import pytest
from textual.app import App, ComposeResult
from textual.widgets import Button, Label, Static

from ster.plugins.query_trace.panel import MAX_RUNS, TracePanel

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

TEXT = "utf-8"
TODAY = date(2026, 10, 10)
LIMITS = {"STER_QUERY_TRACE_RETENTION_DAYS": "30", "STER_QUERY_TRACE_MAX_MB": "100"}
SERVER = "http://127.0.0.1:8765"
EXTRA_RUNS = 10


@pytest.fixture(autouse=True)
def _paris(monkeypatch):
    """The machine's own time zone is what the panel shows; pin one so the tests do not depend on it."""
    monkeypatch.setenv("TZ", "Europe/Paris")
    time.tzset()
    for name, value in LIMITS.items():
        monkeypatch.setenv(name, value)
    yield
    monkeypatch.undo()
    time.tzset()


def _run(project: Path, number: int, stamp: str, question: str | None = None) -> None:
    folder = project / ".ster" / "query-traces"
    folder.mkdir(parents=True, exist_ok=True)
    run_id = f"run-{number:04d}"
    first = {
        "event": "run_started",
        "event_id": f"e-{number}-1",
        "run_id": run_id,
        "trace_id": "t",
        "sequence": 1,
        "timestamp": stamp,
        "payload": {"question": question or "", "agent_question": question},
    }
    last = {**first, "event": "run_completed", "event_id": f"e-{number}-2", "sequence": 2}
    last["payload"] = {"status": "completed"}
    (folder / f"{run_id}.jsonl").write_text(
        json.dumps(first) + "\n" + json.dumps(last) + "\n", encoding=TEXT
    )


def _many(project: Path, count: int) -> None:
    """*count* runs, one a minute, the newest at 2026-10-10 12:00 UTC (14:00 in Paris)."""
    for number in range(count):
        minute = count - 1 - number
        day = 10 if minute < 24 * 60 else 9
        clock = f"{12 - minute // 60 % 24:02d}:{59 - minute % 60:02d}" if day == 10 else "08:00"
        _run(project, number, f"2026-10-{day:02d}T{clock}:00Z", f"question {number}")


def _texts(panel: TracePanel) -> list[str]:
    async def scenario() -> list[str]:
        class Host(App[None]):
            def compose(self) -> ComposeResult:
                yield panel

        async with Host().run_test(size=(110, 40)) as pilot:
            await pilot.pause()
            return [
                str(w.render())
                for w in panel.query("Label, Static, Button")
                if isinstance(w, (Label, Static, Button))
            ]

    return asyncio.run(scenario())


def _panel(project: Path, **kwargs) -> TracePanel:
    base_url = kwargs.pop("base_url", "")
    panel = TracePanel(project, today=TODAY, **kwargs)
    panel.query_trace_base_url = base_url
    return panel


def test_the_panel_shows_at_most_fifty_runs_newest_first(tmp_path):
    _many(tmp_path, MAX_RUNS + EXTRA_RUNS)
    labels = [t for t in _texts(_panel(tmp_path)) if t.startswith("question ")]
    assert len(labels) == MAX_RUNS
    assert labels[0].startswith(f"question {MAX_RUNS + EXTRA_RUNS - 1}")


def test_newest_first_follows_the_time_not_the_run_id(tmp_path):
    # Regression: run ids are random, and the list was ordered by file name.
    _run(tmp_path, 1, "2026-10-10T12:00:00Z", "newest")
    _run(tmp_path, 2, "2026-10-10T08:00:00Z", "oldest")
    _run(tmp_path, 3, "2026-10-10T10:00:00Z", "middle")
    labels = [t.splitlines()[0] for t in _texts(_panel(tmp_path)) if t.endswith(" events")]
    assert labels == ["newest", "middle", "oldest"]


def test_runs_are_grouped_under_a_heading_per_local_day_with_their_count(tmp_path):
    _run(tmp_path, 1, "2026-10-10T08:00:00Z", "today one")
    _run(tmp_path, 2, "2026-10-10T09:00:00Z", "today two")
    _run(tmp_path, 3, "2026-10-09T08:00:00Z", "yesterday one")
    _run(tmp_path, 4, "2026-10-01T08:00:00Z", "older one")
    texts = _texts(_panel(tmp_path))
    assert "Today, 2026-10-10 · 2 runs" in texts
    assert "Yesterday, 2026-10-09 · 1 run" in texts
    assert "2026-10-01 · 1 run" in texts


def test_a_run_just_after_local_midnight_belongs_to_the_local_day(tmp_path):
    _run(tmp_path, 1, "2026-10-09T22:30:00Z", "after midnight in paris")  # 00:30 on the 10th there
    assert "Today, 2026-10-10 · 1 run" in _texts(_panel(tmp_path))


def test_a_run_shows_its_time_in_the_machines_zone(tmp_path):
    _run(tmp_path, 1, "2026-10-10T12:05:00Z", "lunch")
    assert any("14:05 CEST" in t for t in _texts(_panel(tmp_path)))


def test_a_run_without_a_question_is_labelled_unnamed(tmp_path):
    _run(tmp_path, 1, "2026-10-10T12:00:00Z", None)
    assert any(t.startswith("Unnamed query") for t in _texts(_panel(tmp_path)))


def test_the_summary_line_counts_runs_days_and_size(tmp_path):
    _run(tmp_path, 1, "2026-10-10T12:00:00Z", "a")
    _run(tmp_path, 2, "2026-10-09T12:00:00Z", "b")
    summary = next(t for t in _texts(_panel(tmp_path)) if "runs ·" in t)
    assert summary.startswith("2 runs · 2 days · ")
    assert "KB" in summary or " B" in summary


def test_the_summary_names_the_retention_limits_and_follows_the_environment(tmp_path, monkeypatch):
    _run(tmp_path, 1, "2026-10-10T12:00:00Z", "a")
    monkeypatch.setenv("STER_QUERY_TRACE_RETENTION_DAYS", "7")
    monkeypatch.setenv("STER_QUERY_TRACE_MAX_MB", "10")
    summary = next(t for t in _texts(_panel(tmp_path)) if "runs ·" in t or "run ·" in t)
    assert "keeping 7 days / 10 MB" in summary


def test_older_runs_are_pointed_to_the_browser_timeline_when_not_all_are_shown(tmp_path):
    _many(tmp_path, MAX_RUNS + EXTRA_RUNS)
    texts = _texts(_panel(tmp_path))
    assert (
        f"Showing the latest {MAX_RUNS} of {MAX_RUNS + EXTRA_RUNS} runs. Older runs are in the full timeline."
        in texts
    )


def test_no_older_runs_note_when_everything_is_shown(tmp_path):
    _many(tmp_path, 3)
    assert not any("Older runs" in t for t in _texts(_panel(tmp_path)))


def test_the_timeline_button_opens_the_servers_timeline_page(tmp_path):
    _run(tmp_path, 1, "2026-10-10T12:00:00Z", "a")
    opened: list[str] = []
    panel = TracePanel(tmp_path, today=TODAY, open_browser=opened.append)
    panel.query_trace_base_url = SERVER

    async def scenario() -> None:
        class Host(App[None]):
            def compose(self) -> ComposeResult:
                yield panel

        async with Host().run_test(size=(110, 40)) as pilot:
            await pilot.click("#trace-timeline")

    asyncio.run(scenario())
    assert opened == [f"{SERVER}/query-trace/timeline"]


def test_no_timeline_button_without_a_server_url(tmp_path):
    _run(tmp_path, 1, "2026-10-10T12:00:00Z", "a")
    texts = _texts(_panel(tmp_path))
    assert not any("full timeline in the browser" in t for t in texts)


def test_an_empty_project_still_shows_the_empty_message(tmp_path):
    assert "No recorded query sessions." in _texts(_panel(tmp_path))
