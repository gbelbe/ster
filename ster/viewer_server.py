"""The uvicorn-backed :class:`~ster.core.ports.ViewerServer`: ster's own local server.

A thin delegate to :mod:`ster.api_server`. It looks each function up when it is called, so the
server module stays the one place the running state lives. Installed by the composition root
(the CLI), never imported by a front-end.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import api_server
from .core.ports import PortClaim, PortHolder


class ApiServerViewer:
    def address(self) -> tuple[str, int]:  # noqa: V105  # the port's method; the TUI asks it
        return api_server.load_server_config()

    def bound_port(self) -> int | None:
        return api_server.bound_port()

    def is_running(self) -> bool:
        return api_server.is_running()

    def is_serving(self) -> bool:
        return api_server.is_serving()

    def start_background(
        self, taxonomy: Any, file_path: Path | None = None, **options: Any
    ) -> bool:
        """Pass the caller's options through as given: what it did not ask for is not added."""
        return api_server.start_background(taxonomy, file_path, **options)

    def holder(self) -> PortHolder | None:
        """Who holds the configured port, named for the reader; None when nothing nameable does."""
        from . import viz_vowl  # noqa: PLC0415

        port = self.address()[1]
        found = viz_vowl.port_holder(port=port)
        if found is None:
            return None
        pid, command = found
        return PortHolder(
            pid, command, viz_vowl.holder_kind(command), viz_vowl.holder_message(pid, command, port)
        )

    def release(self, holder: PortHolder) -> bool:
        from . import viz_vowl  # noqa: PLC0415

        return viz_vowl.free_port(holder.pid)

    def ensure_running(self, taxonomy: Any, file_path: Path | None) -> str:
        """The reason no server can be had, or "" once one is up."""
        from . import viz_vowl  # noqa: PLC0415

        try:
            viz_vowl.ensure_live_server(taxonomy, file_path)
        except RuntimeError as exc:
            return str(exc)
        return ""

    def open_graph(self, taxonomy: Any, file_path: Path | None, focus: str | None = None) -> str:
        from . import viz_vowl  # noqa: PLC0415

        if focus is not None:
            return viz_vowl.open_focused_in_browser(taxonomy, focus, file_path)
        return viz_vowl.open_in_browser(taxonomy, file_path)

    def claim(
        self, file_path: Path | None, confirm: Callable[[str], bool] | None = None
    ) -> PortClaim:
        """The decision :func:`ster.viz_vowl.claim_port` makes, in the port's own terms."""
        from . import viz_vowl  # noqa: PLC0415

        claim = viz_vowl.claim_port(file_path, confirm=confirm)
        return PortClaim(claim.outcome, claim.message, claim.url)

    def page_renderer(self, file_path: Path | None) -> Callable[..., str]:
        """The graph page renderer for *file_path*; the visualisation loads on its first call."""

        def render(
            taxonomy: Any, root_uri: str | None, token: str, full: bool = False, sparql: str = ""
        ) -> str:
            from .viz_vowl._render import render_vowl_html  # noqa: PLC0415

            return render_vowl_html(
                taxonomy, file_path, api_token=token, root_uri=root_uri, full=full, sparql=sparql
            )

        return render

    def push_taxonomy(self, taxonomy: Any) -> None:
        api_server.push_taxonomy(taxonomy)

    def publish_working_file(self, taxonomy: Any, file_path: Path, context: list[Path]) -> None:
        api_server.publish_working_file(taxonomy, file_path, context)
