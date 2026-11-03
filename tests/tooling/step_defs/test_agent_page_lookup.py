"""Step definitions for agent_page_lookup.feature."""

from __future__ import annotations

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from agent_app import launcher
from pytest_bdd import given, scenarios, then, when

scenarios("../../features/server/agent_page_lookup.feature")


@pytest.fixture
def ctx(tmp_path: Path) -> dict:
    return {"project": tmp_path, "closers": []}


def _held_pair() -> tuple[socket.socket, socket.socket]:
    """Two sockets bound to neighbouring ports, kept bound so that nobody else can take either.

    Probing for free ports and closing the probes leaves a gap in which a parallel test can bind one.
    """
    while True:
        second = socket.socket()
        second.bind(("127.0.0.1", 0))
        first = socket.socket()
        try:
            first.bind(("127.0.0.1", second.getsockname()[1] - 1))
        except OSError:
            first.close()
            second.close()
            continue
        return first, second


def test_the_two_ports_of_a_pair_are_neighbours_and_stay_taken() -> None:
    first, second = _held_pair()
    with first, second:
        port = first.getsockname()[1]
        assert second.getsockname()[1] == port + 1
        with socket.socket() as stranger, pytest.raises(OSError):
            stranger.bind(("127.0.0.1", port))


@given("a program on the first port that answers with something that is not HTTP")  # noqa: V103
def given_garbage(ctx):
    listener, ctx["next"] = _held_pair()
    ctx["first"] = listener.getsockname()[1]
    listener.listen()
    ctx["closers"].append(listener.close)

    def answer() -> None:
        conn, _ = listener.accept()
        conn.recv(1024)
        conn.sendall(b"GET /api/status HTTP/1.1\r\n\r\n")
        conn.close()

    threading.Thread(target=answer, daemon=True).start()


@given("the agent page for the project on the next port")  # noqa: V103
def given_page(ctx):
    root = str(ctx["project"])

    class Page(BaseHTTPRequestHandler):
        def log_message(self, *args):  # noqa: V105
            pass

        def do_GET(self):  # noqa: V105
            body = json.dumps({"root": root, "ster": True, "ster_port": 8765}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", ctx["first"] + 1), Page, bind_and_activate=False)
    server.socket.close()
    server.socket = ctx["next"]  # already bound, so no one took the port since the pair was made
    server.server_activate()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    ctx["closers"].append(server.shutdown)
    ctx["closers"].append(server.server_close)


@when("ster looks for the agent page")  # noqa: V103
def when_look(ctx):
    ports = range(ctx["first"], ctx["first"] + 2)
    try:
        ctx["found"] = launcher.find_page(ctx["project"], ports=ports)
    finally:
        for close in ctx["closers"]:
            close()


@then("it finds the page on the next port")  # noqa: V103
def then_found(ctx):
    assert ctx["found"] == f"http://127.0.0.1:{ctx['first'] + 1}"
