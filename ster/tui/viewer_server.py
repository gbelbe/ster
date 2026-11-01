"""The viewer server the TUI talks to, behind the :class:`~ster.core.ports.ViewerServer` port.

The TUI depends on the port only. The composition root installs the real server with
:func:`install`; until then :func:`current` answers with a server that is not there, so a front-end
started without one (a test, an embedding) degrades to "no server" instead of failing.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..core.ports import PORT_FREE, PortClaim, PortHolder, ViewerServer
from ..server_settings import configured_server


class NoViewerServer:
    """A server that is not there: nothing runs, nothing is served, a push goes nowhere."""

    def address(self) -> tuple[str, int]:  # noqa: V105  # the port's method; the TUI asks it
        return configured_server()

    def bound_port(self) -> int | None:
        return None

    def is_running(self) -> bool:
        return False

    def is_serving(self) -> bool:
        return False

    # What a server that is not there is asked is ignored whole, so these take *anything* the port
    # allows rather than naming parameters they would never read.
    def start_background(self, *_args: Any, **_options: Any) -> bool:
        return False

    def holder(self) -> PortHolder | None:
        return None

    def release(self, *_args: Any) -> bool:
        return False

    def ensure_running(self, *_args: Any) -> str:
        return "ster's server is not available here."

    def open_graph(self, *_args: Any, **_options: Any) -> str:
        raise RuntimeError("ster's server is not available here.")

    def claim(self, *_args: Any, **_options: Any) -> PortClaim:
        return PortClaim(PORT_FREE)

    def page_renderer(self, *_args: Any) -> Callable[..., str]:
        return lambda *_a, **_k: ""

    def push_taxonomy(self, *_args: Any) -> None:
        return None

    def publish_working_file(self, *_args: Any) -> None:
        return None


_installed: ViewerServer | None = None


def install(server: ViewerServer | None) -> None:  # noqa: V103  # the composition root calls it
    """Make *server* the one the TUI uses; None goes back to having none."""
    global _installed  # noqa: PLW0603
    _installed = server


def current() -> ViewerServer:
    """The installed server, or one that is not there."""
    return _installed if _installed is not None else NoViewerServer()
