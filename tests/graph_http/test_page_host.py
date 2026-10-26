"""A viz tool mounts its pages and assets under /views/<name>, and the product starts without it."""

from __future__ import annotations

from http import HTTPStatus
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from ster.graph_http.page_host import FastApiPageHost, mount_views, with_token
from ster.viz_registry import VizRegistry
from tests.support.fake_viz import FakeTool

NO_STORE = "no-cache, no-store, must-revalidate"
TOKEN = "tok-123"
META = '<meta name="ster-api-token" content="tok-123">'


class _PageTool(FakeTool):
    """A tool with two pages and an assets folder holding one file."""

    def __init__(self, name: str, assets: Path | None = None) -> None:
        super().__init__(name, kind=name)
        self._assets = assets

    def mount(self, host) -> None:
        host.page("/", lambda request: f"<p>{self.descriptor.name} embed={request.embed}</p>")
        host.page("/detail", lambda request: f"<p>q={request.query.get('q')}</p>")
        if self._assets is not None:
            host.assets(self._assets)


def _client(*tools: _PageTool) -> TestClient:
    app = FastAPI()
    mount_views(app, VizRegistry(tools), TOKEN)
    return TestClient(app)


def test_the_root_page_answers_with_and_without_the_slash() -> None:
    client = _client(_PageTool("charts"))

    for path in ("/views/charts", "/views/charts/"):
        response = client.get(path, follow_redirects=False)
        assert (response.status_code, response.text) == (
            HTTPStatus.OK,
            META + "<p>charts embed=False</p>",
        )


def test_a_page_is_given_the_query_string() -> None:
    response = _client(_PageTool("charts")).get("/views/charts/detail", params={"q": "a b"})

    assert response.text == META + "<p>q=a b</p>"


def test_a_page_is_told_when_it_is_embedded() -> None:
    client = _client(_PageTool("charts"))

    assert (
        client.get("/views/charts/", params={"embed": "1"}).text
        == META + "<p>charts embed=True</p>"
    )
    assert (
        client.get("/views/charts/", params={"embed": "0"}).text
        == META + "<p>charts embed=False</p>"
    )


def test_a_page_is_never_cached() -> None:
    response = _client(_PageTool("charts")).get("/views/charts/")

    assert response.headers["cache-control"] == NO_STORE
    assert response.headers["content-type"].startswith("text/html")


def test_two_tools_keep_their_own_prefix() -> None:
    client = _client(_PageTool("charts"), _PageTool("map"))

    assert client.get("/views/charts/").text == META + "<p>charts embed=False</p>"
    assert client.get("/views/map/").text == META + "<p>map embed=False</p>"
    assert client.get("/views/other/").status_code == HTTPStatus.NOT_FOUND


def test_assets_are_served_under_the_tool_s_own_prefix(tmp_path: Path) -> None:
    (tmp_path / "app.js").write_text("console.log(1)", encoding="utf-8")
    client = _client(_PageTool("charts", tmp_path), _PageTool("map"))

    assert client.get("/views/charts/assets/app.js").text == "console.log(1)"
    assert client.get("/views/map/assets/app.js").status_code == HTTPStatus.NOT_FOUND


def test_a_tool_that_is_not_enabled_mounts_nothing() -> None:
    app = FastAPI()
    mount_views(app, VizRegistry([_PageTool("charts"), _PageTool("map")], enabled=["map"]), TOKEN)
    client = TestClient(app)

    assert client.get("/views/map/").status_code == HTTPStatus.OK
    assert client.get("/views/charts/").status_code == HTTPStatus.NOT_FOUND


def test_a_server_with_no_tool_has_no_view() -> None:
    app = FastAPI()
    mount_views(app, VizRegistry(()), TOKEN)

    assert TestClient(app).get("/views/charts/").status_code == HTTPStatus.NOT_FOUND


def test_the_host_of_a_tool_is_built_from_its_name() -> None:
    app = FastAPI()
    FastApiPageHost(app, "charts", TOKEN).page("/x", lambda request: "x")

    assert TestClient(app).get("/views/charts/x").text == META + "x"


def test_a_page_with_a_head_gets_the_token_right_after_it() -> None:
    page = "<!doctype html><html><head><title>t</title></head><body></body></html>"

    assert with_token(page, TOKEN) == (
        f"<!doctype html><html><head>{META}<title>t</title></head><body></body></html>"
    )


def test_a_head_with_attributes_or_capitals_is_still_found() -> None:
    assert with_token('<HEAD lang="en"><x>', TOKEN) == f'<HEAD lang="en">{META}<x>'


def test_a_page_with_no_head_gets_the_token_at_the_top() -> None:
    assert with_token("<p>hi</p>", TOKEN) == f"{META}<p>hi</p>"


def test_a_token_that_would_break_out_of_the_tag_is_escaped() -> None:
    page = with_token("<head></head>", 'a"><script>x</script>')

    assert "<script>" not in page
    assert 'content="a&quot;&gt;&lt;script&gt;x&lt;/script&gt;"' in page


def test_a_served_page_carries_the_token_its_tool_can_read() -> None:
    class Tool(_PageTool):
        def mount(self, host) -> None:
            host.page("/", lambda request: "<html><head></head><body>x</body></html>")

    response = _client(Tool("charts")).get("/views/charts/")

    assert response.text == f"<html><head>{META}</head><body>x</body></html>"
