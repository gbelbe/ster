"""The uvicorn-backed :class:`~ster.core.ports.ViewerServer`: ster's own local server.

A thin delegate to :mod:`ster.api_server`. It looks each function up when it is called, so the
server module stays the one place the running state lives. Installed by the composition root
(the CLI), never imported by a front-end.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import api_server


class ApiServerViewer:
    def address(self) -> tuple[str, int]:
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

    def push_taxonomy(self, taxonomy: Any) -> None:
        api_server.push_taxonomy(taxonomy)

    def publish_working_file(self, taxonomy: Any, file_path: Path, context: list[Path]) -> None:
        api_server.publish_working_file(taxonomy, file_path, context)
