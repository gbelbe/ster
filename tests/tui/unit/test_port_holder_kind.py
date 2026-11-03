"""ster closes what is its to close, and leaves the rest alone.

Pressing `g` reclaims the live-server port by sending SIGTERM to whatever holds
it. The only guard was against our *own* PID, so a second ster session opened in
another terminal would kill the first one — mid-render, with mouse tracking
still on, which fills that terminal with escape sequences like `35;80;20`. The
person who lost their session is not the one who gets the message.

`_server.py` already documented that symptom, as the reason for the self-PID
guard. The guard was simply too narrow.

An unrelated process on the configured port was worse: ster would SIGTERM
someone else's server without ever asking what it was.
"""

from __future__ import annotations

import pytest

from ster.core.ports import HOLDER_EDITOR, HOLDER_FOREIGN, HOLDER_SERVER, PortHolder
from ster.viz_vowl import EDITOR, FOREIGN, SERVER, holder_kind

PID = 4242
COMMAND = "uv run ster serve onto.ttl"
WHY = "port 8765 is held by that process, so ster's server could not start."
TARGET = "https://example.org/onto#Thing"


@pytest.mark.parametrize(
    "command",
    [
        "uv run --project /repo ster serve onto.ttl --port 8899",
        "/repo/.venv/bin/python /repo/.venv/bin/ster serve onto.ttl",
        "ster serve a.ttl -x b.ttl",
    ],
)
def test_a_serve_is_a_view_and_may_be_replaced(command):
    assert holder_kind(command) == SERVER


@pytest.mark.parametrize(
    "command",
    ["/Users/me/.local/bin/ster", "ster onto.ttl", "/repo/.venv/bin/ster ontology/x.ttl"],
)
def test_an_interactive_session_is_someone_working(command):
    assert holder_kind(command) == EDITOR


@pytest.mark.parametrize(
    "command",
    [
        "/usr/bin/python3 -m http.server 8765",
        "node raster-tool.js",
        "/opt/homebrew/bin/postgres -D /data",
        "semanticdiff a.ttl b.ttl",
    ],
)
def test_anything_else_was_never_ours_to_kill(command):
    assert holder_kind(command) == FOREIGN


def test_a_word_merely_containing_ster_is_not_ster():
    """`raster`, `semanticdiff-ster` and friends: the match needs a path
    separator, whitespace, or the start of the line in front of it."""
    assert holder_kind("node raster-tool.js") == FOREIGN
    assert holder_kind("/usr/bin/booster --port 8765") == FOREIGN


class _Host:
    """Just enough of the app for the reclaim: what it said and what it opened."""

    def __init__(self) -> None:
        self.notices: list[str] = []
        self.opened: list[str | None] = []

    def notify(self, message: str, **_options) -> None:
        self.notices.append(message)

    def _open_graph_now(self, target: str | None) -> None:
        self.opened.append(target)


class _Server:
    """A viewer server that frees the port when it is asked to, and remembers it was."""

    def __init__(self, frees: bool) -> None:
        self.frees = frees
        self.released: list[PortHolder] = []

    def release(self, holder: PortHolder) -> bool:
        self.released.append(holder)
        return self.frees


def _reclaim(monkeypatch, holder: PortHolder, *, frees: bool = True) -> tuple[_Host, _Server]:
    from ster.tui import viewer_server
    from ster.tui.app import _graph

    server, host = _Server(frees), _Host()
    monkeypatch.setattr(viewer_server, "current", lambda: server)
    _graph._GraphMixin._reclaim_port_and_open(host, holder, TARGET)  # type: ignore[arg-type]
    return host, server


@pytest.mark.parametrize("kind", [HOLDER_EDITOR, HOLDER_FOREIGN])
def test_the_reclaim_leaves_anything_that_is_not_a_server_running(monkeypatch, kind):
    """The behavioural half: anything that is not a `ster serve` is left running,
    and the graph reports that it could not open rather than touching a process
    that was never ster's to close."""
    host, server = _reclaim(monkeypatch, PortHolder(PID, COMMAND, kind, WHY))

    assert server.released == []
    assert host.opened == []
    assert host.notices == [f"Couldn't open the graph: {WHY}"]


def test_the_reclaim_closes_a_server_and_opens_the_graph(monkeypatch):
    holder = PortHolder(PID, COMMAND, HOLDER_SERVER, WHY)

    host, server = _reclaim(monkeypatch, holder)

    assert server.released == [holder]
    assert host.opened == [TARGET]
    assert host.notices == [f"Closed the previous graph window (PID {PID})."]


def test_a_server_that_will_not_close_keeps_the_graph_closed_and_says_so(monkeypatch):
    host, _server = _reclaim(monkeypatch, PortHolder(PID, COMMAND, HOLDER_SERVER, WHY), frees=False)

    assert host.opened == []
    assert host.notices == [
        f"Couldn't close the previous graph process (PID {PID}) — the graph can't open until that port is free."
    ]
