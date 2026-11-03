"""What a client is told when a tool call cannot be answered: the exact shape of each refusal.

A model branches on these keys, so they are pinned whole, not by one field.
"""

from __future__ import annotations

import json

import pytest

from ster import mcp_server as ms
from ster import warmup
from ster.model import Taxonomy

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

WARMING_SECONDS = 3


def _reply(params: dict) -> dict:
    taxonomy = Taxonomy()
    return ms.handle_message(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}, taxonomy
    )["result"]


def _body(reply: dict) -> dict:
    return json.loads(reply["content"][0]["text"])


def test_an_unknown_tool_is_refused_and_named():
    reply = _reply({"name": "no_such_tool"})

    assert _body(reply) == {"error": "unknown_tool", "tool": "no_such_tool"}
    assert reply["isError"] is True


def test_a_call_with_no_tool_name_is_refused_with_an_empty_name():
    reply = _reply({})

    assert _body(reply) == {"error": "unknown_tool", "tool": ""}
    assert reply["isError"] is True


def test_a_missing_required_argument_is_named():
    reply = _reply({"name": "get_entity", "arguments": {}})

    assert _body(reply) == {"error": "missing_argument", "argument": "uri"}
    assert reply["isError"] is True


def test_an_empty_required_argument_counts_as_missing():
    reply = _reply({"name": "get_entity", "arguments": {"uri": ""}})

    assert _body(reply)["error"] == "missing_argument"


@pytest.fixture  # noqa: V103  # used through usefixtures
def warming(monkeypatch):
    monkeypatch.setattr(warmup, "loading_seconds", lambda _taxonomy: WARMING_SECONDS)


@pytest.mark.usefixtures("warming")
@pytest.mark.parametrize("tool", ["run_sparql", "get_vocabulary", "get_overview"])
def test_a_tool_that_needs_the_graph_says_it_is_still_loading(tool):
    reply = _reply({"name": tool, "arguments": {"query": "ASK {}"}})

    assert _body(reply) == {
        "error": warmup.LOADING,
        "message": warmup.loading_message(WARMING_SECONDS),
        "seconds": WARMING_SECONDS,
    }
    assert reply["isError"] is True


@pytest.mark.usefixtures("warming")
def test_a_tool_that_does_not_need_the_graph_is_not_held_back_by_loading():
    reply = _reply({"name": "get_query_trace", "arguments": {"run_id": "nope"}})

    assert _body(reply).get("error") != warmup.LOADING
