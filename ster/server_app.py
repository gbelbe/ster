"""The web app the server runs, behind a seam: ``ster.api_server`` starts it and imports none of it.

The server's lifecycle (token, file watcher, uvicorn, the port) is one thing; the app it serves
(``ster.api``: routes, the viz tools, the MCP endpoint) is another. Importing the app from the
lifecycle tied every module that starts a server to the whole web layer. The composition root
installs a loader with :func:`install`; :func:`current` runs it, and answers None where the web
extras are missing or nothing was installed, so a server started without an app degrades to
"not available" instead of failing.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ServerApp:
    """What the server needs of the app: how to build it, and how to make its change broadcaster."""

    create_app: Callable[..., Any]
    broadcaster: Callable[[], Any]


_loader: Callable[[], ServerApp] | None = None


def install(loader: Callable[[], ServerApp]) -> None:
    """Choose where the app comes from. *loader* imports it only when the server is started."""
    global _loader  # noqa: PLW0603  # the port is installed once, at start-up
    _loader = loader


def current() -> ServerApp | None:
    """The installed app, or None when nothing was installed or its dependencies are missing."""
    if _loader is None:
        return None
    try:
        return _loader()
    except ImportError:
        return None
