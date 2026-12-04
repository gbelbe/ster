"""A viz tool mounts its pages and assets under /views/<name>, and the product starts without it."""

from __future__ import annotations

from http import HTTPStatus
from pathlib import Path

import rdflib
from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

from ster.graph_http.page_host import FastApiPageHost, mount_views, with_token
from ster.reload_notice import script_tag
from ster.viz_registry import VizRegistry
from ster.viz_tool import ViewRefused
from tests.support.fake_viz import FakeTool

NO_STORE = "no-cache, no-store, must-revalidate"
TOKEN = "tok-123"
META = '<meta name="ster-api-token" content="tok-123">'
NOTICE = script_tag(
    TOKEN, live=False
)  # a tool's page keeps what it drew: the notice offers to reload it


class _Data:
    """What the host hands a data route: a graph of two triples."""

    def graph(self) -> rdflib.Graph:
        graph = rdflib.Graph()
        graph.parse(
            data="@prefix ex: <https://example.org/> . ex:a ex:p ex:b, ex:c .", format="turtle"
        )
        return graph


def _allow() -> None:
    """An authentication that lets every caller in."""


def _need_the_token(authorization: str | None = Header(default=None)) -> None:
    """An authentication that wants ``Authorization: Bearer <token>``."""
    if authorization != f"Bearer {TOKEN}":
        raise HTTPException(status_code=HTTPStatus.UNAUTHORIZED, detail="Unauthorized")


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
    mount_views(app, VizRegistry(tools), TOKEN, _Data(), _allow)
    return TestClient(app)


def test_the_root_page_answers_with_and_without_the_slash() -> None:
    client = _client(_PageTool("charts"))

    for path in ("/views/charts", "/views/charts/"):
        response = client.get(path, follow_redirects=False)
        assert (response.status_code, response.text) == (
            HTTPStatus.OK,
            META + "<p>charts embed=False</p>" + NOTICE,
        )


def test_a_page_is_given_the_query_string() -> None:
    response = _client(_PageTool("charts")).get("/views/charts/detail", params={"q": "a b"})

    assert response.text == META + "<p>q=a b</p>" + NOTICE


def test_a_page_is_told_when_it_is_embedded() -> None:
    client = _client(_PageTool("charts"))

    assert (
        client.get("/views/charts/", params={"embed": "1"}).text
        == META + "<p>charts embed=True</p>" + NOTICE
    )
    assert (
        client.get("/views/charts/", params={"embed": "0"}).text
        == META + "<p>charts embed=False</p>" + NOTICE
    )


def test_a_page_is_never_cached() -> None:
    response = _client(_PageTool("charts")).get("/views/charts/")

    assert response.headers["cache-control"] == NO_STORE
    assert response.headers["content-type"].startswith("text/html")


def test_two_tools_keep_their_own_prefix() -> None:
    client = _client(_PageTool("charts"), _PageTool("map"))

    assert client.get("/views/charts/").text == META + "<p>charts embed=False</p>" + NOTICE
    assert client.get("/views/map/").text == META + "<p>map embed=False</p>" + NOTICE
    assert client.get("/views/other/").status_code == HTTPStatus.NOT_FOUND


def test_assets_are_served_under_the_tool_s_own_prefix(tmp_path: Path) -> None:
    (tmp_path / "app.js").write_text("console.log(1)", encoding="utf-8")
    client = _client(_PageTool("charts", tmp_path), _PageTool("map"))

    assert client.get("/views/charts/assets/app.js").text == "console.log(1)"
    assert client.get("/views/map/assets/app.js").status_code == HTTPStatus.NOT_FOUND


def test_a_tool_that_is_not_enabled_mounts_nothing() -> None:
    app = FastAPI()
    mount_views(
        app,
        VizRegistry([_PageTool("charts"), _PageTool("map")], enabled=["map"]),
        TOKEN,
        _Data(),
        _allow,
    )
    client = TestClient(app)

    assert client.get("/views/map/").status_code == HTTPStatus.OK
    assert client.get("/views/charts/").status_code == HTTPStatus.NOT_FOUND


def test_a_server_with_no_tool_has_no_view() -> None:
    app = FastAPI()
    mount_views(app, VizRegistry(()), TOKEN, _Data(), _allow)

    assert TestClient(app).get("/views/charts/").status_code == HTTPStatus.NOT_FOUND


def test_the_host_of_a_tool_is_built_from_its_name() -> None:
    app = FastAPI()
    FastApiPageHost(app, "charts", TOKEN, _Data(), _allow).page("/x", lambda request: "x")

    assert TestClient(app).get("/views/charts/x").text == META + "x" + NOTICE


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

    assert response.text == f"<html><head>{META}</head><body>x" + NOTICE + "</body></html>"


# ── data routes: POST /views/<name>/api<path> ─────────────────────────────────

AUTH = {"Authorization": f"Bearer {TOKEN}"}
TRIPLES = "/views/dates/api/triples"
ASKED = "asked"


class _DataTool(FakeTool):
    """A tool with two data routes: one counts the triples it can read, one refuses."""

    def mount(self, host) -> None:
        host.api(
            "/triples", lambda request, data: {"triples": len(data.graph()), ASKED: request.body}
        )

        def refuse(request, data):
            raise ViewRefused("nothing to see", status=HTTPStatus.UNPROCESSABLE_ENTITY)

        host.api("/refuse", refuse)


def _data_client(check_auth=_need_the_token) -> TestClient:
    app = FastAPI()
    mount_views(app, VizRegistry([_DataTool("dates")]), TOKEN, _Data(), check_auth)
    return TestClient(app)


def test_a_data_route_answers_json_from_the_data_it_is_given() -> None:
    response = _data_client().post(TRIPLES, json={"uris": ["x"]}, headers=AUTH)

    assert (response.status_code, response.json()) == (
        HTTPStatus.OK,
        {"triples": 2, ASKED: {"uris": ["x"]}},
    )


def test_a_data_route_without_a_body_gets_an_empty_one() -> None:
    response = _data_client().post(TRIPLES, headers=AUTH)

    assert response.json()[ASKED] == {}


def test_a_data_route_wants_the_token_before_the_handler_runs() -> None:
    client = _data_client()

    assert client.post(TRIPLES, json={}).status_code == HTTPStatus.UNAUTHORIZED
    wrong = {"Authorization": "Bearer nope"}
    assert client.post(TRIPLES, json={}, headers=wrong).status_code == HTTPStatus.UNAUTHORIZED


def test_a_refusal_from_a_data_route_becomes_its_status_and_detail() -> None:
    response = _data_client().post("/views/dates/api/refuse", json={}, headers=AUTH)

    assert (response.status_code, response.json()) == (
        HTTPStatus.UNPROCESSABLE_ENTITY,
        {"detail": "nothing to see"},
    )


def test_a_data_route_is_post_only_and_under_the_tool_s_own_prefix() -> None:
    client = _data_client()

    assert client.get(TRIPLES, headers=AUTH).status_code == HTTPStatus.METHOD_NOT_ALLOWED
    assert (
        client.post("/views/other/api/triples", json={}, headers=AUTH).status_code
        == HTTPStatus.NOT_FOUND
    )


def test_a_view_refusal_defaults_to_a_bad_request() -> None:
    assert ViewRefused("no").status == HTTPStatus.BAD_REQUEST


# ── pages that read the data, and pages that refuse ───────────────────────────


class _PrimedTool(FakeTool):
    """A page that primes itself from the graph, and one that refuses."""

    def mount(self, host) -> None:
        host.page("/", lambda request: f"<p>{len(request.data.graph())} triples</p>")

        def refuse(request):
            raise ViewRefused("no such focus", status=HTTPStatus.UNPROCESSABLE_ENTITY)

        host.page("/refuse", refuse)


def _primed_client() -> TestClient:
    app = FastAPI()
    mount_views(app, VizRegistry([_PrimedTool("dates")]), TOKEN, _Data(), _allow)
    return TestClient(app)


def test_a_page_is_given_the_data_it_may_read() -> None:
    assert _primed_client().get("/views/dates/").text == META + "<p>2 triples</p>" + NOTICE


def test_a_page_that_refuses_is_answered_with_its_status_and_detail() -> None:
    response = _primed_client().get("/views/dates/refuse")

    assert (response.status_code, response.json()) == (
        HTTPStatus.UNPROCESSABLE_ENTITY,
        {"detail": "no such focus"},
    )
