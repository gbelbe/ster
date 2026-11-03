"""A caller that draws views inside its own answer gets no browser window, and is told so."""

from __future__ import annotations

from types import SimpleNamespace

from ster import mcp_server, mcp_views
from ster.api import (
    _caller_shows_views_inline,
)
from ster.model import Taxonomy

LINK = "http://127.0.0.1:1/viz?q=x"


def _api_post(_path, _body):
    return 200, {"view_url": LINK, "view_count": 3}


def _request(**headers):
    return SimpleNamespace(headers=headers)


def test_the_inline_header_is_recognised():
    assert _caller_shows_views_inline(_request(**{"x-ster-views": "inline"}))
    assert not _caller_shows_views_inline(_request())
    assert not _caller_shows_views_inline(_request(**{"x-ster-views": "window"}))


def test_an_inline_caller_is_told_the_view_is_shown_below():
    result = mcp_views.open_view(
        {"view": "graph", "query": "CONSTRUCT {?s ?p ?o} WHERE {?s ?p ?o}"},
        mcp_views.HttpViewOpener(api_post=_api_post, inline=True),
    )
    assert result["opened"] is False
    assert result["url"] == LINK
    assert result["hint"] == mcp_views.INLINE_HINT


def test_any_other_caller_still_gets_the_link_to_pass_on():
    result = mcp_views.open_view(
        {"view": "graph", "query": "q"}, mcp_views.HttpViewOpener(api_post=_api_post)
    )
    assert "give this link" in result["hint"]


def test_the_tool_passes_the_callers_choice_on():
    call = mcp_server.CallContext(
        base_url="http://x/", views=mcp_views.HttpViewOpener(api_post=_api_post, inline=True)
    )
    result = mcp_server._tool_open_view(Taxonomy(), call, {"view": "graph", "query": "q"})
    assert result["hint"] == mcp_views.INLINE_HINT
