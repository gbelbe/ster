"""A SPARQL endpoint backed by a real Oxigraph store: the engine answers, not a canned reply.

``pyoxigraph`` is the Oxigraph engine as a library. This wraps it in the SPARQL 1.1 protocol (a query by POST, a
form or a ``application/sparql-query`` body, or by GET) on a free local port, the way an Oxigraph server answers,
so the code that talks to a live endpoint is tested against a real store's semantics. It is not the Oxigraph
server binary: a nightly run against that container (or GraphDB, Fuseki) checks the transport details this shim
cannot, such as its own authentication and content negotiation.
"""

from __future__ import annotations

import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler

import pyoxigraph as ox

from tests.support.fake_endpoint import QuietThreadingServer

CONTENT_LENGTH = "Content-Length"
RESULTS_JSON = "application/sparql-results+json"
TURTLE = "text/turtle"
PLAIN = "text/plain"
OK = 200
BAD_REQUEST = 400
QUERY_BODY = "application/sparql-query"


def _answer(store: ox.Store, query: str) -> tuple[int, str, bytes]:
    """The status, content type and body the endpoint gives for *query*."""
    try:
        result = store.query(query)
    except (SyntaxError, ValueError) as exc:
        return BAD_REQUEST, PLAIN, str(exc).encode()
    if isinstance(result, ox.QueryTriples):
        return OK, TURTLE, result.serialize(format=ox.RdfFormat.TURTLE) or b""
    return OK, RESULTS_JSON, result.serialize(format=ox.QueryResultsFormat.JSON) or b""


class OxigraphEndpoint:
    """An endpoint over a store loaded with *turtle*; ``queries`` keeps every query text it was sent."""

    def __init__(self, turtle: str) -> None:
        self.store = ox.Store()
        self.store.load(turtle.encode(), format=ox.RdfFormat.TURTLE)
        self.queries: list[str] = []
        endpoint = self

        class Handler(BaseHTTPRequestHandler):
            def _reply(self, query: str) -> None:  # noqa: V105
                endpoint.queries.append(query)
                status, content_type, body = _answer(endpoint.store, query)
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header(CONTENT_LENGTH, str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:  # noqa: V105
                raw = self.rfile.read(int(self.headers.get(CONTENT_LENGTH, 0))).decode()
                if self.headers.get("Content-Type", "").startswith(QUERY_BODY):
                    self._reply(raw)
                else:
                    self._reply(urllib.parse.parse_qs(raw).get("query", [""])[0])

            def do_GET(self) -> None:  # noqa: V105
                params = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                self._reply(params.get("query", [""])[0])

            def log_message(self, *_args) -> None:  # noqa: V105
                pass

        self.server = QuietThreadingServer(("127.0.0.1", 0), Handler)
        self.url = f"{'http'}://127.0.0.1:{self.server.server_port}/sparql"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
