"""A caller that draws views inside its own answer gets no browser window, and is told so."""

from __future__ import annotations

from types import SimpleNamespace

from fastapi.testclient import TestClient

from ster import mcp_server, mcp_views
from ster.api import (
    SSEBroadcaster,
    _caller_session_question,
    _caller_shows_views_inline,
    create_app,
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


def _graph_page(tmp_path, query):
    app = create_app(
        Taxonomy(),
        "tok",
        SSEBroadcaster(),
        lambda t: None,
        html_fn=lambda root, full, sparql: "<html><head></head><body>graph</body></html>",
        file_path=tmp_path / "q.ttl",
    )
    return TestClient(app).get(f"/viz{query}").text


def test_the_graph_page_hides_its_chrome_when_embedded(tmp_path):
    page = _graph_page(tmp_path, "?embed=1")
    assert "#app-toolbar" in page and "#detail-panel" in page and "display:none" in page


def test_the_graph_page_keeps_its_chrome_otherwise(tmp_path):
    assert "ster-embed" not in _graph_page(tmp_path, "")


def _run_sparql_tool(monkeypatch, **call_kwargs):
    """run_sparql asked for a view, with the view itself already built (a link in the payload)."""
    monkeypatch.setattr(
        mcp_server.ctx, "run_sparql", lambda *_a, **_k: {"rows": [], "view_url": LINK}
    )
    call = mcp_server.CallContext(base_url="http://x/", **call_kwargs)
    return mcp_server._tool_run_sparql(Taxonomy(), call, {"query": "q", "view": "graph"})


def test_run_sparql_tells_an_inline_caller_the_view_is_shown_below(monkeypatch):
    result = _run_sparql_tool(monkeypatch, views=mcp_views.HttpViewOpener(inline=True))

    assert result["opened"] is False
    assert result["view_url"] == LINK
    assert result["view_hint"] == mcp_views.INLINE_HINT


def test_run_sparql_adds_no_hint_for_a_caller_that_is_neither_inline_nor_local(monkeypatch):
    result = _run_sparql_tool(monkeypatch)

    assert result["opened"] is False
    assert "view_hint" not in result


def test_run_sparql_opens_the_view_for_a_local_caller_and_drops_the_hint(monkeypatch):
    opened = []
    result = _run_sparql_tool(
        monkeypatch,
        views=mcp_views.HttpViewOpener(open_browser=lambda url: opened.append(url) or True),
    )

    assert opened == [LINK]
    assert result["opened"] is True
    assert "view_hint" not in result


def test_the_users_question_comes_from_a_header_for_clients_that_cannot_set_meta():
    sent = {"x-ster-session-question": "Quels%20magasins%20%C3%A0%20Lille%3F"}
    assert _caller_session_question(_request(**sent)) == "Quels magasins à Lille?"
    assert _caller_session_question(_request()) is None
    assert _caller_session_question(_request(**{"x-ster-session-question": "  "})) is None
