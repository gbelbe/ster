"""Both transports call one function, because neither owns it.

`/api/sparql_query` and the MCP `run_sparql` tool call one function. That is the
stated design — the endpoint's own docstring says "MCP is a transport; the logic
belongs here" — and `view` is handled in that function, so the REST endpoint keeps it
(its page and `open_view` build on it). The MCP tool does not take it any more: it
returns data, and a result is shown by a `show_<view>` tool.
"""

from __future__ import annotations

import inspect

import pytest

from ster import mcp_context, view_payload
from ster.api import QueryIn
from ster.mcp_server import TOOLS

pytestmark = pytest.mark.mutation


def _run_sparql_tool() -> dict:
    return next(tool for tool in TOOLS if tool["name"] == "run_sparql")


def test_the_mcp_tool_returns_data_only():
    """What run_sparql returns is data; the views of a result are the show tools' (and open_view's) to open."""
    properties = _run_sparql_tool()["inputSchema"]["properties"]

    assert not {"view", "open", "after", "before", "group", "lane", "fold"} & set(properties)


def test_the_rest_endpoint_still_accepts_a_view():
    assert "view" in QueryIn.model_fields


def test_view_is_optional_on_the_rest_endpoint():
    """The rows are the point."""
    assert "view" not in _run_sparql_tool()["inputSchema"]["required"]
    assert QueryIn.model_fields["view"].default is None


def test_the_view_is_handled_beside_the_shared_function_and_not_in_it():
    """The query side answers with data and links; a built-in view is added by ``view_payload``, which the
    REST endpoint calls. ``run_sparql`` forwards and does nothing else."""
    assert "view" not in inspect.signature(mcp_context.sparql_payload).parameters
    assert "view" in inspect.signature(view_payload.payload_with_view).parameters
    body = inspect.getsource(mcp_context.run_sparql)

    assert "sparql_payload(taxonomy, query, **" in body
    assert "annotate" not in body, "the alias must not grow logic of its own"
