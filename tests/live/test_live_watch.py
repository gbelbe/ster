"""A long query is given time while the endpoint answers a trivial question, and is given up on when it does not."""

from __future__ import annotations

import json
import threading
import time

import pytest

from ster import live_watch
from ster import sparql_endpoint as ep
from ster.sparql_endpoint import EndpointSource

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

SOURCE = EndpointSource("https://e.example/sparql")
TEST_QUESTION = "ASK {}"  # reads no data: cheap on a store, a federation or a virtual graph
QUICK = "quick"  # the fixture that shortens the waits
QUERY_FUNCTION = "query"
TICK_S = 0.05
CEILING_TICKS = 6


@pytest.fixture  # noqa: V103  # used by name, through usefixtures
def quick(monkeypatch):
    """Canaries every tick and a ceiling of a few ticks, so a test that waits does not wait long."""
    monkeypatch.setattr(live_watch, "CANARY_EVERY_S", TICK_S)
    monkeypatch.setattr(live_watch, "CEILING_S", TICK_S * CEILING_TICKS)


def _canary_answers(monkeypatch, healthy: bool) -> list[int]:
    asked: list[int] = []
    monkeypatch.setattr(live_watch, "responsive", lambda _source: asked.append(1) or healthy)
    return asked


def test_the_canary_is_a_question_that_reads_no_data(monkeypatch, tmp_path):
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")
    seen: list[tuple[str, float]] = []
    monkeypatch.setattr(
        ep,
        QUERY_FUNCTION,
        lambda _s, text, wait: seen.append((text, wait)) or ep.RemoteAnswer([], []),
    )

    assert live_watch.responsive(SOURCE) is True

    assert seen == [(TEST_QUESTION, live_watch.CANARY_WAIT_S)]


def test_a_canary_may_be_given_its_own_wait(monkeypatch):
    seen: list[float] = []
    monkeypatch.setattr(
        ep, QUERY_FUNCTION, lambda _s, _t, wait: seen.append(wait) or ep.RemoteAnswer([], [])
    )

    live_watch.responsive(SOURCE, 1.5)

    assert seen == [1.5]


@pytest.mark.parametrize("silence", [ep.EndpointTimeout("late"), ep.EndpointUnreachable("gone")])
def test_a_canary_that_gets_no_answer_says_the_endpoint_does_not_cope(monkeypatch, silence):
    def silent(*_args):
        raise silence

    monkeypatch.setattr(ep, QUERY_FUNCTION, silent)

    assert live_watch.responsive(SOURCE) is False


@pytest.mark.parametrize(
    "answer", [ep.EndpointAuthError("no"), ep.EndpointServerError("boom", 500)]
)
def test_an_endpoint_that_refuses_or_errs_still_answers(monkeypatch, answer):
    def refuses(*_args):
        raise answer

    monkeypatch.setattr(ep, QUERY_FUNCTION, refuses)

    assert live_watch.responsive(SOURCE) is True


def test_a_patient_call_is_given_a_little_more_than_the_ceiling():
    assert live_watch.call_wait_s() == live_watch.CEILING_S + live_watch.CANARY_WAIT_S


def test_a_quick_call_is_never_checked_on(monkeypatch):
    asked = _canary_answers(monkeypatch, healthy=False)
    waits: list[float] = []

    result = live_watch.run(SOURCE, lambda wait: waits.append(wait) or "rows")

    assert result == "rows"
    assert waits == [live_watch.call_wait_s()]
    assert asked == []


def test_what_the_call_raises_is_raised_as_it_is(monkeypatch):
    _canary_answers(monkeypatch, healthy=True)
    error = ep.EndpointAuthError("refused")

    def refuses(_wait):
        raise error

    with pytest.raises(ep.EndpointAuthError) as raised:
        live_watch.run(SOURCE, refuses)

    assert raised.value is error


@pytest.mark.usefixtures(QUICK)
def test_a_heavy_query_on_an_endpoint_that_keeps_answering_is_given_time(monkeypatch):
    asked = _canary_answers(monkeypatch, healthy=True)
    # The call ends after three ticks; the ceiling is far past that so a loaded machine, which can hold a
    # thread back for a few ticks, does not reach it first (this test is about a call that ends in time).
    monkeypatch.setattr(live_watch, "CEILING_S", 5.0)

    result = live_watch.run(SOURCE, lambda _wait: time.sleep(TICK_S * 3) or "late rows")

    assert result == "late rows"
    assert asked  # it was checked on while it ran


@pytest.mark.usefixtures(QUICK)
def test_a_query_is_given_up_on_when_the_endpoint_cannot_answer_a_trivial_one(monkeypatch):
    asked = _canary_answers(monkeypatch, healthy=False)
    release = threading.Event()

    with pytest.raises(live_watch.EndpointBusy) as raised:
        live_watch.run(SOURCE, lambda _wait: release.wait() or "never used")
    release.set()

    assert asked == [1]  # the first canary was enough
    text = str(raised.value)
    assert "https://e.example/sparql is saturated" in text
    assert f"within {live_watch.CANARY_WAIT_S:g} s" in text
    assert "Do not retry now" in text
    assert "query-timeout" in text
    assert isinstance(raised.value, ep.EndpointTimeout)  # an agent still sees a timeout


@pytest.mark.usefixtures(QUICK)
def test_a_query_that_outlasts_the_ceiling_on_a_healthy_endpoint_is_called_too_heavy(monkeypatch):
    _canary_answers(monkeypatch, healthy=True)
    release = threading.Event()

    with pytest.raises(live_watch.QueryTooHeavy) as raised:
        live_watch.run(SOURCE, lambda _wait: release.wait() or "never used")
    release.set()

    text = str(raised.value)
    assert f"after {live_watch.CEILING_S:g} s" in text
    assert "too heavy for this graph" in text
    assert "Narrow it" in text
    assert isinstance(raised.value, ep.EndpointTimeout)
    assert not isinstance(raised.value, live_watch.EndpointBusy)


def _settings(monkeypatch, tmp_path, **values):
    path = tmp_path / "endpoint.json"
    path.write_text(json.dumps(values))
    monkeypatch.setattr(ep, "_CONFIG_FILE", path)


def test_the_canary_can_be_a_question_that_reaches_the_sources(monkeypatch, tmp_path):
    named = "ASK { <https://e.example/known> ?p ?o }"
    _settings(monkeypatch, tmp_path, canary_query=f"  {named}  ")
    seen: list[str] = []
    monkeypatch.setattr(
        ep, QUERY_FUNCTION, lambda _s, text, _w: seen.append(text) or ep.RemoteAnswer([], [])
    )

    live_watch.responsive(SOURCE)

    assert seen == [named]


@pytest.mark.parametrize("named", ["", "   ", 5, None, ["ASK {}"]])
def test_a_canary_that_is_not_a_question_is_ignored(monkeypatch, tmp_path, named):
    _settings(monkeypatch, tmp_path, canary_query=named)

    assert live_watch.canary_query() == TEST_QUESTION


def test_an_unexpected_error_of_the_call_reaches_the_caller_too(monkeypatch):
    _canary_answers(monkeypatch, healthy=True)

    def breaks(_wait):
        raise ValueError("not an endpoint error")

    with pytest.raises(ValueError, match="not an endpoint error"):
        live_watch.run(SOURCE, breaks)
