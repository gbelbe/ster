"""What an MCP client reads, kept in files: ``tools/list`` per profile, ``initialize`` and one conversation.

The expected answers live in ``tests/golden/mcp``. A change to what a client sees (a tool added, a
description reworded, a field renamed) shows as a diff in those files, to be read and committed on purpose.
Regenerate with ``UPDATE_GOLDEN=1 pytest tests/tangled/unit/test_mcp_golden.py``.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from ster import mcp_server as ms
from ster._version import __version__
from ster.model import Concept, Label, LabelType, Taxonomy
from ster.viz_registry import VizRegistry
from tests.support.fake_viz import FakeTool

GOLDEN = Path(__file__).resolve().parents[2] / "golden" / "mcp"
BASE = "https://ster.test"
NS = "https://example.org/zoo#"
UNTRACED = {"com.adeo/untraced": True}
LIST_ALL = [("fake", "table"), ("road-map", "map"), ("time-line", "timeline")]
RPC = "jsonrpc"
INITIALIZE, TOOLS_LIST, RUN_SPARQL, QUERY = "initialize", "tools/list", "run_sparql", "query"
PROTOCOL = {"protocolVersion": "2025-06-18"}


def expect(name: str, actual: Any) -> None:
    """Compare *actual* with the committed file, or write it when UPDATE_GOLDEN is set."""
    path = GOLDEN / f"{name}.json"
    text = json.dumps(actual, indent=2, ensure_ascii=False) + "\n"
    if os.environ.get("UPDATE_GOLDEN"):
        path.write_text(text, encoding="utf-8")
    assert path.read_text(encoding="utf-8") == text, (
        f"{path.name} differs: if the change is meant, run UPDATE_GOLDEN=1 pytest {__file__}"
    )


@pytest.fixture
def zoo() -> Taxonomy:
    tax = Taxonomy()
    tax.ontology_uri = "https://example.org/zoo"
    for name in ("Animal", "Dog", "Cat"):
        tax.concepts[NS + name] = Concept(
            uri=NS + name, labels=[Label(lang="en", value=name, type=LabelType.PREF)]
        )
    return tax


def registry(tools: list[tuple[str, str]]) -> VizRegistry | None:
    return VizRegistry([FakeTool(name, kind) for name, kind in tools]) if tools else None


def send(zoo, viz, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    message = {RPC: "2.0", "id": 1, "method": method, "params": params or {}}
    return ms.handle_message(message, zoo, call=ms.CallContext(base_url=BASE, viz=viz))


def call(zoo, viz, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    params = {"name": tool, "arguments": arguments, "_meta": UNTRACED}
    return send(zoo, viz, "tools/call", params)


def test_the_tool_list_with_no_viz_tool(zoo):
    expect("tools_list_no_viz", send(zoo, None, TOOLS_LIST))


def test_the_tool_list_with_one_viz_tool(zoo):
    expect("tools_list_one_viz", send(zoo, registry(LIST_ALL[1:2]), TOOLS_LIST))


def test_the_tool_list_with_every_viz_tool(zoo):
    expect("tools_list_all_viz", send(zoo, registry(LIST_ALL), TOOLS_LIST))


def test_initialize_does_not_depend_on_the_viz_tools_enabled(zoo):
    reply = send(zoo, registry(LIST_ALL), INITIALIZE, PROTOCOL)
    assert reply == send(zoo, None, INITIALIZE, PROTOCOL)
    reply["result"]["serverInfo"]["version"] = "<version>"
    expect(INITIALIZE, reply)
    assert __version__  # the version is masked above: it changes with every release


def test_a_conversation_asks_for_data_then_for_a_view(zoo):
    viz = registry(LIST_ALL[:2])
    query_text = "SELECT ?s WHERE { ?s ?p ?o } LIMIT 2"

    steps = [
        call(zoo, viz, RUN_SPARQL, {QUERY: query_text}),
        call(zoo, viz, "show_road_map", {QUERY: query_text, "open": False}),
        call(zoo, viz, RUN_SPARQL, {QUERY: query_text, "view": "map"}),
        call(zoo, viz, "show_time_line", {QUERY: query_text}),
    ]

    expect("conversation_data_then_view", steps)
