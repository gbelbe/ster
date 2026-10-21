"""The viz tools as an MCP client sees them: one ``show_<view>`` tool per enabled tool.

The declaration is derived from the tool's descriptor (:mod:`ster.viz_tool`), so adding a viz tool
adds an MCP tool with no line written here. A call runs the query, asks the tool whether it can draw
the result, and opens or links the page through the same :class:`~ster.mcp_views.ViewOpener` the
other views tools use.
"""

from __future__ import annotations

from typing import Any, Final

from .mcp_views import INLINE_HINT, ViewOpener
from .viz_offers import profile_of_result, server_address
from .viz_registry import VizRegistry
from .viz_tool import ViewDescriptor, ViewRequest, VizTool

SHOW_PREFIX: Final = "show_"
ARG_QUERY: Final = "query"
ARG_OPEN: Final = "open"
_OPEN_HELP: Final = "false to get the link without opening a browser (default true)."
_DESCRIPTION: Final = "description"
_PROPERTIES: Final = "properties"
_QUERY_HELP: Final = "The SPARQL query whose result to show; build it as for run_sparql."


def show_name(view: str) -> str:
    """``show_<view>``: a view name has ``-``, a tool name has ``_``."""
    return SHOW_PREFIX + view.replace("-", "_")


def show_declaration(descriptor: ViewDescriptor) -> dict[str, Any]:
    """The ``tools/list`` entry of one view: its own parameters after ``query`` and ``open``."""
    own = dict(descriptor.parameters.get(_PROPERTIES, {}))
    about = descriptor.description or f"Show a query's result as a {descriptor.kind}."
    return {
        "name": show_name(descriptor.name),
        _DESCRIPTION: f"{descriptor.label}. {about}",
        "inputSchema": {
            "type": "object",
            _PROPERTIES: {
                ARG_QUERY: {"type": "string", _DESCRIPTION: _QUERY_HELP},
                ARG_OPEN: {"type": "boolean", _DESCRIPTION: _OPEN_HELP},
                **own,
            },
            "additionalProperties": False,
            "required": [ARG_QUERY],
        },
    }


def show_tools(registry: VizRegistry | None) -> list[dict[str, Any]]:
    """A declaration for every enabled viz tool; none without a registry."""
    return [show_declaration(tool.descriptor) for tool in registry.tools] if registry else []


def tool_for(registry: VizRegistry | None, name: str) -> VizTool | None:
    """The enabled viz tool a ``show_<view>`` tool name stands for."""
    if registry is None:
        return None
    return next((t for t in registry.tools if show_name(t.descriptor.name) == name), None)


def show(
    tool: VizTool, result: Any, args: dict[str, Any], base: str | None, views: ViewOpener
) -> dict[str, Any]:
    """The answer of one ``show_<view>`` call: the page opened or linked, or why there is none."""
    name = tool.descriptor.name
    parameters = tool.descriptor.parameters.get(_PROPERTIES, {})
    options = {key: value for key, value in args.items() if key in parameters}
    request = ViewRequest(args[ARG_QUERY], server_address(base), options)
    offer = tool.offer(profile_of_result(result), request)
    if offer.url is None:
        return {"view": name, "unavailable": offer.reason}
    answer: dict[str, Any] = {"view": name, "url": offer.url, "count": offer.count}
    answer["opened"] = bool(args.get(ARG_OPEN, True) is not False and views.open(offer.url))
    if not answer["opened"] and views.inline:
        answer["view_hint"] = INLINE_HINT
    return answer
