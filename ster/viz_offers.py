"""What the enabled viz tools offer for a query's result: the links an answer carries.

Transport-free, so the MCP answer and the REST answer can carry the same ``links``. It asks the
registry (:mod:`ster.viz_registry`) and knows no particular tool: a link is a tool name, its kind, a
URL and a size.
"""

from __future__ import annotations

from typing import Any

from .result_profile import ResultProfile, profile_of
from .server_settings import configured_server
from .viz_registry import VizRegistry
from .viz_tool import ViewRequest


def server_address(base: str | None) -> str:
    """The address a link must name: the one the caller reached the server on, else the configured one."""
    if base:
        return base.rstrip("/")
    url, port = configured_server()
    return f"{url}:{port}"


def profile_of_result(result: Any) -> ResultProfile:
    """The profile of a ``QueryResult``: what a viz tool decides on."""
    return profile_of(result.columns, result.rows, result.query_type)


def links_for(
    registry: VizRegistry, result: Any, query: str, base: str | None
) -> list[dict[str, Any]]:
    """One link per enabled tool that can draw *result*; a tool that cannot is left out here (its
    ``show_<view>`` tool says why when asked)."""
    request = ViewRequest(sparql=query, base_url=server_address(base))
    offers = registry.offers(profile_of_result(result), request)
    kinds = {tool.descriptor.name: tool.descriptor.kind for tool in registry.tools}
    return [
        {"view": name, "kind": kinds[name], "url": offer.url, "count": offer.count}
        for name, offer in offers.items()
        if offer.url is not None
    ]
