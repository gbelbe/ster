"""``ster.desktop.shell``: the page's requests and the links ster posts, answered without a socket."""

from __future__ import annotations

import json

import pytest

from ster.desktop import shell
from ster.desktop.shell import (
    BAD_REQUEST,
    CONFLICT,
    NO_CONTENT,
    NOT_FOUND,
    OK,
    ShellApp,
    page,
)
from ster.desktop.tabs import Tabs
from tests.support.desktop_shell import HOME, MAP

SECRET = "s3cret"

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests


@pytest.fixture
def app() -> ShellApp:
    return ShellApp(Tabs(HOME), SECRET)


def post(app: ShellApp, route: str, payload: object) -> int:
    return app.handle("POST", f"/{SECRET}/{route}", json.dumps(payload).encode()).status


def state(app: ShellApp) -> dict:
    response = app.handle("GET", f"/{SECRET}/tabs")
    assert response.status == OK
    return json.loads(response.body)


def test_the_page_is_served_at_the_secret_address() -> None:
    response = ShellApp(Tabs(HOME), SECRET).handle("GET", f"/{SECRET}/")

    assert response.status == OK
    assert response.content_type == "text/html; charset=utf-8"
    assert response.body == page()
    assert b'createElement("iframe")' in response.body


def test_a_new_window_lists_only_the_ster_tab(app) -> None:
    assert state(app) == {
        "tabs": [{"id": 0, "label": "ster", "url": HOME, "closable": False}],
        "active": 0,
    }


@pytest.mark.parametrize(
    "path", ["/", "/tabs", "/wrong/tabs", f"/{SECRET}x/tabs", f"/{SECRET[:-1]}/tabs"]
)
def test_a_path_without_the_secret_is_not_found(app, path) -> None:
    assert app.handle("GET", path).status == NOT_FOUND
    assert (
        app.handle("POST", path.replace("tabs", "open"), b'{"url": "http://a/"}').status
        == NOT_FOUND
    )


def test_an_unknown_route_or_method_is_not_found(app) -> None:
    assert app.handle("GET", f"/{SECRET}/nothing").status == NOT_FOUND
    assert app.handle("POST", f"/{SECRET}/tabs").status == NOT_FOUND
    assert app.handle("GET", f"/{SECRET}/open").status == NOT_FOUND


def test_a_posted_link_becomes_the_showing_tab_with_its_label(app) -> None:
    assert post(app, "open", {"url": MAP, "label": "Map"}) == NO_CONTENT

    assert state(app) == {
        "tabs": [
            {"id": 0, "label": "ster", "url": HOME, "closable": False},
            {"id": 1, "label": "Map", "url": MAP, "closable": True},
        ],
        "active": 1,
    }


def test_a_link_without_a_label_is_named_for_its_address(app) -> None:
    post(app, "open", {"url": MAP})

    assert state(app)["tabs"][1]["label"] == "127.0.0.1:8765"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"url": ""},
        {"url": 3},
        {"url": "javascript:alert(1)"},
        {"url": "file:///etc/passwd"},
        {"url": "http://"},
    ],
)
def test_only_web_addresses_can_become_tabs(app, payload) -> None:
    assert post(app, "open", payload) == BAD_REQUEST
    assert len(state(app)["tabs"]) == 1


def test_both_web_schemes_are_accepted(app) -> None:
    assert post(app, "open", {"url": "https://example.org/a"}) == NO_CONTENT
    assert post(app, "open", {"url": "http://example.org/b"}) == NO_CONTENT


@pytest.mark.parametrize("body", [b"not json", b"[1, 2]", b'"text"'])
def test_a_body_that_is_not_a_json_object_is_refused(app, body) -> None:
    assert app.handle("POST", f"/{SECRET}/open", body).status == BAD_REQUEST


def test_a_missing_body_is_an_empty_object_and_so_a_missing_url(app) -> None:
    assert app.handle("POST", f"/{SECRET}/open").status == BAD_REQUEST


def test_activating_shows_a_tab_and_an_unknown_or_non_numeric_id_is_not_found(app) -> None:
    post(app, "open", {"url": MAP})

    assert post(app, "activate", {"id": 0}) == NO_CONTENT
    assert state(app)["active"] == 0
    assert post(app, "activate", {"id": 99}) == NOT_FOUND
    assert post(app, "activate", {"id": "1"}) == NOT_FOUND
    assert post(app, "activate", {"id": True}) == NOT_FOUND
    assert post(app, "activate", {}) == NOT_FOUND
    assert state(app)["active"] == 0


def test_closing_removes_a_tab_and_the_ster_tab_stays(app) -> None:
    post(app, "open", {"url": MAP})

    assert post(app, "close", {"id": 1}) == NO_CONTENT
    assert [t["label"] for t in state(app)["tabs"]] == ["ster"]
    assert post(app, "close", {"id": 0}) == CONFLICT
    assert post(app, "close", {"id": 99}) == CONFLICT


def test_a_path_is_addressed_only_when_it_starts_with_the_secret(app) -> None:
    assert app.is_addressed(f"/{SECRET}/open") is True
    assert app.is_addressed(f"/{SECRET}/") is True
    assert app.is_addressed("/nope/open") is False
    assert app.is_addressed("/") is False


def test_a_get_carries_no_payload_whatever_its_body_is() -> None:
    assert shell._payload_of("GET", b"not json") == {}


def test_a_post_with_no_body_carries_an_empty_object() -> None:
    assert shell._payload_of("POST", b"") == {}


def test_a_post_carries_the_object_in_its_body() -> None:
    assert shell._payload_of("POST", b'{"id": 3}') == {"id": 3}


@pytest.mark.parametrize("body", [b"not json", b"[1]", b"3", b"null", b'"x"'])
def test_a_post_whose_body_is_not_an_object_carries_none(body) -> None:
    assert shell._payload_of("POST", body) is None
