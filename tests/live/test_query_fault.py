"""One place decides why a query gave no rows, and how that is told: shared by local and live, with a live-only part.

``query_fault`` is common to both (the codes, a result turned into a failure, a failure turned into the agent's
answer); ``live_guard`` is the endpoint's own part (the breaker and the engine note around any call, and an
endpoint error turned into a failure). Every kind of query uses these, so none carries a copy.
"""

from __future__ import annotations

import pytest

from ster import live_breaker, live_guard, query_fault
from ster import sparql_endpoint as ep
from ster.live_breaker import EndpointOverloaded
from ster.live_vocabulary import StillReading, failure
from ster.query_fault import (
    ENDPOINT_OVERLOADED,
    QUERY_ERROR,
    TIMEOUT,
    code_of,
    fault_of_result,
    payload_of,
)
from ster.sparql_endpoint import EndpointSource
from ster.sparql_query import QueryResult
from ster.sparql_run import Failure

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

WAIT_S = 60.0
MESSAGE = "the reason"
URL = "http://127.0.0.1:1/sparql"
SHORT_WAITS = 3
SERVER_ERROR = 500
TOOL_CODE = "endpoint_error"


# ── common to local and live ──────────────────────────────────────────────────


def _result(**kwargs) -> QueryResult:
    return QueryResult([], [], error=kwargs.pop("error", MESSAGE), **kwargs)


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({}, QUERY_ERROR),
        ({"timed_out": True}, TIMEOUT),
        ({"code": ENDPOINT_OVERLOADED}, ENDPOINT_OVERLOADED),
        (
            {"code": ENDPOINT_OVERLOADED, "timed_out": True},
            ENDPOINT_OVERLOADED,
        ),  # a stated code wins
    ],
)
def test_a_result_is_told_by_its_code_else_by_its_deadline(kwargs, code):
    assert code_of(_result(**kwargs)) == code


def test_a_result_without_an_error_is_no_fault():
    assert fault_of_result(QueryResult(["a"], [["1"]])) is None


def test_a_result_with_an_error_is_a_fault_that_started_running():
    fault = fault_of_result(_result())

    assert fault == Failure(QUERY_ERROR, MESSAGE, {}, timed=True)


def test_a_refused_query_is_a_fault_that_never_ran():
    fault = fault_of_result(_result(code=ENDPOINT_OVERLOADED))

    assert fault is not None
    assert fault.timed is False


def test_the_agents_answer_is_the_code_the_message_and_the_details():
    fault = Failure(TIMEOUT, MESSAGE, {"hint": "smaller"})

    assert payload_of(fault) == {"error": TIMEOUT, "message": MESSAGE, "hint": "smaller"}


def test_local_and_live_timeouts_are_told_alike():
    local = payload_of(fault_of_result(_result(timed_out=True)))  # type: ignore[arg-type]
    live = payload_of(live_guard.fault_of(ep.EndpointTimeout(MESSAGE)))

    assert local == live == {"error": TIMEOUT, "message": MESSAGE}


# ── the endpoint's own part ───────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("error", "generic", "code", "timed"),
    [
        (ep.EndpointTimeout(MESSAGE), QUERY_ERROR, TIMEOUT, True),
        (EndpointOverloaded(MESSAGE), QUERY_ERROR, ENDPOINT_OVERLOADED, False),
        (StillReading(MESSAGE), TOOL_CODE, "loading", True),
        (ep.EndpointServerError(MESSAGE, 500), QUERY_ERROR, QUERY_ERROR, True),
        (ep.EndpointServerError(MESSAGE, 500), TOOL_CODE, TOOL_CODE, True),
        (ep.EndpointAuthError(MESSAGE), QUERY_ERROR, QUERY_ERROR, True),
        (ep.NotRdfError(MESSAGE), TOOL_CODE, TOOL_CODE, True),
        (ep.EndpointError(MESSAGE), QUERY_ERROR, QUERY_ERROR, True),
    ],
)
def test_an_endpoint_error_becomes_a_fault_with_its_own_code_else_the_askers(
    error, generic, code, timed
):
    fault = live_guard.fault_of(error, generic=generic)

    assert fault == Failure(code, MESSAGE, {}, timed=timed)


@pytest.mark.parametrize(
    "error",
    [
        ep.EndpointTimeout(MESSAGE),
        EndpointOverloaded(MESSAGE),
        StillReading(MESSAGE),
        ep.EndpointServerError(MESSAGE, 502),
        ep.EndpointError(MESSAGE),
    ],
)
def test_the_tools_answer_is_the_same_fault_as_the_queries_with_their_own_generic_code(error):
    assert failure(error) == payload_of(live_guard.fault_of(error, generic=TOOL_CODE))


# ── the guard around any endpoint call ────────────────────────────────────────


def _source() -> EndpointSource:
    return EndpointSource(URL)


def _timing_out(_=None):
    raise ep.EndpointTimeout(MESSAGE)


def test_the_answer_of_the_call_is_returned_and_clears_the_counts():
    source = _source()
    live_breaker.breaker_for(source).timed_out()

    assert live_guard.guarded(source, True, lambda _wait: "answer", WAIT_S) == "answer"

    live_breaker.breaker_for(source).timed_out()
    live_breaker.breaker_for(
        source
    ).admit()  # one timeout again, not two: the answer cleared the first


def test_two_full_wait_timeouts_refuse_the_third_call_without_making_it():
    source = _source()
    for _ in range(2):
        with pytest.raises(ep.EndpointTimeout):
            live_guard.guarded(source, True, _timing_out, WAIT_S)
    made: list[int] = []

    with pytest.raises(EndpointOverloaded):
        live_guard.guarded(source, True, lambda _wait: made.append(1), WAIT_S)

    assert made == []


def test_a_timeout_on_a_short_wait_is_not_counted():
    source = _source()
    for _ in range(SHORT_WAITS):
        with pytest.raises(ep.EndpointTimeout):
            live_guard.guarded(source, False, _timing_out, WAIT_S)

    assert live_guard.guarded(source, True, lambda _wait: "answer", WAIT_S) == "answer"


def test_a_server_error_comes_back_with_the_engine_note():
    def fails(_wait):
        raise ep.EndpointServerError("HTTP 500", SERVER_ERROR)

    with pytest.raises(ep.EndpointServerError) as failed:
        live_guard.guarded(_source(), True, fails, WAIT_S)

    assert "engine failed" in str(failed.value)
    assert failed.value.status == SERVER_ERROR


def test_any_other_endpoint_error_goes_through_as_it_is():
    error = ep.EndpointAuthError(MESSAGE)

    def refuses(_wait):
        raise error

    with pytest.raises(ep.EndpointAuthError) as failed:
        live_guard.guarded(_source(), True, refuses, WAIT_S)

    assert failed.value is error


def test_the_codes_are_the_ones_an_agent_already_knows():
    assert (QUERY_ERROR, TIMEOUT, ENDPOINT_OVERLOADED) == (
        "query_error",
        "timeout",
        "endpoint_overloaded",
    )
    assert query_fault.READ_ONLY == "read_only"
