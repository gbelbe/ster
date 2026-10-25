"""Characterization of ``sparql_payload``: the exact trace it leaves, and the answer it hands back.

Pinned before the function was split into steps, so that split changes nothing observable. The query engine is
replaced by a stub, so what is pinned here is the orchestration — event order, sequence numbers, payload keys, the
error codes — not rdflib.
"""

from __future__ import annotations

import pytest

from ster import mcp_context as mc
from ster import sparql_run
from ster.model import Taxonomy
from ster.query_trace import Event, TraceRef
from ster.query_trace.recorder import NoOpTraceRecorder, set_recorder
from ster.sparql_query import QueryResult
from ster.view_links import TimelineOptions
from ster.view_payload import payload_with_view

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it


QUERY = "SELECT ?s WHERE { ?s ?p ?o }"
SUBJECT = "https://example.org/zoo#Dog"
RUN = TraceRef(run_id="run-1", trace_id="trace-1")
STEP = "raw-sparql"
ROWS_MATCHED = 5
ROWS_ASKED_FOR = 2
QUESTION_CONTEXT = {
    "agent_session_id": "session-1",
    "agent_question": "Which entities?",
    "token_usage": {"input": 3, "output": 4, "total": 7},
    "agent_session_question": "Investigate the zoo.",
    "agent": {"name": "claude"},
}


class SpyRecorder:
    """A recorder that remembers how it was driven instead of writing a journal."""

    def __init__(self) -> None:
        self.started: list[tuple[str, dict]] = []
        self.events: list[Event] = []
        self.finished: list[tuple[str, dict]] = []

    def start_run(self, question: str, **context) -> TraceRef:
        self.started.append((question, context))
        return RUN

    def record(self, event: Event) -> None:
        self.events.append(event)

    def finish(self, ref: TraceRef, status: str = "completed", **payload) -> None:
        assert ref == RUN
        self.finished.append((status, payload))

    def enabled(self) -> bool:
        return True

    def shape(self) -> list[tuple[str, int | None, str | None]]:
        return [(e.event, e.sequence, e.step_id) for e in self.events]


@pytest.fixture
def spy():
    recorder = SpyRecorder()
    set_recorder(recorder)
    yield recorder
    set_recorder(NoOpTraceRecorder())


def _engine_returns(monkeypatch, result: QueryResult) -> None:
    monkeypatch.setattr("ster.sparql_query.run_query_on_taxonomy", lambda *_a, **_k: result)


def _one_row() -> QueryResult:
    return QueryResult(columns=["s"], rows=[[SUBJECT]])


def test_a_successful_query_leaves_these_events_in_this_order(spy, monkeypatch):
    _engine_returns(monkeypatch, _one_row())

    mc.sparql_payload(Taxonomy(), QUERY)

    assert spy.shape() == [
        ("step_planned", 2, STEP),
        ("query_generated", 3, STEP),
        ("step_started", 4, STEP),
        ("step_completed", 5, STEP),
    ]
    assert all(e.run_id == RUN.run_id and e.trace_id == RUN.trace_id for e in spy.events)


def test_the_run_is_started_with_the_query_and_who_asked(spy, monkeypatch):
    _engine_returns(monkeypatch, _one_row())

    mc.sparql_payload(Taxonomy(), QUERY, **QUESTION_CONTEXT)

    assert spy.started == [
        (
            QUERY,
            {
                "transport": "shared_sparql",
                "query_type": "raw_sparql",
                "agent_session_id": "session-1",
                "agent_question": "Which entities?",
                "token_usage": {"input": 3, "output": 4, "total": 7},
                "agent_session_question": "Investigate the zoo.",
                "agent": {"name": "claude"},
            },
        )
    ]


def test_the_planned_and_generated_steps_say_what_is_about_to_run(spy, monkeypatch):
    _engine_returns(monkeypatch, _one_row())

    mc.sparql_payload(Taxonomy(), QUERY)

    planned, generated, started, _completed = spy.events
    assert planned.payload == {
        "step_kind": "raw_sparql_execution",
        "objective": "Execute the supplied read-only SPARQL query.",
        "natural_language": "Run the user's SPARQL query against the open graph.",
    }
    assert generated.payload == {"query_id": "run-1:raw-sparql", "query": QUERY}
    assert started.payload == {}


def test_the_completed_step_records_the_result_and_the_run_finishes_completed(spy, monkeypatch):
    _engine_returns(monkeypatch, _one_row())

    mc.sparql_payload(Taxonomy(), QUERY, token_usage={"total": 7})

    completed = spy.events[-1].payload
    duration = completed.pop("duration_ms")
    bindings = completed.pop("domain_bindings")
    assert isinstance(duration, float)
    assert [(b["variable"], b["value"], b["term_type"]) for b in bindings] == [
        ("s", SUBJECT, "uri")
    ]
    assert completed == {
        "status": "completed",
        "query_id": "run-1:raw-sparql",
        "query": QUERY,
        "result_id": "run-1:raw-sparql-result",
        "row_count": 1,
        "columns": ["s"],
        "result_rows": [[SUBJECT]],
        "result_truncated": False,
        "token_usage": {"total": 7},
    }
    assert spy.finished == [("completed", {"row_count": 1})]


def test_the_trace_keeps_only_the_first_twenty_rows_of_a_long_result(spy, monkeypatch):
    rows = [[f"https://example.org/zoo#E{i}"] for i in range(sparql_run.TRACE_RESULT_LIMIT + 5)]
    _engine_returns(monkeypatch, QueryResult(columns=["s"], rows=rows))

    mc.sparql_payload(Taxonomy(), QUERY)

    completed = spy.events[-1].payload
    assert completed["row_count"] == len(rows)
    assert completed["result_rows"] == rows[: sparql_run.TRACE_RESULT_LIMIT]
    assert completed["result_truncated"] is True


def test_a_successful_answer_has_the_columns_rows_count_type_and_trace(spy, monkeypatch):
    _engine_returns(monkeypatch, _one_row())

    out = mc.sparql_payload(Taxonomy(), QUERY)

    assert out["columns"] == ["s"]
    assert out["rows"] == [[SUBJECT]]
    assert out["row_count"] == 1
    assert out["query_type"] == "SELECT"
    assert out["trace"] == {"run_id": "run-1", "trace_id": "trace-1", "enabled": True}


def test_a_write_query_stops_after_the_plan_and_fails_the_run(spy, monkeypatch):
    _engine_returns(monkeypatch, _one_row())

    out = mc.sparql_payload(Taxonomy(), "INSERT DATA { <a> <b> <c> }")

    assert spy.shape() == [("step_planned", 2, STEP), ("step_failed", 3, STEP)]
    assert spy.events[-1].payload == {
        "status": "failed",
        "error_code": "read_only",
        "error_message": "This server accepts SELECT/ASK queries only.",
    }
    assert spy.finished == [
        (
            "failed",
            {
                "error_code": "read_only",
                "error_message": "This server accepts SELECT/ASK queries only.",
            },
        )
    ]
    assert out == {
        "error": "read_only",
        "message": "This server accepts SELECT/ASK queries only.",
        "trace": {"run_id": "run-1", "trace_id": "trace-1", "enabled": True},
    }


@pytest.mark.parametrize(
    ("result", "code"),
    [
        (QueryResult(columns=[], rows=[], error="Expected {"), "query_error"),
        (QueryResult(columns=[], rows=[], error="Query took too long", timed_out=True), "timeout"),
    ],
)
def test_an_engine_error_fails_the_step_with_its_code_and_the_time_it_took(
    spy, monkeypatch, result, code
):
    _engine_returns(monkeypatch, result)

    out = mc.sparql_payload(Taxonomy(), QUERY)

    assert spy.shape() == [
        ("step_planned", 2, STEP),
        ("query_generated", 3, STEP),
        ("step_started", 4, STEP),
        ("step_failed", 5, STEP),
    ]
    failed = spy.events[-1].payload
    assert isinstance(failed.pop("duration_ms"), float)
    assert failed == {"status": "failed", "error_code": code, "error_message": result.error}
    assert spy.finished == [("failed", {"error_code": code, "error_message": result.error})]
    assert out["error"] == code
    assert out["message"] == result.error
    assert out["trace"]["run_id"] == "run-1"


def test_an_exception_in_the_engine_is_the_runs_outcome_not_the_callers_problem(spy, monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("store is gone")

    monkeypatch.setattr("ster.sparql_query.run_query_on_taxonomy", boom)

    out = mc.sparql_payload(Taxonomy(), QUERY)

    assert spy.shape()[-1] == ("step_failed", 5, STEP)
    failed = spy.events[-1].payload
    assert failed["error_code"] == "query_failed"
    assert failed["error_message"] == "RuntimeError: store is gone"
    assert failed["error_type"] == "RuntimeError"
    assert "store is gone" in failed["traceback"]
    assert isinstance(failed["duration_ms"], float)
    status, finished = spy.finished[0]
    assert status == "failed"
    assert finished["error_code"] == "query_failed"
    assert finished["error_type"] == "RuntimeError"
    assert out["error"] == "query_failed"
    assert out["message"] == "RuntimeError: store is gone"
    assert out["error_type"] == "RuntimeError"


def test_the_timeout_option_reaches_the_engine(spy, monkeypatch):
    seen: dict = {}

    def engine(taxonomy, query, timeout=None):
        seen["timeout"] = timeout
        return _one_row()

    monkeypatch.setattr("ster.sparql_query.run_query_on_taxonomy", engine)

    mc.sparql_payload(Taxonomy(), QUERY, timeout=3.5)

    assert seen == {"timeout": 3.5}


def test_the_limit_option_caps_the_answer_but_not_the_trace_count(spy, monkeypatch):
    rows = [[f"https://example.org/zoo#E{i}"] for i in range(ROWS_MATCHED)]
    _engine_returns(monkeypatch, QueryResult(columns=["s"], rows=rows))

    out = mc.sparql_payload(Taxonomy(), QUERY, limit=ROWS_ASKED_FOR)

    assert out["rows"] == rows[:ROWS_ASKED_FOR]
    assert out["row_count"] == ROWS_MATCHED
    assert out["truncated"] is True
    assert spy.events[-1].payload["row_count"] == ROWS_MATCHED
    assert spy.finished == [("completed", {"row_count": ROWS_MATCHED})]


def test_the_view_is_built_from_what_ran_and_what_the_caller_asked_for(spy, monkeypatch):
    _engine_returns(monkeypatch, _one_row())
    seen: dict = {}

    def annotate(*args):
        seen["args"] = args
        return {"annotated": True}

    monkeypatch.setattr("ster.view_payload.annotate", annotate)
    taxonomy = Taxonomy()

    out = payload_with_view(
        taxonomy,
        QUERY,
        "timeline",
        "https://ster.local/",
        after="2020",
        before="2021",
        group="kind",
        lane="year",
        fold="all",
    )

    payload, got_taxonomy, result, query, view, base, date_range = seen["args"]
    assert out == {"annotated": True}
    assert got_taxonomy is taxonomy
    assert query == QUERY
    assert view == "timeline"
    assert base == "https://ster.local/"
    assert result.rows == [[SUBJECT]]
    assert payload["rows"] == [[SUBJECT]]
    assert date_range == TimelineOptions("2020", "2021", "kind", "year", "all")
