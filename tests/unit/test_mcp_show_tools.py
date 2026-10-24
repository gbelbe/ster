"""The show_<view> tools and the links of an answer, seen from the MCP server and the query payload."""

from __future__ import annotations

import json

import pytest

from ster import mcp_context as mc
from ster import mcp_server as ms
from ster.model import Concept, Label, LabelType, Taxonomy
from ster.viz_registry import VizRegistry
from tests.support.fake_viz import FakeTool

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

BASE = "https://ster.test"
ROWS = "SELECT ?s WHERE { ?s ?p ?o } LIMIT 2"
NO_ROWS = "SELECT ?s WHERE { ?s <urn:never> ?o }"
TIMEOUT = "timeout"
ERROR, LINKS, QUERY, SHOW_FAKE, SECONDS_LOADING = "error", "links", "query", "show_fake", 3


@pytest.fixture
def tax() -> Taxonomy:
    tax = Taxonomy()
    for name in ("A", "B", "C"):
        uri = f"https://example.org/z#{name}"
        tax.concepts[uri] = Concept(uri=uri, labels=[Label("en", name, LabelType.PREF)])
    return tax


def reply(tax, method, params=None, viz=None):
    message = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return ms.handle_message(message, tax, call=ms.CallContext(base_url=BASE, viz=viz))["result"]


def answered(tax, tool, arguments, viz=None):
    result = reply(tax, "tools/call", {"name": tool, "arguments": arguments}, viz)
    return json.loads(result["content"][0]["text"])


def test_the_show_tools_follow_the_usual_ones_in_the_order_of_the_registry(tax):
    registry = VizRegistry([FakeTool("b-view", "x"), FakeTool("a-view", "y")])

    names = [t["name"] for t in reply(tax, "tools/list", viz=registry)["tools"]]

    assert names == [*[t["name"] for t in ms.TOOLS], "show_b_view", "show_a_view"]


def test_without_a_registry_the_list_is_exactly_the_usual_tools(tax):
    assert reply(tax, "tools/list")["tools"] == ms.TOOLS


def test_a_failed_query_is_the_answer_of_a_show_tool(tax):
    registry = VizRegistry([FakeTool()])

    answer = answered(tax, SHOW_FAKE, {QUERY: "DELETE WHERE { ?s ?p ?o }"}, registry)

    assert answer[ERROR] == "read_only"


def test_a_show_tool_runs_its_query_with_the_deadline_of_run_sparql(tax, monkeypatch):
    seen = {}

    def run_query(_tax, query, options):
        seen.update(query=query, options=options)
        return {}, None

    monkeypatch.setattr(ms.ctx, "run_query", run_query)

    answered(tax, SHOW_FAKE, {QUERY: ROWS}, VizRegistry([FakeTool()]))

    assert seen == {QUERY: ROWS, "options": {TIMEOUT: ms.ctx.SPARQL_TIMEOUT_S}}


def test_a_show_tool_without_a_query_is_a_missing_argument(tax):
    answer = answered(tax, SHOW_FAKE, {}, VizRegistry([FakeTool()]))

    assert answer == {ERROR: "missing_argument", "argument": QUERY}


def test_a_tool_that_asks_nothing_still_runs_without_a_query(tax):
    answer = answered(tax, "get_vocabulary", {}, VizRegistry([FakeTool()]))

    assert "error" not in answer


def test_a_name_that_no_enabled_tool_answers_to_is_unknown(tax):
    answer = answered(tax, "show_other", {QUERY: ROWS}, VizRegistry([FakeTool()]))

    assert answer == {ERROR: "unknown_tool", "tool": "show_other"}
    assert answered(tax, SHOW_FAKE, {QUERY: ROWS})[ERROR] == "unknown_tool"


def test_a_show_tool_waits_for_the_graph_like_run_sparql(tax, monkeypatch):
    monkeypatch.setattr(ms.warmup, "loading_seconds", lambda _tax: SECONDS_LOADING)

    answer = answered(tax, SHOW_FAKE, {QUERY: ROWS}, VizRegistry([FakeTool()]))

    assert answer[ERROR] == ms.warmup.LOADING
    assert answer["seconds"] == SECONDS_LOADING


def test_an_answer_carries_a_link_for_each_view_that_can_draw_it(tax):
    registry = VizRegistry([FakeTool("one", "x"), FakeTool("two", "y")])

    payload = mc.sparql_payload(tax, ROWS, viz=registry, base=BASE + "/")

    assert payload[LINKS] == [
        {"view": "one", "kind": "x", "url": f"{BASE}/views/one", "count": 2},
        {"view": "two", "kind": "y", "url": f"{BASE}/views/two", "count": 2},
    ]


def test_an_answer_no_view_can_draw_carries_no_links_key(tax):
    payload = mc.sparql_payload(tax, NO_ROWS, viz=VizRegistry([FakeTool()]), base=BASE)

    assert LINKS not in payload


def test_an_answer_without_a_registry_carries_no_links_key(tax):
    assert LINKS not in mc.sparql_payload(tax, ROWS, base=BASE)


def test_the_registry_of_the_caller_reaches_the_query(tax, monkeypatch):
    seen = {}
    monkeypatch.setattr(ms.ctx, "run_sparql", lambda _t, _q, **options: seen.update(options) or {})
    registry = VizRegistry([FakeTool()])

    ms._sparql(tax, ms.CallContext(viz=registry), ROWS, ms.agent_view.Window(1, 0))

    assert seen["viz"] is registry


def test_a_show_tool_hands_the_view_the_result_its_arguments_and_the_caller(tax, monkeypatch):
    seen = {}
    ran = {}

    def run_query(taxonomy, query, options):
        ran.update(taxonomy=taxonomy, query=query)
        return {}, "the result"

    monkeypatch.setattr(ms.ctx, "run_query", run_query)
    monkeypatch.setattr(ms.mcp_viz, "show", lambda *given: seen.update(given=given) or {"shown": 1})
    tool = FakeTool()
    views = ms.HttpViewOpener()
    call = ms.CallContext(base_url=BASE, views=views, viz=VizRegistry([tool]), untraced=True)
    args = {QUERY: ROWS, "open": False}

    result = ms._tool_show(tool, tax, call, args)

    assert result == {"shown": 1}
    assert ran == {"taxonomy": tax, "query": ROWS}
    assert seen["given"] == (tool, "the result", args, BASE, views)
