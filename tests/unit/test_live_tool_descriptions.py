"""The tools list says what the session is: a file or an endpoint, and the wait and the care that follow.

A description that talks of an open file and ten seconds misleads an agent working on an endpoint, where a query
may wait a minute and a join may fail where each part answers.
"""

from __future__ import annotations

import pytest

from ster import mcp_server as ms
from ster.live_source import LIVE_TIMEOUT_S, attach_live_endpoint
from ster.mcp_tools import for_endpoint
from ster.model import Taxonomy
from ster.sparql_endpoint import EndpointSource

TOOLS_BY_NAME = {tool["name"]: tool for tool in ms.TOOLS}

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it


def _tools(taxonomy: Taxonomy) -> dict[str, dict]:
    reply = ms.handle_message({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, taxonomy)
    return {tool["name"]: tool for tool in reply["result"]["tools"]}


@pytest.fixture
def live() -> Taxonomy:
    taxonomy = Taxonomy()
    attach_live_endpoint(taxonomy, EndpointSource("https://endpoint.example/sparql"))
    return taxonomy


def test_a_file_session_is_given_the_tools_as_they_are():
    shown = _tools(Taxonomy())

    assert shown["run_sparql"]["description"] == TOOLS_BY_NAME["run_sparql"]["description"]
    assert "open file" in shown["run_sparql"]["description"]


def test_an_endpoint_session_is_told_of_an_endpoint_not_of_a_file(live):
    description = _tools(live)["run_sparql"]["description"]

    assert "open file" not in description
    assert "endpoint" in description


def test_an_endpoint_session_is_told_the_wait_it_really_has(live):
    description = _tools(live)["run_sparql"]["description"]

    assert f"{LIVE_TIMEOUT_S:g} seconds" in description
    assert "10 seconds" not in description


def test_an_endpoint_session_is_told_to_ask_one_thing_at_a_time(live):
    description = _tools(live)["run_sparql"]["description"]

    assert "one thing at a time" in description
    assert "join" in description
    assert "LIMIT" in description


def test_an_endpoint_session_is_told_how_the_vocabulary_is_read(live):
    description = _tools(live)["get_vocabulary"]["description"]

    assert "this file" not in description
    assert "not_read" in description


def test_the_other_tools_are_not_touched(live):
    shown = _tools(live)

    for name in ("get_overview", "get_query_trace", "open_view"):
        assert shown[name]["description"] == TOOLS_BY_NAME[name]["description"]


def test_the_schema_of_the_arguments_is_not_touched(live):
    shown = _tools(live)

    assert shown["run_sparql"]["inputSchema"] == TOOLS_BY_NAME["run_sparql"]["inputSchema"]


def test_the_vocabulary_tool_of_a_live_session_says_it_can_be_asked_about_one_type():
    live = {tool["name"]: tool for tool in for_endpoint(ms.TOOLS)}

    assert "'of'" in live["get_vocabulary"]["description"]
    assert "of" in live["get_vocabulary"]["inputSchema"]["properties"]
