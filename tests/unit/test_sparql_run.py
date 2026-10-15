"""The steps ``sparql_payload`` is made of: the run's trace, the execution, and the shaping of the answer."""

from __future__ import annotations

import pytest

from ster import mcp_context as mc
from ster import sparql_run
from ster.model import Taxonomy
from ster.query_trace import Event, TraceRef
from ster.query_trace.recorder import NoOpTraceRecorder, set_recorder
from ster.sparql_query import QueryResult
from ster.sparql_run import Failure, SparqlRun
from ster.view_links import TimelineOptions

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

RUN = TraceRef(run_id="r", trace_id="t")


class Spy:
    def __init__(self, enabled: bool = True) -> None:
        self.events: list[Event] = []
        self.finished: list[tuple[str, dict]] = []
        self.context: dict = {}
        self._enabled = enabled

    def start_run(self, question: str, **context) -> TraceRef:
        self.context = context
        return RUN

    def record(self, event: Event) -> None:
        self.events.append(event)

    def finish(self, ref: TraceRef, status: str = "completed", **payload) -> None:
        self.finished.append((status, payload))

    def enabled(self) -> bool:
        return self._enabled


@pytest.fixture
def spy():
    recorder = Spy()
    set_recorder(recorder)
    yield recorder
    set_recorder(NoOpTraceRecorder())


def _sequences(recorder: Spy) -> list[int]:
    return [e.sequence for e in recorder.events]


def test_a_run_numbers_its_events_from_two_without_gaps(spy):
    run = SparqlRun.begin("ASK {}", {})
    run.executing()
    run.completed(QueryResult(columns=[], rows=[]), [], None)

    assert _sequences(spy) == [2, 3, 4, 5]


def test_a_failure_takes_the_next_number_after_whatever_came_before(spy):
    run = SparqlRun.begin("ASK {}", {})
    run.fail(Failure("read_only", "no"))

    assert _sequences(spy) == [2, 3]


def test_begin_passes_on_only_the_five_things_it_knows_about_who_asked(spy):
    SparqlRun.begin("ASK {}", {"agent_question": "why", "view": "map", "limit": 3})

    assert spy.context == {
        "transport": "shared_sparql",
        "query_type": "raw_sparql",
        "agent_session_id": None,
        "agent_question": "why",
        "token_usage": None,
        "agent_session_question": None,
        "agent": None,
    }


def test_a_failure_that_had_not_started_executing_records_no_duration(spy):
    SparqlRun.begin("ASK {}", {}).fail(Failure("read_only", "no"))

    assert "duration_ms" not in spy.events[-1].payload


def test_a_timed_failure_records_how_long_the_run_lasted(spy):
    SparqlRun.begin("ASK {}", {}).fail(Failure("timeout", "slow", timed=True))

    assert spy.events[-1].payload["duration_ms"] >= 0


def test_a_failure_details_reach_the_trace_the_run_and_the_answer(spy):
    out = SparqlRun.begin("ASK {}", {}).fail(
        Failure("query_failed", "x", {"error_type": "KeyError"})
    )

    assert spy.events[-1].payload["error_type"] == "KeyError"
    assert spy.finished[0][1]["error_type"] == "KeyError"
    assert out["error_type"] == "KeyError"


def test_the_trace_reference_is_just_disabled_when_nothing_is_recorded():
    set_recorder(Spy(enabled=False))
    try:
        run = SparqlRun.begin("ASK {}", {})
        assert run.trace_payload() == {"enabled": False}
    finally:
        set_recorder(NoOpTraceRecorder())


def test_exception_details_names_the_type_and_bounds_the_traceback():
    def deep(n: int) -> None:
        if n:
            deep(n - 1)
        raise ValueError("bottom")

    with pytest.raises(ValueError) as caught:
        deep(sparql_run._TRACEBACK_FRAMES * 3)

    details = sparql_run.exception_details(caught.value)

    assert details["error_type"] == "ValueError"
    assert len(details["traceback"]) <= sparql_run._TRACEBACK_CHARS


# ── _execute ──────────────────────────────────────────────────────────────────


def test_execute_returns_the_result_when_the_query_answered(monkeypatch):
    answer = QueryResult(columns=["s"], rows=[["x"]])
    monkeypatch.setattr("ster.sparql_query.run_query_on_taxonomy", lambda *_a: answer)

    assert mc._execute(Taxonomy(), "SELECT ?s WHERE {}", None) is answer


@pytest.mark.parametrize(
    ("result", "code"),
    [
        (QueryResult(columns=[], rows=[], error="bad"), "query_error"),
        (QueryResult(columns=[], rows=[], error="slow", timed_out=True), "timeout"),
    ],
)
def test_execute_turns_an_engine_error_into_a_timed_failure(monkeypatch, result, code):
    monkeypatch.setattr("ster.sparql_query.run_query_on_taxonomy", lambda *_a: result)

    failure = mc._execute(Taxonomy(), "SELECT ?s WHERE {}", None)

    assert failure == Failure(code, result.error, timed=True)


def test_execute_turns_an_exception_into_a_failure_that_names_it(monkeypatch):
    def boom(*_a):
        raise KeyError("k")

    monkeypatch.setattr("ster.sparql_query.run_query_on_taxonomy", boom)

    failure = mc._execute(Taxonomy(), "SELECT ?s WHERE {}", None)

    assert isinstance(failure, Failure)
    assert failure.code == "query_failed"
    assert failure.message == "KeyError: 'k'"
    assert failure.details["error_type"] == "KeyError"
    assert failure.timed is True


def test_execute_passes_the_timeout_on(monkeypatch):
    seen = []
    monkeypatch.setattr(
        "ster.sparql_query.run_query_on_taxonomy",
        lambda _t, _q, timeout: seen.append(timeout) or QueryResult(columns=[], rows=[]),
    )

    mc._execute(Taxonomy(), "ASK {}", 2.5)

    assert seen == [2.5]


# ── _answer_of ────────────────────────────────────────────────────────────────

ROW_COUNT = 4
ROWS = [[str(i)] for i in range(ROW_COUNT)]
ROWS_ASKED_FOR = 2


def test_answer_of_carries_the_result_and_the_trace_reference():
    out = mc._answer_of(QueryResult(columns=["n"], rows=ROWS), {"enabled": False}, None)

    assert out == {
        "columns": ["n"],
        "rows": ROWS,
        "row_count": ROW_COUNT,
        "query_type": "SELECT",
        "trace": {"enabled": False},
    }


def test_answer_of_without_a_limit_keeps_every_row():
    assert mc._answer_of(QueryResult(columns=["n"], rows=ROWS), {}, None)["rows"] == ROWS


def test_answer_of_with_a_limit_keeps_that_many_rows_and_the_full_count():
    out = mc._answer_of(QueryResult(columns=["n"], rows=ROWS), {}, ROWS_ASKED_FOR)

    assert out["rows"] == ROWS[:ROWS_ASKED_FOR]
    assert out["row_count"] == ROW_COUNT
    assert out["truncated"] is True


# ── _timeline_options ─────────────────────────────────────────────────────────


def test_each_timeline_option_goes_to_its_own_field():
    options = {"after": "2020", "before": "2021", "group": "kind", "lane": "year", "fold": "all"}

    assert mc._timeline_options(options) == TimelineOptions("2020", "2021", "kind", "year", "all")


def test_no_timeline_option_asked_for_is_nothing_at_all():
    assert mc._timeline_options({}) == TimelineOptions(None, None, None, None, None)
