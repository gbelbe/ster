"""The overload breaker: two timeouts in a row make ster stop asking a live endpoint for a cool-down.

A healthy endpoint must never be held back, so most of what is pinned here is when the breaker does *not* act.
"""

from __future__ import annotations

import json
import time

import pytest

from ster import live_breaker, live_source, live_watch
from ster import sparql_endpoint as ep
from ster.live_breaker import EndpointOverloaded, OverloadBreaker
from ster.sparql_endpoint import EndpointSource
from tests.support.fake_endpoint import FakeEndpoint, paged_reply
from tests.support.live_waits import short_live_waits
from tests.support.mcp_calls import call_tool

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

AFTER = 2
WAIT_FOR_S = 5.0
POLL_S = 0.02
COOLDOWN_S = 60.0
SHORT_WAIT_S = 0.5
GENEROUS_WAIT_S = 10.0  # for an answer that must come: load must not turn it into a timeout
SLOW_ANSWER_S = 1.5
REQUESTS_PER_TIMEOUT = (
    2  # the query, then the trivial ASK that tells a slow endpoint from a dead one
)
HEALTHY_RUN = 50
FILE_AFTER = 3
FILE_COOLDOWN_S = 15
ENV_AFTER = 5
ENV_COOLDOWN_S = 7
ERRORS_IN_A_ROW = 5
SWITCHED_OFF_RUN = 4
QUERY = "SELECT ?s WHERE { ?s ?p ?o } LIMIT 5"
ROWS = [["https://example.org/zoo#A"]]
ANSWER = paged_reply(["s"], ROWS)


class Clock:
    """A clock the test moves by hand, so no test waits for a cool-down."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture(autouse=True)
def clock(monkeypatch) -> Clock:
    moving = Clock()
    monkeypatch.setattr(live_breaker, "_now", moving)
    return moving


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """No settings file, no environment override, no breaker left over from another test."""
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")
    for name in ("STER_LIVE_OVERLOAD_AFTER", "STER_LIVE_OVERLOAD_COOLDOWN"):
        monkeypatch.delenv(name, raising=False)
    live_breaker.reset_breakers()
    yield
    live_breaker.reset_breakers()


@pytest.fixture
def short_wait(monkeypatch):
    """A full wait short enough to time out in a test; the others keep the real one, so load cannot trip them."""
    short_live_waits(monkeypatch, SHORT_WAIT_S)


def _silent(_query):
    time.sleep(SLOW_ANSWER_S)
    return 200, "text/plain", b""


def _ask(server: FakeEndpoint) -> object:
    return live_source.ask(EndpointSource(server.url), QUERY, live_source.LIVE_TIMEOUT_S)


def _queries(server: FakeEndpoint) -> list[dict]:
    """What was asked of the endpoint on the caller's behalf, not the test questions ster sends of its own."""
    return [request for request in server.requests if request["query"] == QUERY]


def _wait_for_queries(server: FakeEndpoint, count: int) -> int:
    """How many of the caller's queries reached *server*, once *count* have (or after a few seconds)."""
    deadline = time.monotonic() + WAIT_FOR_S
    while len(_queries(server)) < count and time.monotonic() < deadline:
        time.sleep(POLL_S)
    return len(_queries(server))


def _outcome(server: FakeEndpoint) -> str:
    try:
        _ask(server)
    except EndpointOverloaded:
        return "refused"
    except ep.EndpointTimeout:
        return "timeout"
    except ep.EndpointError:
        return "error"
    return "answered"


# ── the breaker on its own ────────────────────────────────────────────────────


def _breaker(clock: Clock, after: int = AFTER) -> OverloadBreaker:
    return OverloadBreaker(after, COOLDOWN_S, clock)


def test_a_breaker_that_has_seen_nothing_admits(clock):
    _breaker(clock).admit()


def test_one_timeout_does_not_open_it(clock):
    breaker = _breaker(clock)
    breaker.timed_out()

    breaker.admit()


def test_an_answer_between_two_timeouts_starts_the_count_again(clock):
    breaker = _breaker(clock)
    breaker.timed_out()
    breaker.answered()
    breaker.timed_out()

    breaker.admit()


def test_two_timeouts_in_a_row_open_it(clock):
    breaker = _breaker(clock)
    breaker.timed_out()
    breaker.timed_out()

    with pytest.raises(EndpointOverloaded):
        breaker.admit()


def test_the_refusal_tells_the_agent_not_to_retry_and_for_how_long(clock):
    breaker = _breaker(clock)
    breaker.timed_out()
    breaker.timed_out()
    clock.advance(15)

    with pytest.raises(EndpointOverloaded) as refused:
        breaker.admit()

    message = str(refused.value)
    assert "do not retry" in message.lower()
    assert "45" in message  # what is left of the cool-down
    assert "ask the user" in message.lower()


def test_it_is_still_open_just_before_the_cooldown_ends(clock):
    breaker = _breaker(clock)
    breaker.timed_out()
    breaker.timed_out()
    clock.advance(COOLDOWN_S - 0.1)

    with pytest.raises(EndpointOverloaded):
        breaker.admit()


def test_at_the_end_of_the_cooldown_one_probe_is_admitted_and_only_one(clock):
    breaker = _breaker(clock)
    breaker.timed_out()
    breaker.timed_out()
    clock.advance(COOLDOWN_S)

    breaker.admit()  # the probe
    with pytest.raises(EndpointOverloaded):
        breaker.admit()  # nothing else while it is out


def test_a_probe_that_is_answered_closes_it(clock):
    breaker = _breaker(clock)
    breaker.timed_out()
    breaker.timed_out()
    clock.advance(COOLDOWN_S)
    assert breaker.admit() is True  # the first one after the cool-down tests the endpoint
    breaker.recovered()
    breaker.release()

    assert breaker.admit() is False
    breaker.release()
    assert breaker.admit() is False


def test_a_probe_that_times_out_opens_it_for_a_whole_new_cooldown(clock):
    breaker = _breaker(clock)
    breaker.timed_out()
    breaker.timed_out()
    clock.advance(COOLDOWN_S)
    breaker.admit()
    breaker.timed_out()
    clock.advance(COOLDOWN_S - 1)

    with pytest.raises(EndpointOverloaded):
        breaker.admit()
    clock.advance(1)
    breaker.admit()


def test_after_zero_switches_it_off(clock):
    breaker = _breaker(clock, after=0)
    for _ in range(10):
        breaker.timed_out()

    breaker.admit()


# ── asking an endpoint through it ─────────────────────────────────────────────


def test_a_healthy_endpoint_is_never_refused_regression(servers):
    # Root of the risk this guards: a breaker that misfires turns a working endpoint into a broken one.
    server = servers()

    outcomes = [_outcome(server) for _ in range(HEALTHY_RUN)]

    assert outcomes == ["answered"] * HEALTHY_RUN
    assert len(server.requests) == HEALTHY_RUN


def test_a_slow_answer_that_still_arrives_in_time_is_not_a_timeout(servers, monkeypatch):
    monkeypatch.setattr(live_source, "LIVE_TIMEOUT_S", SLOW_ANSWER_S * 4)
    server = servers(lambda q: time.sleep(SLOW_ANSWER_S / 2) or ANSWER(q))

    outcomes = [_outcome(server) for _ in range(SWITCHED_OFF_RUN)]

    assert outcomes == ["answered"] * 4


@pytest.mark.usefixtures("short_wait")
def test_two_timeouts_then_the_third_query_is_not_sent(servers):
    server = servers(_silent)

    outcomes = [_outcome(server) for _ in range(3)]

    assert outcomes == ["timeout", "timeout", "refused"]
    assert _wait_for_queries(server, AFTER) == AFTER  # the refused one was never sent


@pytest.mark.usefixtures("short_wait")
def test_after_the_cooldown_an_answering_endpoint_is_used_again(servers, clock, monkeypatch):
    server = servers(_silent)
    for _ in range(2):
        _outcome(server)
    server.reply = ANSWER
    clock.advance(COOLDOWN_S)
    monkeypatch.setattr(live_source, "LIVE_TIMEOUT_S", GENEROUS_WAIT_S)
    monkeypatch.setattr(
        live_watch, "CANARY_WAIT_S", GENEROUS_WAIT_S
    )  # the test question must not look silent under load

    assert [_outcome(server) for _ in range(3)] == ["answered"] * 3


def test_http_errors_do_not_count_as_timeouts(servers):
    server = servers((401, "text/plain", b"no"))

    outcomes = [_outcome(server) for _ in range(ERRORS_IN_A_ROW)]

    assert outcomes == ["error"] * ERRORS_IN_A_ROW
    assert len(server.requests) == ERRORS_IN_A_ROW


def test_an_endpoint_nobody_listens_on_does_not_count_either():
    source = EndpointSource("http://127.0.0.1:1/sparql")

    for _ in range(4):
        with pytest.raises(ep.EndpointError) as failed:
            live_source.ask(source, QUERY, live_source.LIVE_TIMEOUT_S)
        assert not isinstance(failed.value, EndpointOverloaded)


@pytest.mark.usefixtures("short_wait")
def test_a_timeout_on_a_short_wait_is_not_counted_but_is_refused_while_open(servers):
    server = servers(_silent)
    source = EndpointSource(server.url)
    for _ in range(3):
        with pytest.raises(ep.EndpointTimeout):
            live_source.ask(source, QUERY, SHORT_WAIT_S / 4)  # a discovery tool's own, shorter wait
    assert _outcome(server) == "timeout"  # still not open: those never counted
    assert _outcome(server) == "timeout"  # the second full-wait one opens it

    with pytest.raises(EndpointOverloaded):
        live_source.ask(source, QUERY, SHORT_WAIT_S / 4)


@pytest.mark.usefixtures("short_wait")
def test_each_endpoint_has_its_own_breaker(servers):
    sick, well = servers(_silent), servers()
    for _ in range(2):
        _outcome(sick)

    assert _outcome(sick) == "refused"
    assert _outcome(well) == "answered"


# ── the settings ──────────────────────────────────────────────────────────────


def test_the_defaults_are_two_timeouts_and_a_minute():
    assert live_breaker.overload_after() == AFTER
    assert live_breaker.overload_cooldown_s() == COOLDOWN_S


def test_the_settings_file_changes_them(tmp_path):
    ep._CONFIG_FILE.write_text(
        json.dumps({"overload_after": FILE_AFTER, "overload_cooldown_s": FILE_COOLDOWN_S})
    )

    assert live_breaker.overload_after() == FILE_AFTER
    assert live_breaker.overload_cooldown_s() == float(FILE_COOLDOWN_S)


@pytest.mark.parametrize("bad", [-1, "two", 1.5, None, True, [2]])
def test_an_unusable_after_falls_back_to_the_default(bad):
    ep._CONFIG_FILE.write_text(json.dumps({"overload_after": bad}))

    assert live_breaker.overload_after() == AFTER


@pytest.mark.parametrize("bad", [0, -5, "soon", None, False, [60]])
def test_an_unusable_cooldown_falls_back_to_the_default(bad):
    ep._CONFIG_FILE.write_text(json.dumps({"overload_cooldown_s": bad}))

    assert live_breaker.overload_cooldown_s() == COOLDOWN_S


def test_zero_is_a_usable_after_because_it_switches_the_breaker_off():
    ep._CONFIG_FILE.write_text(json.dumps({"overload_after": 0}))

    assert live_breaker.overload_after() == 0


def test_an_unreadable_settings_file_changes_nothing():
    ep._CONFIG_FILE.write_text("{ not json")

    assert live_breaker.overload_after() == AFTER


def test_the_environment_beats_the_file(monkeypatch):
    ep._CONFIG_FILE.write_text(
        json.dumps({"overload_after": FILE_AFTER, "overload_cooldown_s": FILE_COOLDOWN_S})
    )
    monkeypatch.setenv("STER_LIVE_OVERLOAD_AFTER", str(ENV_AFTER))
    monkeypatch.setenv("STER_LIVE_OVERLOAD_COOLDOWN", str(ENV_COOLDOWN_S))

    assert live_breaker.overload_after() == ENV_AFTER
    assert live_breaker.overload_cooldown_s() == float(ENV_COOLDOWN_S)


def test_an_unusable_environment_value_is_ignored(monkeypatch):
    ep._CONFIG_FILE.write_text(json.dumps({"overload_after": FILE_AFTER}))
    monkeypatch.setenv("STER_LIVE_OVERLOAD_AFTER", "many")

    assert live_breaker.overload_after() == FILE_AFTER


@pytest.mark.usefixtures("short_wait")
def test_a_breaker_switched_off_in_the_settings_never_refuses(servers):
    ep._CONFIG_FILE.write_text(json.dumps({"overload_after": 0}))
    server = servers(_silent)

    assert [_outcome(server) for _ in range(SWITCHED_OFF_RUN)] == ["timeout"] * SWITCHED_OFF_RUN
    assert len(_queries(server)) == SWITCHED_OFF_RUN


# ── what the agent is handed ──────────────────────────────────────────────────


@pytest.fixture
def sick_session(live_endpoint, short_wait):
    del short_wait  # only here to shorten the wait
    server, taxonomy = live_endpoint(_silent)
    for _ in range(AFTER):
        call_tool(taxonomy, "run_sparql", query=QUERY)
    # The server logs a request on its own thread, behind a client that gave up: a count taken now can miss
    # the last one and then grow while the test checks that nothing more is sent.
    server.wait_for_requests(AFTER * REQUESTS_PER_TIMEOUT)
    return server, taxonomy


def test_run_sparql_answers_with_an_overloaded_error_once_it_is_open(sick_session):
    server, taxonomy = sick_session
    sent = len(server.requests)

    answer = call_tool(taxonomy, "run_sparql", query=QUERY)

    assert answer["error"] == "endpoint_overloaded"
    assert "do not retry" in answer["message"].lower()
    assert len(server.requests) == sent


@pytest.mark.usefixtures("short_wait")
def test_the_two_timeouts_themselves_are_still_reported_as_timeouts(live_endpoint):
    _server, taxonomy = live_endpoint(_silent)

    first = call_tool(taxonomy, "run_sparql", query=QUERY)

    assert first["error"] == "timeout"


def test_the_vocabulary_tool_is_refused_too_while_it_is_open(sick_session):
    server, taxonomy = sick_session
    sent = len(server.requests)

    answer = call_tool(taxonomy, "get_vocabulary")

    assert answer.get("error") == "endpoint_overloaded"
    assert len(server.requests) == sent


def test_a_refused_query_comes_back_at_once_with_its_own_code(sick_session):
    _server, taxonomy = sick_session
    started = time.monotonic()

    answer = call_tool(taxonomy, "run_sparql", query=QUERY)

    assert time.monotonic() - started < SHORT_WAIT_S
    assert answer["error"] == "endpoint_overloaded"
    assert "duration_ms" not in str(
        answer["trace"]
    )  # it never started executing, so nothing was timed
