"""The trace of one raw SPARQL run: its steps, in order, and how it ends.

``sparql_payload`` decides what happens to a query; this module records it. A run is planned, then (if the query is
allowed) generated and started, then it either completes or fails. The sequence numbers of those events are counted
here, so a step added later is a line in one place and not a renumbering across two functions.
"""

from __future__ import annotations

import time
import traceback
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from .query_trace import Event, TraceRef, get_recorder
from .query_trace.recorder import QueryTraceRecorder

STEP_ID: Final = "raw-sparql"
TRACE_RESULT_LIMIT: Final = (
    20  # rows of an answer kept in its trace: enough to read, small enough to store
)
_FIRST_STEP_EVENT: Final = 2  # the run's own start is event 1
_TRACEBACK_FRAMES: Final = (
    8  # frames of an exception's traceback kept in a trace: the end, where it broke
)
_TRACEBACK_CHARS: Final = 4000
# What the caller of start_run may say about who is asking; each is recorded with the run.
_WHO_ASKED: Final = (
    "agent_session_id",
    "agent_question",
    "token_usage",
    "agent_session_question",
    "agent",
)


@dataclass(frozen=True)
class Failure:
    """Why a run ended badly: the code an agent can branch on, the message, and whatever else is known.

    *timed* says the run had started executing, so its duration is worth recording.
    """

    code: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)
    timed: bool = False


def exception_details(exc: BaseException) -> dict[str, str]:
    """What a trace keeps about an exception beyond its message: its type and the end of its traceback."""
    return {"error_type": type(exc).__name__, "traceback": _traceback_tail(exc)}


def _traceback_tail(exc: BaseException) -> str:
    """The end of *exc*'s traceback as text, bounded: enough to see where it broke without filling a trace."""
    lines = traceback.format_exception(exc, limit=-_TRACEBACK_FRAMES)
    return "".join(lines)[-_TRACEBACK_CHARS:]


class SparqlRun:
    """One run of a raw SPARQL query, as the trace sees it. Create it with :meth:`begin`."""

    def __init__(self, recorder: QueryTraceRecorder, trace: TraceRef, query: str) -> None:
        self._recorder = recorder
        self._trace = trace
        self._query = query
        self._sequence = _FIRST_STEP_EVENT - 1
        self._started = time.perf_counter()

    @classmethod
    def begin(cls, query: str, who: Mapping[str, Any]) -> SparqlRun:
        """Start the run for *query* and plan its one step. *who* names who is asking, if anyone."""
        recorder = get_recorder()
        trace = recorder.start_run(
            query,
            transport="shared_sparql",
            query_type="raw_sparql",
            **{key: who.get(key) for key in _WHO_ASKED},
        )
        run = cls(recorder, trace, query)
        run._emit(
            "step_planned",
            {
                "step_kind": "raw_sparql_execution",
                "objective": "Execute the supplied read-only SPARQL query.",
                "natural_language": "Run the user's SPARQL query against the open graph.",
            },
        )
        return run

    def executing(self) -> None:
        """The query is allowed and about to run."""
        self._emit("query_generated", {"query_id": self._id(), "query": self._query})
        self._emit("step_started")

    def completed(
        self, result: Any, bindings: list[dict[str, Any]], token_usage: Mapping[str, Any] | None
    ) -> dict[str, Any]:
        """Record the answer and end the run completed; the trace reference to hand back."""
        rows = result.rows
        self._emit(
            "step_completed",
            {
                "status": "completed",
                "query_id": self._id(),
                "query": self._query,
                "result_id": f"{self._id()}-result",
                "row_count": len(rows),
                "columns": result.columns,
                "result_rows": rows[:TRACE_RESULT_LIMIT],
                "result_truncated": len(rows) > TRACE_RESULT_LIMIT,
                "domain_bindings": bindings,
                "duration_ms": self._duration_ms(),
                "token_usage": token_usage,
            },
        )
        self._recorder.finish(self._trace, status="completed", row_count=len(rows))
        return self.trace_payload()

    def fail(self, failure: Failure) -> dict[str, Any]:
        """Record the failed step and end the run failed; the error an agent is told.

        The same fields go to the trace and to the answer, so what the agent read and what was recorded agree, and
        a run never stays open: it ends failed, with the reason.
        """
        payload: dict[str, Any] = {
            "status": "failed",
            "error_code": failure.code,
            "error_message": failure.message,
            **failure.details,
        }
        if failure.timed:
            payload["duration_ms"] = self._duration_ms()
        self._emit("step_failed", payload)
        self._recorder.finish(
            self._trace,
            status="failed",
            error_code=failure.code,
            error_message=failure.message,
            **failure.details,
        )
        return {
            "error": failure.code,
            "message": failure.message,
            **failure.details,
            "trace": self.trace_payload(),
        }

    def trace_payload(self) -> dict[str, Any]:
        """Stable trace IDs, without exposing where the trace is stored."""
        if not self._recorder.enabled():
            return {"enabled": False}
        return {
            "run_id": self._trace.run_id,
            "trace_id": self._trace.trace_id,
            "enabled": self._recorder.enabled(),
        }

    def _id(self) -> str:
        return f"{self._trace.run_id}:{STEP_ID}"

    def _duration_ms(self) -> float:
        return round((time.perf_counter() - self._started) * 1000, 3)

    def _emit(self, event: str, payload: dict[str, Any] | None = None) -> None:
        self._sequence += 1
        self._recorder.record(
            Event(
                event=event,
                run_id=self._trace.run_id,
                trace_id=self._trace.trace_id,
                sequence=self._sequence,
                step_id=STEP_ID,
                payload=payload or {},
            )
        )
