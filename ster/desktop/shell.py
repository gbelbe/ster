"""The desktop window's page and the requests it answers: which tabs exist, and how a link becomes one.

:class:`ShellApp` is the request handler without a socket: ``handle(method, path, body)`` answers a
:class:`Response`, so every route is a plain test. :mod:`ster.desktop.serve` puts it on a local port.

Every route lives under ``/<secret>/``. The address is handed only to the pages and processes the launcher starts,
so a web page open in the person's browser cannot guess it and add a tab to the window.
"""

from __future__ import annotations

import hmac
import json
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from .tabs import Tabs

OK, NO_CONTENT, BAD_REQUEST, NOT_FOUND, CONFLICT = 200, 204, 400, 404, 409
HTML, JSON = "text/html; charset=utf-8", "application/json"
WEB_SCHEMES = ("http", "https")


@dataclass(frozen=True)
class Response:
    status: int
    content_type: str = JSON
    body: bytes = b""


_NOT_FOUND = Response(NOT_FOUND)
_NO_CONTENT = Response(NO_CONTENT)
_BAD_REQUEST = Response(BAD_REQUEST)


def page() -> bytes:
    """The window's page (UTF-8 HTML): a tab bar and one frame per tab."""
    return (Path(__file__).parent / "assets" / "shell.html").read_bytes()


def _is_web_address(url: object) -> bool:
    if not isinstance(url, str):
        return False
    parts = urlsplit(url)
    return parts.scheme in WEB_SCHEMES and bool(parts.netloc)


class ShellApp:
    """Answers the page's requests and the links ster posts, over one :class:`Tabs`."""

    def __init__(self, tabs: Tabs, secret: str) -> None:
        self._tabs = tabs
        self._secret = secret
        self._lock = threading.Lock()
        self._routes: dict[tuple[str, str], Callable[[dict], Response]] = {
            ("GET", ""): lambda _payload: Response(OK, HTML, page()),
            ("GET", "tabs"): lambda _payload: self._state(),
            ("POST", "open"): self._open,
            ("POST", "activate"): self._activate,
            ("POST", "close"): self._close,
        }

    def is_addressed(self, path: str) -> bool:
        """Whether *path* starts with the secret: a request that does not is not worth reading the body of."""
        return self._route_of(path) is not None

    def handle(self, method: str, path: str, body: bytes = b"") -> Response:
        """The answer to one request; a path without the secret is a plain not-found."""
        route = self._route_of(path)
        action = None if route is None else self._routes.get((method, route))
        if action is None:
            return _NOT_FOUND
        payload = _payload_of(method, body)
        if payload is None:
            return _BAD_REQUEST
        with self._lock:
            return action(payload)

    def _route_of(self, path: str) -> str | None:
        """What follows ``/<secret>/`` in *path*, or None when *path* does not start with it."""
        prefix, _, rest = path.lstrip("/").partition("/")
        if not hmac.compare_digest(prefix.encode(), self._secret.encode()):
            return None
        return rest

    def _state(self) -> Response:
        tabs = [
            {"id": t.id, "label": t.label, "url": t.url, "closable": t.closable}
            for t in self._tabs.tabs
        ]
        body = {"tabs": tabs, "active": self._tabs.active.id}
        return Response(OK, JSON, json.dumps(body).encode())

    def _open(self, payload: dict) -> Response:
        url = payload.get("url")
        if not _is_web_address(url):
            return _BAD_REQUEST
        self._tabs.open(str(url), str(payload.get("label") or ""))
        return _NO_CONTENT

    def _activate(self, payload: dict) -> Response:
        tab_id = _id_of(payload)
        return _NO_CONTENT if tab_id is not None and self._tabs.activate(tab_id) else _NOT_FOUND

    def _close(self, payload: dict) -> Response:
        tab_id = _id_of(payload)
        return (
            _NO_CONTENT if tab_id is not None and self._tabs.close(tab_id) else Response(CONFLICT)
        )


def _payload_of(method: str, body: bytes) -> dict | None:
    """The JSON object a POST carries (an empty body is an empty object); None when it is not one."""
    if method == "GET":
        return {}
    try:
        payload = json.loads(body or b"{}")
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def _id_of(payload: dict) -> int | None:
    tab_id = payload.get("id")
    return tab_id if isinstance(tab_id, int) and not isinstance(tab_id, bool) else None
