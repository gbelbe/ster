"""The query-trace plugin's screens: the panel on the MCP tab and the switch that starts and stops recording.

Only this package (inside the TUI) names the plugin's modules; the rest of the TUI asks here.
"""

from __future__ import annotations

from pathlib import Path

from .panel import TracePanel


def set_recording(enabled: bool, file_path: Path | None) -> None:
    """Start or stop recording MCP queries, beside the file served (or in its session's own folder)."""
    from ster import graph_origin  # noqa: PLC0415
    from ster.plugins.query_trace import trace_directory  # noqa: PLC0415
    from ster.project import session_home  # noqa: PLC0415
    from ster.query_trace import configure  # noqa: PLC0415

    directory = trace_directory(file_path) or session_home(file_path) / ".ster" / "query-traces"
    configure(enabled, str(directory), graph_origin.payload)


__all__ = ["TracePanel", "set_recording"]
