"""Puts a :class:`ster.desktop.shell.ShellApp` on a local port: the one place the desktop touches ``http.server``."""

from __future__ import annotations

import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .shell import BAD_REQUEST, NOT_FOUND, Response, ShellApp
from .tabs import Tabs

HOST = "127.0.0.1"  # NOSONAR - the window listens on the loopback address only
SCHEME = "http"  # NOSONAR - loopback only; nothing leaves the machine
SECRET_BYTES = 16
MAX_BODY_BYTES = 64 * 1024  # a link and its label; anything larger is not one


@dataclass(frozen=True)
class RunningShell:
    """A shell being served: where its page is, where ster posts links, and how to stop it."""

    page_url: str
    open_url: str
    stop: Callable[[], None]


def _length_of(header: str | None) -> int | None:
    """The body length a request declares (none declared means none sent); None when it is not usable."""
    if header is None:
        return 0
    if not (header.isascii() and header.isdigit()):
        return None
    length = int(header)
    return length if length <= MAX_BODY_BYTES else None


def _handler_for(app: ShellApp) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def _answer(self) -> None:
            self._send(self._response())

        def _response(self) -> Response:
            if not app.is_addressed(self.path):
                return Response(
                    NOT_FOUND
                )  # nothing is read from a caller that does not know the secret
            length = _length_of(self.headers.get("Content-Length"))
            if length is None:
                return Response(BAD_REQUEST)
            return app.handle(self.command, self.path, self.rfile.read(length))

        def _send(self, response: Response) -> None:
            self.send_response(response.status)
            self.send_header("Content-Type", response.content_type)
            self.send_header("Content-Length", str(len(response.body)))
            self.end_headers()
            self.wfile.write(response.body)

        do_GET = do_POST = _answer  # noqa: N815, V107  # the names http.server dispatches on

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002, V105  # http.server calls it; silent
            return

    return Handler


def start(home_url: str) -> RunningShell:
    """Serve a window whose first tab shows *home_url*, on a free port."""
    secret = secrets.token_urlsafe(SECRET_BYTES)
    app = ShellApp(Tabs(home_url), secret)
    server = ThreadingHTTPServer((HOST, 0), _handler_for(app))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def stop() -> None:
        server.shutdown()
        server.server_close()

    base = f"{SCHEME}://{HOST}:{server.server_address[1]}/{secret}/"
    return RunningShell(page_url=base, open_url=base + "open", stop=stop)
