"""Step definitions for the query trace panel in Config."""

from __future__ import annotations

import asyncio
import json
from datetime import date

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from textual.app import App, ComposeResult
from textual.widgets import Button, Label, Static

from ster.plugins.query_trace.panel import MAX_RUNS, TracePanel

scenarios("../features/mcp/trace_panel.feature")

TODAY = date(2026, 10, 10)
TEXT = "utf-8"


@pytest.fixture
def ctx(tmp_path, monkeypatch) -> dict:
    monkeypatch.setenv("STER_QUERY_TRACE_RETENTION_DAYS", "30")
    monkeypatch.setenv("STER_QUERY_TRACE_MAX_MB", "100")
    return {"project": tmp_path, "server": ""}


@given(parsers.parse("a project with {count:d} recorded runs"))
def _runs(ctx, count):
    folder = ctx["project"] / ".ster" / "query-traces"
    folder.mkdir(parents=True)
    for number in range(count):
        first = {
            "event": "run_started",
            "event_id": f"e{number}a",
            "run_id": f"run-{number:04d}",
            "trace_id": "t",
            "sequence": 1,
            "timestamp": f"2026-10-10T10:{number % 60:02d}:00Z",
            "payload": {"question": f"question {number}", "agent_question": f"question {number}"},
        }
        last = {**first, "event": "run_completed", "event_id": f"e{number}b", "sequence": 2}
        last["payload"] = {"status": "completed"}
        (folder / f"run-{number:04d}.jsonl").write_text(
            json.dumps(first) + "\n" + json.dumps(last) + "\n", encoding=TEXT
        )
    ctx["count"] = count


@given(parsers.parse('the ster server is at "{url}"'))
def _server(ctx, url):
    ctx["server"] = url


@when("the trace panel is opened")
def _open(ctx):
    panel = TracePanel(ctx["project"], today=TODAY)
    panel.query_trace_base_url = ctx["server"]

    async def scenario() -> list[str]:
        class Host(App[None]):
            def compose(self) -> ComposeResult:
                yield panel

        async with Host().run_test(size=(110, 40)) as pilot:
            await pilot.pause()
            ctx["buttons"] = [w.id for w in panel.query(Button)]
            return [
                str(w.render())
                for w in panel.query("Label, Static, Button")
                if isinstance(w, (Label, Static, Button))
            ]

    ctx["texts"] = asyncio.run(scenario())


@then(parsers.parse("it summarises {count:d} runs and the limits that apply"))
def _summary(ctx, count):
    assert any(
        t.startswith(f"{count} runs · ") and "keeping 30 days / 100 MB" in t for t in ctx["texts"]
    )


@then(parsers.parse("it lists only the latest {count:d} runs under their days"))
def _listed(ctx, count):
    assert count == MAX_RUNS
    assert len([t for t in ctx["texts"] if t.startswith("question ")]) == count
    assert any(t.startswith("Today, 2026-10-10 · ") for t in ctx["texts"])


@then("it says older runs are in the full timeline")
def _older(ctx):
    assert any("Older runs are in the full timeline." in t for t in ctx["texts"])


@then("a button opens the server's query trace timeline")
def _button(ctx):
    assert "trace-timeline" in ctx["buttons"]
