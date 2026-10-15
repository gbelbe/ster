"""Current-project query-trace session discovery."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ster.query_trace.jsonl import read_events
from ster.query_trace.layout import run_files, trace_root
from ster.query_trace.validation import validate_events


@dataclass(frozen=True)
class TraceSession:  # pylint: disable=too-many-instance-attributes  # one record of a run
    run_id: str
    trace_id: str
    question: str
    status: str
    started: str
    ended: str
    path: Path
    event_count: int
    agent_session_id: str | None = None
    agent_question: str | None = None
    agent_session_question: str | None = None


def trace_dir(project: Path) -> Path:
    """Where a project's query traces (and the answers beside them) are kept."""
    return project / ".ster" / "query-traces"


def trace_directory(file_path: Path | None) -> Path | None:
    """Where the running session's traces go: its file's project, or its endpoint's own folder.

    None when nothing names a graph (no file and no endpoint): there is no project to keep them in.
    """
    from ster import graph_origin  # noqa: PLC0415
    from ster.project import session_home  # noqa: PLC0415

    if file_path is None and graph_origin.current() is None:
        return None
    return trace_dir(session_home(file_path))


def sessions_for_events(events: list, path: Path) -> TraceSession:
    """Build the session summary of one run from its decoded events."""
    payload = events[0].payload
    session_question = payload.get("agent_session_question")
    token_usage = payload.get("token_usage")
    if isinstance(session_question, dict) and isinstance(token_usage, str):
        session_question, token_usage = token_usage, session_question
    return TraceSession(
        run_id=events[0].run_id,
        trace_id=events[0].trace_id,
        question=str(events[0].payload.get("question", "")),
        status=str(events[-1].payload.get("status", "failed")),
        started=events[0].timestamp,
        ended=events[-1].timestamp,
        path=path,
        event_count=len(events),
        agent_session_id=payload.get("agent_session_id"),
        agent_question=payload.get("agent_question"),
        agent_session_question=session_question,
    )


def sessions_for_project(project: Path) -> list[TraceSession]:
    """List valid trace journals under the current project's ``.ster`` folder."""
    directory = trace_dir(project)
    sessions: list[TraceSession] = []
    for path in run_files(directory):
        try:
            events = list(read_events(path))
        except ValueError:
            continue
        if validate_events(events):
            continue
        sessions.append(sessions_for_events(events, path))
    # Run ids are random, so the file order says nothing about when a run happened.
    return sorted(sessions, key=lambda item: item.started, reverse=True)


def materialized_path(session: TraceSession) -> Path:
    """Stable PROV-O/TriG output path for a recorded session."""
    output = trace_root(session.path) / "materialized" / f"{session.run_id}.prov.trig"
    output.parent.mkdir(parents=True, exist_ok=True)
    return output
