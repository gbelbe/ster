"""Ster adapter for the portable MCP query-trace module."""

from pathlib import Path

from .panel import TracePanel
from .sessions import TraceSession, sessions_for_project, trace_directory


def follow_setting(file_path: Path | None) -> None:
    """Make a server record (or not) as the MCP plugin says, beside the file it serves (or in its endpoint's own folder).

    An environment that names a tracing state (``STER_QUERY_TRACE``) wins, so a runner can set it explicitly.
    Otherwise the plugin's switch in Config decides, and it applies from the first call rather than only after the
    box is toggled, so Talk to graph has its history whichever way ster was started.
    """
    from ster import graph_origin, plugins  # noqa: PLC0415
    from ster.query_trace import (  # noqa: PLC0415
        configure,
        configure_from_environment,
        environment_configured,
    )

    if environment_configured():
        configure_from_environment()
    elif plugins.is_enabled("mcp") and (directory := trace_directory(file_path)) is not None:
        configure(True, str(directory), graph_origin.payload)


__all__ = ["TracePanel", "TraceSession", "follow_setting", "sessions_for_project"]
