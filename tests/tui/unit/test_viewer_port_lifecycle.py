"""Asking about the port, resolving it and opening the graph go through the viewer server, in the port's terms."""

from __future__ import annotations

from pathlib import Path

import pytest

import ster.viz_vowl as vowl
from ster.core.ports import HOLDER_EDITOR, HOLDER_SERVER, PortHolder
from ster.tui.viewer_server import NoViewerServer
from ster.viewer_server import ApiServerViewer

PORT = 8765
PID = 4242
COMMAND = "uv run ster serve onto.ttl"
FILE = Path("zoo.ttl")
ROOT = "https://example.org/zoo#Animal"
URL = "http://127.0.0.1:8765/"
WHY = "port 8765 is held by that process"
NO_SERVER = "ster's server is not available here."
HOLDER_KIND = "holder_kind"
HOLDER_MESSAGE = "holder_message"
PORT_HOLDER = "port_holder"


class _Viewer(ApiServerViewer):
    def address(self) -> tuple[str, int]:
        return ("http://127.0.0.1", PORT)


def test_a_holder_is_named_by_who_it_is_and_what_to_tell_the_reader(monkeypatch) -> None:
    monkeypatch.setattr(vowl, PORT_HOLDER, lambda port=None, **_o: (PID, COMMAND))
    monkeypatch.setattr(vowl, HOLDER_KIND, lambda command: HOLDER_SERVER)
    monkeypatch.setattr(vowl, HOLDER_MESSAGE, lambda pid, command, port: f"{WHY} ({pid}, {port})")

    assert _Viewer().holder() == PortHolder(PID, COMMAND, HOLDER_SERVER, f"{WHY} ({PID}, {PORT})")


def test_a_port_nothing_holds_has_no_holder(monkeypatch) -> None:
    monkeypatch.setattr(vowl, PORT_HOLDER, lambda **_o: None)

    assert _Viewer().holder() is None


def test_the_holder_is_looked_up_on_the_port_the_viewer_listens_on(monkeypatch) -> None:
    seen: dict = {}
    monkeypatch.setattr(vowl, PORT_HOLDER, lambda **options: seen.update(options))

    _Viewer().holder()

    assert seen == {"port": PORT}


@pytest.mark.parametrize("frees", [True, False])
def test_releasing_a_holder_closes_its_process_and_says_whether_the_port_freed(
    monkeypatch, frees
) -> None:
    closed: list[int] = []
    monkeypatch.setattr(vowl, "free_port", lambda pid: closed.append(pid) or frees)

    assert _Viewer().release(PortHolder(PID, COMMAND, HOLDER_EDITOR, WHY)) is frees
    assert closed == [PID]


def test_a_server_that_comes_up_leaves_no_reason(monkeypatch) -> None:
    monkeypatch.setattr(vowl, "ensure_live_server", lambda *_a, **_k: None)

    assert _Viewer().ensure_running("TAX", FILE) == ""


def test_a_server_that_cannot_be_had_gives_its_reason(monkeypatch) -> None:
    def refuse(*_args, **_options):
        raise RuntimeError(WHY)

    monkeypatch.setattr(vowl, "ensure_live_server", refuse)

    assert _Viewer().ensure_running("TAX", FILE) == WHY


def test_the_graph_opens_whole_when_no_focus_is_given(monkeypatch) -> None:
    monkeypatch.setattr(vowl, "open_in_browser", lambda tax, path: (tax, path, URL))

    assert _Viewer().open_graph("TAX", FILE) == ("TAX", FILE, URL)


def test_the_graph_opens_on_the_focus_when_one_is_given(monkeypatch) -> None:
    monkeypatch.setattr(vowl, "open_focused_in_browser", lambda tax, root, path: (tax, root, path))

    assert _Viewer().open_graph("TAX", FILE, ROOT) == ("TAX", ROOT, FILE)


def test_a_server_that_is_not_there_has_no_holder_nothing_to_release_and_no_page() -> None:
    server = NoViewerServer()

    assert server.holder() is None
    assert server.release(PortHolder(PID, COMMAND, HOLDER_EDITOR, WHY)) is False
    assert server.ensure_running("TAX", FILE) == NO_SERVER
    with pytest.raises(RuntimeError, match="not available"):
        server.open_graph("TAX", FILE, ROOT)
