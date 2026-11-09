"""A server error of the endpoint's own engine is told to the agent as that, and a second one suggests a new structure.

The note only ever adds words: no query is refused because of it, and a healthy endpoint gets none.
"""

from __future__ import annotations

import pytest

from ster import live_source
from ster import sparql_endpoint as ep
from ster.sparql_endpoint import EndpointServerError, EndpointSource
from tests.support.fake_endpoint import FakeEndpoint, paged_reply
from tests.support.live_waits import short_live_waits
from tests.support.mcp_calls import call_tool

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

QUERY = "SELECT ?s WHERE { ?s ?p ?o } LIMIT 5"
ANSWER = paged_reply(["s"], [["https://example.org/zoo#A"]])
ENGINE_FAILED = "engine failed"
NOT_SYNTAX = "not a mistake in your SPARQL syntax"
STRUCTURE = "one pattern per query"
TYPE_HINT = "a <Type>"
ENGINE_MESSAGE = "NOT YET IMPLEMENTED"
LONG_MESSAGE = "Query evaluation error: java.lang.RuntimeException: NOT YET IMPLEMENTED"
SERVER_CODES = [500, 502, 503, 504]
OTHER_CODES = [400, 401, 403, 404]
MANY = 10
SHORT_WAIT_S = 0.5
SLOW_ANSWER_S = 1.5


def _fails(code: int = 500, text: str = ENGINE_MESSAGE):
    return code, "text/plain", text.encode()


def _ask(server: FakeEndpoint) -> str | None:
    """The message of the error the query ends in; None when it was answered."""
    try:
        live_source.ask(EndpointSource(server.url), QUERY, live_source.LIVE_TIMEOUT_S)
    except ep.EndpointError as exc:
        return str(exc)
    return None


def _is_first_note(message: str) -> bool:
    return ENGINE_FAILED in message and NOT_SYNTAX in message and STRUCTURE not in message


def _is_second_note(message: str) -> bool:
    return ENGINE_FAILED in message and STRUCTURE in message and TYPE_HINT in message


def test_a_healthy_endpoint_gets_no_note(servers):
    server = servers()

    assert [_ask(server) for _ in range(MANY)] == [None] * MANY


def test_the_first_server_error_says_the_engine_failed_not_the_syntax(servers):
    message = _ask(servers(_fails()))

    assert message is not None
    assert _is_first_note(message)


def test_the_endpoints_own_message_is_kept(servers):
    message = _ask(servers(_fails()))

    assert message is not None
    assert ENGINE_MESSAGE in message


def test_the_note_comes_with_the_status_that_was_answered(servers):
    message = _ask(servers(_fails(503)))

    assert message is not None
    assert "503" in message


def test_the_second_in_a_row_suggests_a_new_structure(servers):
    server = servers(_fails())
    _ask(server)

    message = _ask(server)

    assert message is not None
    assert _is_second_note(message)
    assert NOT_SYNTAX in message  # the first note is still there


def test_the_third_keeps_the_stronger_note(servers):
    server = servers(_fails())
    messages = [_ask(server) for _ in range(3)]

    assert messages[2] is not None
    assert _is_second_note(messages[2])


@pytest.mark.parametrize("code", SERVER_CODES)
def test_every_server_status_is_counted(servers, code):
    server = servers(_fails(code))
    _ask(server)

    message = _ask(server)

    assert message is not None
    assert _is_second_note(message)


@pytest.mark.parametrize("code", OTHER_CODES)
def test_client_errors_get_no_note_and_never_build_up(servers, code):
    server = servers(_fails(code, "no"))

    messages = [_ask(server) for _ in range(3)]

    assert all(m is not None and ENGINE_FAILED not in m for m in messages)


def test_an_answer_starts_the_count_again(servers):
    server = servers(_fails())
    _ask(server)
    server.reply = ANSWER
    assert _ask(server) is None
    server.reply = _fails()

    message = _ask(server)

    assert message is not None
    assert _is_first_note(message)


def test_the_same_failure_worded_two_ways_still_counts_twice(servers):
    server = servers(_fails(text=LONG_MESSAGE))
    _ask(server)
    server.reply = _fails(text=ENGINE_MESSAGE)

    message = _ask(server)

    assert message is not None
    assert _is_second_note(message)


def test_a_timeout_neither_counts_nor_clears(servers, monkeypatch):
    import time

    server = servers(_fails())
    _ask(server)
    short_live_waits(monkeypatch, SHORT_WAIT_S)
    server.reply = lambda _q: time.sleep(SLOW_ANSWER_S) or _fails()
    assert "did not answer" in (_ask(server) or "")
    server.reply = _fails()

    message = _ask(server)

    assert message is not None
    assert _is_second_note(message)


def test_a_failure_to_connect_gets_no_note():
    source = EndpointSource("http://127.0.0.1:1/sparql")

    with pytest.raises(ep.EndpointError) as failed:
        live_source.ask(source, QUERY, live_source.LIVE_TIMEOUT_S)

    assert ENGINE_FAILED not in str(failed.value)
    assert not isinstance(failed.value, EndpointServerError)


def test_a_server_error_is_an_endpoint_server_error(servers):
    server = servers(_fails())

    with pytest.raises(EndpointServerError):
        live_source.ask(EndpointSource(server.url), QUERY, live_source.LIVE_TIMEOUT_S)


def test_each_endpoint_counts_on_its_own(servers):
    sick, other = servers(_fails()), servers(_fails())
    _ask(sick)

    message = _ask(other)

    assert message is not None
    assert _is_first_note(message)


def test_no_query_is_refused_because_of_it(servers):
    server = servers(_fails())

    for _ in range(MANY):
        _ask(server)

    assert len(server.requests) == MANY


def test_the_note_reaches_what_run_sparql_hands_the_agent(live_endpoint):
    _server, taxonomy = live_endpoint(_fails())

    answer = call_tool(taxonomy, "run_sparql", query=QUERY)

    assert answer["error"] == "query_error"
    assert ENGINE_FAILED in answer["message"]
    assert ENGINE_MESSAGE in answer["message"]


def test_the_stronger_note_reaches_the_agent_on_the_second_query(live_endpoint):
    _server, taxonomy = live_endpoint(_fails())
    call_tool(taxonomy, "run_sparql", query=QUERY)

    answer = call_tool(taxonomy, "run_sparql", query=QUERY)

    assert STRUCTURE in answer["message"]


def test_the_vocabulary_tool_hands_over_the_note_too(live_endpoint):
    _server, taxonomy = live_endpoint(_fails())

    answer = call_tool(taxonomy, "get_vocabulary")

    assert answer["error"] == "endpoint_error"
    assert ENGINE_FAILED in answer["message"]
