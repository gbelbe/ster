"""The page host: where a viz tool mounts its pages and its assets, over FastAPI.

A tool gives paths relative to its own prefix, ``/views/<name>``, so two tools cannot take each other's routes
and a tool never imports the framework (see :class:`ster.viz_tool.PageHost`).
"""

from __future__ import annotations

import html
import re
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from ..viz_registry import VizRegistry
from ..viz_tool import PageHandler, PageRequest

VIEWS_PREFIX = "/views"
ASSETS_PATH = "/assets"
_EMBED_VALUES = frozenset({"1", "true", "yes"})
# A tool's page carries its own app layer: a cached copy would keep serving yesterday's after an update.
_NO_CACHE = {"Cache-Control": "no-cache, no-store, must-revalidate"}
_HEAD = re.compile(r"<head[^>]*>", re.IGNORECASE)
API_META_NAME = "ster-api-token"


def with_token(page: str, token: str) -> str:
    """*page* carrying the API token in a ``<meta name="ster-api-token">`` tag, for the page's own calls.

    A tool knows nothing of authentication: the host that serves its page hands it the token it may call the read
    API with, the way the map page is primed. Inserted right after ``<head>``, or at the top when there is none.
    """
    meta = f'<meta name="{API_META_NAME}" content="{html.escape(token, quote=True)}">'
    found = _HEAD.search(page)
    if found is None:
        return meta + page
    return page[: found.end()] + meta + page[found.end() :]


class FastApiPageHost:
    """A :class:`~ster.viz_tool.PageHost` over a FastAPI app, for one tool."""

    def __init__(self, app: FastAPI, name: str, token: str) -> None:
        self._app = app
        self._token = token
        self._prefix = f"{VIEWS_PREFIX}/{name}"
        self._name = name

    def page(self, path: str, handler: PageHandler) -> None:
        """Serve the HTML *handler* returns at ``/views/<name><path>`` (``/`` also answers without the slash)."""

        def view(request: Request) -> HTMLResponse:
            query = dict(request.query_params)
            embed = query.get("embed", "").lower() in _EMBED_VALUES
            page = with_token(handler(PageRequest(query, embed)), self._token)
            return HTMLResponse(page, headers=_NO_CACHE)

        route = self._prefix + path
        self._app.get(route, response_class=HTMLResponse, include_in_schema=False)(view)
        if path == "/":
            self._app.get(self._prefix, response_class=HTMLResponse, include_in_schema=False)(view)

    def assets(self, directory: Path) -> None:
        """Serve the files of *directory* at ``/views/<name>/assets``."""
        self._app.mount(
            self._prefix + ASSETS_PATH,
            StaticFiles(directory=directory),
            name=f"{self._name}-assets",
        )


def mount_views(app: FastAPI, registry: VizRegistry, token: str) -> None:
    """Let every enabled tool of *registry* mount its pages and assets on *app*; its pages carry *token*."""
    for tool in registry.tools:
        tool.mount(FastApiPageHost(app, tool.descriptor.name, token))
