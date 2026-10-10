"""Textual session list for the MCP query-trace timeline plugin."""

from __future__ import annotations

import webbrowser
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

from textual.app import ComposeResult
from textual.containers import Vertical, VerticalScroll
from textual.widgets import Button, Label, Static

from ster.query_trace import retention
from ster.query_trace.jsonl import read_events
from ster.query_trace.materialize import materialize_events

from .sessions import TraceSession, materialized_path, sessions_for_project

MAX_RUNS = 50  # widgets drawn; the rest of the history is in the browser timeline
_TIMELINE_ID = "trace-timeline"
_TIMELINE_PATH = "/query-trace/timeline"
_MB = 1024 * 1024


def _local(timestamp: str) -> datetime:
    """An event's UTC timestamp in the machine's own time zone."""
    return datetime.fromisoformat(timestamp.replace("Z", "+00:00")).astimezone()


def _size(num_bytes: int) -> str:
    if num_bytes >= _MB:
        return f"{num_bytes / _MB:.1f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.0f} KB"
    return f"{num_bytes} B"


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def _heading(day: date, today: date, count: int) -> str:
    names = {today: "Today, ", today - timedelta(days=1): "Yesterday, "}
    return f"{names.get(day, '')}{day.isoformat()} · {_plural(count, 'run')}"


class TracePanel(Vertical):
    """The project's recent runs, grouped by local day, with a summary and a way to open each in PROV-O.

    Only the latest :data:`MAX_RUNS` are drawn: the folder can hold thousands, and a widget per run
    would make the panel crawl. The browser timeline pages through all of them.
    """

    query_trace_base_url = (
        ""  # the running server, set by the Config modal; empty hides the timeline button
    )

    def __init__(
        self,
        project: Path | None,
        *,
        open_browser: Callable[[str], object] = webbrowser.open,
        materialize: Callable[[TraceSession], Path] | None = None,
        today: date | None = None,
    ) -> None:
        super().__init__()
        self.project = project
        self.sessions = sessions_for_project(project) if project else []
        self._open_browser = open_browser
        self._today = today or datetime.now().astimezone().date()

    def _summary(self) -> str:
        policy = retention.policy_from_environment()
        days = {_local(item.started).date() for item in self.sessions}
        used = sum(item.path.stat().st_size for item in self.sessions if item.path.exists())
        return (
            f"{_plural(len(self.sessions), 'run')} · {_plural(len(days), 'day')} · {_size(used)}"
            f"     (keeping {policy.days} days / {policy.max_bytes // _MB} MB)"
        )

    def compose(self) -> ComposeResult:
        yield Static(
            "MCP query sessions for the current project. Select a session to open its PROV-O trace.",
            classes="cfg-tab-intro",
        )
        if not self.sessions:
            yield Static("No recorded query sessions.", id="trace-empty")
            return
        yield Static(self._summary(), id="trace-summary")
        if self.query_trace_base_url:
            yield Button("Open the full timeline in the browser", id=_TIMELINE_ID)
        shown = self.sessions[:MAX_RUNS]
        with VerticalScroll(id="trace-sessions"):
            current: date | None = None
            for session in shown:
                day = _local(session.started).date()
                if day != current:
                    current = day
                    count = sum(1 for item in shown if _local(item.started).date() == day)
                    yield Static(_heading(day, self._today, count), classes="trace-day")
                moment = _local(session.started)
                yield Label(
                    f"{session.question or 'Unnamed query'}\n"
                    f"{session.status} · {moment:%H:%M %Z} · {session.event_count} events",
                    classes="trace-session-label",
                )
                yield Button("Open PROV-O trace", id=f"trace-provo-{session.run_id}")
            if len(self.sessions) > len(shown):
                yield Static(
                    f"Showing the latest {len(shown)} of {len(self.sessions)} runs. "
                    "Older runs are in the full timeline.",
                    id="trace-more",
                )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id == _TIMELINE_ID:
            self._open_browser(f"{self.query_trace_base_url.rstrip('/')}{_TIMELINE_PATH}")
            return
        if not button_id.startswith("trace-"):
            return
        _, _view, run_id = button_id.split("-", 2)
        session = next((item for item in self.sessions if item.run_id == run_id), None)
        if session is None:
            return
        output = materialized_path(session)
        materialize_events(read_events(session.path)).serialize(destination=output, format="trig")
        self._open_browser(output.as_uri())
        self.app.notify("Opened PROV-O trace", severity="information")
