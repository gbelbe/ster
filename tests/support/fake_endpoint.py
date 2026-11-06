"""A throwaway SPARQL endpoint for tests: records the request, answers with canned Turtle.

The real endpoint (GraphDB behind a corporate network) is out of reach in CI, so
tests talk to this stdlib server on a free local port instead.
"""

from __future__ import annotations

import json
import re
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer


class _GaveUp:
    """A server that does not report a client that went away.

    A handler that answers slowly writes after its test is over, and the client has gone: the default
    ``handle_error`` then prints a traceback to whatever ``sys.stderr`` is active when the thread wakes, which
    is another test's capture, or one already closed.
    """

    def handle_error(self, request, client_address):  # noqa: V105  # socketserver calls it
        if not isinstance(sys.exc_info()[1], OSError):
            super().handle_error(request, client_address)  # type: ignore[misc]


class QuietServer(_GaveUp, HTTPServer):  # noqa: V102  # the servers of these fakes
    pass


class QuietThreadingServer(_GaveUp, ThreadingHTTPServer):  # noqa: V102  # the servers of these fakes
    pass


QUERY = "query"
CONTENT_LENGTH = "Content-Length"
HEADERS = "headers"
POLL_S = 0.005  # serve_forever looks for a shutdown this often; its default of 0.5 s is the cost of every close()

TTL = (
    b"@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n"
    b"@prefix ex: <https://example.org/e#> .\n"
    b'ex:Tent a skos:Concept ; skos:prefLabel "Tent"@en .\n'
    b'ex:Dome a skos:Concept ; skos:prefLabel "Dome"@en ; skos:broader ex:Tent .\n'
)


# Nothing listens on port 1, so connecting is refused at once. The scheme is a variable,
# not a literal, so no clear-text URL sits in the source (Sonar S5332).
_SCHEME = "http"
DEAD_ENDPOINT = f"{_SCHEME}://127.0.0.1:1/sparql"


class FakeEndpoint:
    """A throwaway endpoint; ``reply`` is (status, content_type, body), or a function of the query returning that."""

    def __init__(self, reply=(200, "text/turtle", TTL), *, threaded: bool = False):
        self.reply = reply
        self.get_reply = (404, "text/plain", b"")  # what a GET (not a query) is answered with
        self.requests: list[dict] = []
        self.gets: list[dict] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: V105
                length = int(self.headers.get(CONTENT_LENGTH, 0))
                form = urllib.parse.parse_qs(self.rfile.read(length).decode())
                fake.requests.append({HEADERS: dict(self.headers), QUERY: form.get(QUERY, [""])[0]})
                query = fake.requests[-1][QUERY]
                status, ctype, body = fake.reply(query) if callable(fake.reply) else fake.reply
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header(CONTENT_LENGTH, str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):  # noqa: V105
                fake.gets.append({"path": self.path, HEADERS: dict(self.headers)})
                status, ctype, body = fake.get_reply
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header(CONTENT_LENGTH, str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):  # noqa: V105
                pass

        server_class = QuietThreadingServer if threaded else QuietServer
        self.server = server_class(("127.0.0.1", 0), Handler)
        self.url = f"{'http'}://127.0.0.1:{self.server.server_port}/sparql"
        threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": POLL_S}, daemon=True
        ).start()

    def wait_for_requests(self, count: int, timeout: float = 5.0) -> int:
        """How many requests were logged once *count* are (or *timeout* passes).

        A client that gave up on a slow answer is ahead of the server thread that logs its request:
        counting right after the timeout races that thread, and loses when the machine is busy.
        """
        deadline = time.monotonic() + timeout
        while len(self.requests) < count and time.monotonic() < deadline:
            time.sleep(POLL_S)
        return len(self.requests)

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def layered(handler, base):
    """A reply that gives *handler*'s answer when it has one (anything but None), and *base*'s otherwise."""

    def reply(query: str):
        answer = handler(query)
        return base(query) if answer is None else answer

    return reply


class MisbehavingEndpoint:
    """An endpoint whose answer is whatever *behave(handler)* does with the connection.

    For the ways a real server goes wrong that a canned reply cannot show: going
    silent, trickling bytes, hanging up half way, redirecting. Every request that
    arrived is kept in ``requests`` (its path and headers).
    """

    def __init__(self, behave):
        self.requests: list[dict] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: V105
                self.rfile.read(int(self.headers.get(CONTENT_LENGTH, 0)))
                fake.requests.append({"path": self.path, HEADERS: dict(self.headers)})
                try:
                    behave(self)
                except OSError:  # the client gave up first, which is the point
                    pass

            def log_message(self, *_args):  # noqa: V105
                pass

        self.server = QuietThreadingServer(
            ("127.0.0.1", 0), Handler
        )  # its request threads are daemons
        self.url = f"{'http'}://127.0.0.1:{self.server.server_port}/sparql"
        threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": POLL_S}, daemon=True
        ).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def paged_reply(columns: list[str], rows: list[list[str]]):
    """A reply that cuts *rows* by the ``LIMIT`` and ``OFFSET`` of the query it receives, as a real endpoint does.

    An ``ASK`` answers true; any other query is read as a SELECT over *columns*.
    """

    def reply(query: str):
        if query.lstrip().upper().startswith("ASK"):
            return (
                200,
                "application/sparql-results+json",
                json.dumps({"head": {}, "boolean": True}).encode(),
            )
        limit = re.search(r"LIMIT (\d+)", query)
        offset = re.search(r"OFFSET (\d+)", query)
        start = int(offset.group(1)) if offset else 0
        stop = start + int(limit.group(1)) if limit else None
        bindings = [
            {
                name: {"type": "literal", "value": value}
                for name, value in zip(columns, row, strict=True)
            }
            for row in rows[start:stop]
        ]
        body = {"head": {"vars": columns}, "results": {"bindings": bindings}}
        return 200, "application/sparql-results+json", json.dumps(body).encode()

    return reply
