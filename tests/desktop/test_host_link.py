"""``ster.host_link``: ster hands a link to the desktop window, and the window turns it into a tab."""

from __future__ import annotations

import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from ster import host_link
from ster.browser import SystemBrowser
from ster.desktop import serve
from tests.support.desktop_shell import HOME, MAP, tabs_of

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests


@pytest.fixture
def shell():
    running = serve.start(HOME)
    yield running
    running.stop()


@pytest.mark.parametrize(
    "endpoint",
    [
        None,
        "",
        "https://127.0.0.1:1/open",
        "http://example.org/open",
        "ftp://127.0.0.1/open",
        "127.0.0.1:1/open",
    ],
)
def test_only_a_local_http_address_makes_an_opener(endpoint) -> None:
    assert host_link.from_endpoint(endpoint) is None


@pytest.mark.parametrize("endpoint", ["http://127.0.0.1:9/open", "http://localhost:9/open"])
def test_a_local_http_address_makes_an_opener(endpoint) -> None:
    assert isinstance(host_link.from_endpoint(endpoint), host_link.HostLink)


def test_a_link_posted_to_the_window_becomes_its_tab(shell) -> None:
    opener = host_link.from_endpoint(shell.open_url)

    assert opener is not None
    assert opener.open(MAP, "Map") is True
    assert tabs_of(shell) == [("ster", HOME), ("Map", MAP)]


def test_a_window_that_refuses_the_link_means_it_was_not_shown(shell) -> None:
    opener = host_link.from_endpoint(shell.open_url)

    assert opener is not None
    assert opener.open("javascript:alert(1)") is False
    assert tabs_of(shell) == [("ster", HOME)]


def test_a_wrong_secret_means_the_link_was_not_shown(shell) -> None:
    secret = shell.page_url.split("/")[3]
    opener = host_link.HostLink(shell.open_url.replace(secret, "nope"))

    assert opener.open(MAP, "Map") is False
    assert tabs_of(shell) == [("ster", HOME)]


def test_a_window_that_is_gone_means_the_link_was_not_shown(shell) -> None:
    opener = host_link.from_endpoint(shell.open_url)
    shell.stop()

    assert opener is not None
    assert opener.open(MAP, "Map") is False


def test_the_system_browser_and_the_window_answer_the_same_question(shell, monkeypatch) -> None:
    """The port's contract: a bool, whether or not a label comes with the link."""
    monkeypatch.setattr("webbrowser.open", lambda _url: True)
    window = host_link.from_endpoint(shell.open_url)

    assert window is not None
    for opener in (SystemBrowser(), window):
        assert opener.open(MAP) is True
        assert opener.open(MAP, "Map") is True


def _recording_server() -> tuple[HTTPServer, list[tuple[str, str | None, bytes]]]:
    seen: list[tuple[str, str | None, bytes]] = []

    class Recording(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802, V105  # http.server dispatches on the name
            length = int(self.headers["Content-Length"])
            seen.append((self.command, self.headers["Content-Type"], self.rfile.read(length)))
            self.send_response(204)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002, V105  # http.server calls it
            return

    server = HTTPServer(("127.0.0.1", 0), Recording)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen


def test_the_link_is_posted_as_a_json_object_with_its_label() -> None:
    server, seen = _recording_server()
    try:
        opener = host_link.from_endpoint(f"http://127.0.0.1:{server.server_address[1]}/open")
        assert opener is not None
        assert opener.open("http://127.0.0.1:1/é", "Carte") is True
    finally:
        server.shutdown()
        server.server_close()

    assert [(m, t, json.loads(b)) for m, t, b in seen] == [
        ("POST", "application/json", {"url": "http://127.0.0.1:1/é", "label": "Carte"})
    ]


def test_a_window_that_does_not_answer_in_time_is_given_up_on(monkeypatch) -> None:
    waited: list[object] = []

    def fake_urlopen(request, timeout=None):
        waited.append(timeout)
        raise TimeoutError

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    assert host_link.HostLink("http://127.0.0.1:1/open").open(MAP) is False
    assert waited == [host_link.TIMEOUT_S]


def test_a_window_says_the_view_went_to_a_tab_and_leaves_its_address_out() -> None:
    opener = host_link.HostLink("http://127.0.0.1:1/secret/open")

    assert opener.opened("Map", "http://127.0.0.1:2/map") == "Map opened in a tab"


def test_a_window_that_could_not_show_a_view_says_so_in_its_own_words() -> None:
    assert (
        host_link.HostLink("http://127.0.0.1:1/x").refused("the map")
        == "Couldn't open the map in a tab."
    )
