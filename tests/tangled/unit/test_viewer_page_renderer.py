"""The graph page renderer comes from the viewer server, not from the front-end that starts it."""

from __future__ import annotations

from pathlib import Path

import ster.viz_vowl._render as vowl_render
from ster.tui.viewer_server import NoViewerServer
from ster.viewer_server import ApiServerViewer

FILE = Path("zoo.ttl")
ROOT = "https://example.org/zoo#Animal"
TOKEN = "tok"
SPARQL = "SELECT 1"


def test_a_server_that_is_not_there_renders_an_empty_page() -> None:
    render = NoViewerServer().page_renderer(FILE)

    assert render("TAX", ROOT, TOKEN, True, SPARQL) == ""


def test_the_real_server_renders_the_page_for_its_file_with_what_it_was_asked(monkeypatch) -> None:
    seen: dict = {}

    def fake(taxonomy, path, **kwargs):
        seen.update(taxonomy=taxonomy, path=path, **kwargs)
        return "<html>zoo</html>"

    monkeypatch.setattr(vowl_render, "render_vowl_html", fake)

    page = ApiServerViewer().page_renderer(FILE)("TAX", ROOT, TOKEN, True, SPARQL)

    assert page == "<html>zoo</html>"
    assert seen == {
        "taxonomy": "TAX",
        "path": FILE,
        "api_token": TOKEN,
        "root_uri": ROOT,
        "full": True,
        "sparql": SPARQL,
    }


def test_the_page_defaults_to_the_whole_graph_with_no_query(monkeypatch) -> None:
    seen: dict = {}
    monkeypatch.setattr(
        vowl_render, "render_vowl_html", lambda taxonomy, path, **kwargs: seen.update(kwargs) or ""
    )

    ApiServerViewer().page_renderer(None)("TAX", None, TOKEN)

    assert (seen["full"], seen["sparql"], seen["root_uri"]) == (False, "", None)
