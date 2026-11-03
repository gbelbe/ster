"""BDD step definitions for tests/features/mcp/show_view_tools.feature."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import mcp_server as ms
from ster.mcp_views import HttpViewOpener
from ster.model import Concept, Label, LabelType, Taxonomy
from ster.viz_registry import VizRegistry
from tests.support.fake_viz import FakeTool

scenarios("../../features/mcp/show_view_tools.feature")

NS = "https://example.org/zoo#"
ROWS = "SELECT ?s WHERE {{ ?s ?p ?o }} LIMIT {n}"
NO_ROWS = "SELECT ?s WHERE { ?s <urn:never> ?o }"
UPDATE = "DELETE WHERE { ?s ?p ?o }"
QUERY = "query"
TOOLS = "tools"
OPENED, RUN_SPARQL, SHOW = "opened", "run_sparql", "show_"
ANSWER, BROWSER, LISTED = "answer", "browser", "listed"


class OptionTool(FakeTool):
    """A tool with an option, that remembers the options it was asked with."""

    def __init__(self, name: str, option: str) -> None:
        super().__init__(name)
        self.asked: dict[str, Any] = {}
        self.descriptor = type(self.descriptor)(
            name=name,
            kind="table",
            label=name.title(),
            parameters={"type": "object", "properties": {option: {"type": "integer"}}},
        )

    def offer(self, profile, request):
        self.asked = dict(request.options)
        return super().offer(profile, request)


@pytest.fixture
def world() -> dict[str, Any]:
    return {TOOLS: [], OPENED: [], BROWSER: False}


@given("a graph with a few concepts")  # noqa: V103
def graph(world: dict[str, Any]) -> None:
    tax = Taxonomy()
    for name in ("Animal", "Dog", "Cat", "Bird"):
        tax.concepts[NS + name] = Concept(
            uri=NS + name, labels=[Label(lang="en", value=name, type=LabelType.PREF)]
        )
    world["taxonomy"] = tax


@given(parsers.parse('the viz tools "{first}" and "{second}" are enabled'))  # noqa: V103
def two_tools(world: dict[str, Any], first: str, second: str) -> None:
    world[TOOLS] = [FakeTool(first), FakeTool(second, kind="map")]


@given(parsers.parse('the viz tool "{name}" is enabled'))  # noqa: V103
def one_tool(world: dict[str, Any], name: str) -> None:
    world[TOOLS] = [FakeTool(name)]


@given(parsers.parse('the viz tool "{name}" is enabled with the option "{option}"'))  # noqa: V103
def tool_with_option(world: dict[str, Any], name: str, option: str) -> None:
    world[TOOLS] = [OptionTool(name, option)]


@given("the caller can open a browser")  # noqa: V103
def can_open(world: dict[str, Any]) -> None:
    world[BROWSER] = True


def show_tool(view: str) -> str:
    return SHOW + view.replace("-", "_")


def _call(world: dict[str, Any]) -> ms.CallContext:
    def open_browser(url: str) -> bool:
        world[OPENED].append(url)
        return True

    return ms.CallContext(
        base_url="https://ster.test/",
        viz=VizRegistry(world[TOOLS]),
        views=HttpViewOpener(open_browser=open_browser if world[BROWSER] else None),
    )


def _rpc(world: dict[str, Any], method: str, params: dict[str, Any] | None = None) -> Any:
    message = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return ms.handle_message(message, world["taxonomy"], call=_call(world))["result"]


def _answer(world: dict[str, Any], tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    result = _rpc(world, "tools/call", {"name": tool, "arguments": arguments})
    return json.loads(result["content"][0]["text"])


@when("a client lists the tools")  # noqa: V103
def list_tools(world: dict[str, Any]) -> None:
    world[LISTED] = {tool["name"]: tool for tool in _rpc(world, "tools/list")[TOOLS]}


@when(parsers.parse('a client shows a query with {n:d} rows in "{view}"'))  # noqa: V103
def show_rows(world: dict[str, Any], n: int, view: str) -> None:
    name = show_tool(view)
    world[ANSWER] = _answer(world, name, {QUERY: ROWS.format(n=n)})


@when(parsers.parse('a client shows a query with {n:d} rows in "{view}" with zoom {zoom:d}'))  # noqa: V103
def show_with_zoom(world: dict[str, Any], n: int, view: str, zoom: int) -> None:
    name = show_tool(view)
    world[ANSWER] = _answer(world, name, {QUERY: ROWS.format(n=n), "zoom": zoom, "other": 1})


@when(parsers.parse('a client shows a query with no rows in "{view}"'))  # noqa: V103
def show_no_rows(world: dict[str, Any], view: str) -> None:
    world[ANSWER] = _answer(world, show_tool(view), {QUERY: NO_ROWS})


@when(parsers.parse('a client shows no query in "{view}"'))  # noqa: V103
def show_nothing(world: dict[str, Any], view: str) -> None:
    world[ANSWER] = _answer(world, show_tool(view), {})


@when(parsers.parse('a client shows an update in "{view}"'))  # noqa: V103
def show_update(world: dict[str, Any], view: str) -> None:
    world[ANSWER] = _answer(world, show_tool(view), {QUERY: UPDATE})


@when(parsers.parse('a client calls "{name}"'))  # noqa: V103
def call_named(world: dict[str, Any], name: str) -> None:
    world[ANSWER] = _answer(world, name, {QUERY: NO_ROWS})


@when(parsers.parse("a client runs a query with {n:d} rows"))  # noqa: V103
def run_rows(world: dict[str, Any], n: int) -> None:
    world[ANSWER] = _answer(world, RUN_SPARQL, {QUERY: ROWS.format(n=n)})


@when("a client runs a query with no rows")  # noqa: V103
def run_no_rows(world: dict[str, Any]) -> None:
    world[ANSWER] = _answer(world, RUN_SPARQL, {QUERY: NO_ROWS})


@when(parsers.parse('a client runs a query with the removed argument "{argument}"'))  # noqa: V103
def run_removed(world: dict[str, Any], argument: str) -> None:
    world[ANSWER] = _answer(world, RUN_SPARQL, {QUERY: ROWS.format(n=1), argument: "x"})


@then("the answer names a show tool and open_view")  # noqa: V103
def names_where_to_go(world: dict[str, Any]) -> None:
    assert "show_<view>" in world[ANSWER]["message"]
    assert "open_view" in world[ANSWER]["message"]


@then(parsers.parse("the list holds {first} and {second}"))  # noqa: V103
def list_holds(world: dict[str, Any], first: str, second: str) -> None:
    assert {first, second} <= set(world[LISTED])


@then("the list still holds run_sparql")  # noqa: V103
def list_has_run_sparql(world: dict[str, Any]) -> None:
    assert RUN_SPARQL in world[LISTED]


@then("no tool is a show tool")  # noqa: V103
def no_show_tool(world: dict[str, Any]) -> None:
    assert [n for n in world[LISTED] if n.startswith("show_")] == []


@then(parsers.parse("{name} takes query, open and {option}"))  # noqa: V103
def takes(world: dict[str, Any], name: str, option: str) -> None:
    schema = world[LISTED][name]["inputSchema"]
    assert list(schema["properties"]) == [QUERY, "open", option]
    assert schema["required"] == [QUERY]
    assert schema["additionalProperties"] is False


@then(parsers.parse('the answer links the view "{view}" with {n:d} items'))  # noqa: V103
def links_view(world: dict[str, Any], view: str, n: int) -> None:
    assert world[ANSWER]["view"] == view
    assert world[ANSWER]["url"] == f"https://ster.test/views/{view}"
    assert world[ANSWER]["count"] == n


@then("the page was not opened")  # noqa: V103
def not_opened(world: dict[str, Any]) -> None:
    assert world[ANSWER][OPENED] is False
    assert world[OPENED] == []


@then("the page was opened")  # noqa: V103
def opened(world: dict[str, Any]) -> None:
    assert world[ANSWER][OPENED] is True
    assert world[OPENED] == [world[ANSWER]["url"]]


@then(parsers.parse("the view was asked with zoom {zoom:d}"))  # noqa: V103
def asked_with(world: dict[str, Any], zoom: int) -> None:
    assert world[TOOLS][0].asked == {"zoom": zoom}


@then(parsers.parse('the answer says the view "{view}" is unavailable because there are no rows'))  # noqa: V103
def unavailable(world: dict[str, Any], view: str) -> None:
    answer = world[ANSWER]
    assert (answer["view"], answer["unavailable"]) == (
        view,
        "no rows — run a query that returns some",
    )
    assert "url" not in answer


@then(parsers.parse('the answer is the error "{code}"'))  # noqa: V103
def is_error(world: dict[str, Any], code: str) -> None:
    assert world[ANSWER]["error"] == code


@then(parsers.parse('the answer links the views "{first}" and "{second}"'))  # noqa: V103
def links_views(world: dict[str, Any], first: str, second: str) -> None:
    links = world[ANSWER]["links"]
    assert [link["view"] for link in links] == [first, second]
    assert links[0] == {
        "view": first,
        "kind": "table",
        "url": f"https://ster.test/views/{first}",
        "count": 3,
    }


@then("the answer has no links")  # noqa: V103
def no_links(world: dict[str, Any]) -> None:
    assert "links" not in world[ANSWER]
