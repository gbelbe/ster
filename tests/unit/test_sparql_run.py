"""The steps ``sparql_payload`` is made of: the run's trace, the execution, and the shaping of the answer."""

from __future__ import annotations

import pytest

from ster import mcp_context as mc
from ster import sparql_run
from ster.graph_source import Answer
from ster.query_shaping import Window, slice_page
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

WINDOW = Window(limit=2, offset=0)


class FakeSource:
    """A source that answers with what it is told to, or raises."""

    def __init__(self, answer: Answer | None = None, boom: Exception | None = None) -> None:
        self.answer, self.boom = answer, boom
        self.seen: list[tuple] = []

    def run(self, query: str, window: Window | None, timeout: float | None) -> Answer:
        self.seen.append((query, window, timeout))
        if self.boom:
            raise self.boom
        assert self.answer is not None
        return self.answer


def _answer(rows: list[list[str]], error: str = "", timed_out: bool = False) -> Answer:
    result = QueryResult(columns=["n"], rows=rows, error=error, timed_out=timed_out)
    return Answer(result, slice_page(rows, WINDOW))


def test_execute_returns_the_sources_answer_when_the_query_answered():
    answer = _answer([["x"]])

    assert mc._execute(FakeSource(answer), "SELECT ?s WHERE {}", WINDOW, None) is answer


@pytest.mark.parametrize(
    ("error", "timed_out", "code"), [("bad", False, "query_error"), ("slow", True, "timeout")]
)
def test_execute_turns_an_engine_error_into_a_timed_failure(error, timed_out, code):
    source = FakeSource(_answer([], error=error, timed_out=timed_out))

    failure = mc._execute(source, "SELECT ?s WHERE {}", WINDOW, None)

    assert failure == Failure(code, error, timed=True)


def test_execute_turns_an_exception_into_a_failure_that_names_it():
    failure = mc._execute(FakeSource(boom=KeyError("k")), "SELECT ?s WHERE {}", WINDOW, None)

    assert isinstance(failure, Failure)
    assert failure.code == "query_failed"
    assert failure.message == "KeyError: 'k'"
    assert failure.details["error_type"] == "KeyError"
    assert failure.timed is True


def test_execute_passes_the_query_window_and_timeout_on():
    source = FakeSource(_answer([]))

    mc._execute(source, "ASK {}", WINDOW, 2.5)

    assert source.seen == [("ASK {}", WINDOW, 2.5)]


# ── _window_of ────────────────────────────────────────────────────────────────


def test_no_limit_and_no_offset_means_every_row():
    assert mc._window_of({}) is None


def test_a_limit_alone_is_a_window_from_the_start():
    assert mc._window_of({"limit": 7}) == Window(7, 0)


def test_an_offset_alone_uses_the_default_limit():
    assert mc._window_of({"offset": 5}) == Window(mc.SPARQL_ROW_LIMIT, 5)


def test_the_limit_is_held_between_one_and_the_maximum():
    assert mc._window_of({"limit": 0}).limit == 1
    assert mc._window_of({"limit": mc.SPARQL_ROW_LIMIT_MAX + 1}).limit == mc.SPARQL_ROW_LIMIT_MAX


def test_an_offset_of_none_or_zero_with_no_limit_is_still_every_row():
    assert mc._window_of({"offset": None}) is None
    assert mc._window_of({"offset": 0}) is None


# ── _answer_of ────────────────────────────────────────────────────────────────

ROW_COUNT = 4
ROWS = [[str(i)] for i in range(ROW_COUNT)]


def _result() -> QueryResult:
    return QueryResult(columns=["n"], rows=ROWS)


def test_answer_of_carries_the_columns_the_page_and_the_trace_reference():
    answer = Answer(_result(), slice_page(ROWS, Window(ROW_COUNT, 0)))

    out = mc._answer_of(answer, {"enabled": False})

    assert out == {
        "columns": ["n"],
        "rows": ROWS,
        "row_count": ROW_COUNT,
        "query_type": "SELECT",
        "trace": {"enabled": False},
    }


def test_answer_of_a_cut_page_says_so_and_keeps_the_full_count():
    answer = Answer(_result(), slice_page(ROWS, WINDOW))

    out = mc._answer_of(answer, {})

    assert out["rows"] == ROWS[: WINDOW.limit]
    assert out["row_count"] == ROW_COUNT
    assert out["truncated"] is True
    assert out["next_offset"] == WINDOW.limit


# ── _timeline_options ─────────────────────────────────────────────────────────


def test_each_timeline_option_goes_to_its_own_field():
    options = {"after": "2020", "before": "2021", "group": "kind", "lane": "year", "fold": "all"}

    assert mc._timeline_options(options) == TimelineOptions("2020", "2021", "kind", "year", "all")


def test_no_timeline_option_asked_for_is_nothing_at_all():
    assert mc._timeline_options({}) == TimelineOptions(None, None, None, None, None)


# ── what a trace keeps of an exception, and how long a run lasted ─────────────

DEPTH = sparql_run._TRACEBACK_FRAMES * 3
STARTED = 10.0
FINISHED = 10.1234567
SPAN_MS = 123.457  # (FINISHED - STARTED) in milliseconds, to three decimals


def _bottom() -> None:
    raise ValueError("bottom")


def _ping(depth: int) -> None:
    if depth:
        _pong(depth - 1)
    _bottom()


def _pong(depth: int) -> None:
    _ping(depth)


def _deep_exception() -> BaseException:
    try:
        _ping(DEPTH)
    except ValueError as exc:
        return exc
    raise AssertionError("unreachable")


def test_the_traceback_a_trace_keeps_is_the_last_frames_and_nothing_added():
    tail = sparql_run._traceback_tail(_deep_exception())

    assert tail.count("  File ") == sparql_run._TRACEBACK_FRAMES
    assert "_bottom" in tail  # the frame where it broke is the one kept
    assert "ValueError: bottom" in tail
    assert "XXXX" not in tail


def test_how_long_a_run_lasted_is_measured_in_milliseconds_to_three_decimals(spy, monkeypatch):
    clock = iter([STARTED, FINISHED])
    monkeypatch.setattr(sparql_run.time, "perf_counter", lambda: next(clock))

    SparqlRun.begin("ASK {}", {}).fail(Failure("timeout", "slow", timed=True))

    assert spy.events[-1].payload["duration_ms"] == SPAN_MS


def test_a_result_exactly_at_the_trace_limit_is_not_called_truncated(spy):
    rows = [[str(i)] for i in range(sparql_run.TRACE_RESULT_LIMIT)]

    SparqlRun.begin("ASK {}", {}).completed(QueryResult(columns=["n"], rows=rows), [], None)

    assert spy.events[-1].payload["result_truncated"] is False
    assert len(spy.events[-1].payload["result_rows"]) == sparql_run.TRACE_RESULT_LIMIT
