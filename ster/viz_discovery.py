"""The composition root of the viz tools: find the installed ones and apply the settings.

The registry (:mod:`ster.viz_registry`) only holds what it is given. Loading tools from the
entry points of the group ``ster.viz_tools`` is done here, once, by the server that starts, so
no core module ever loads a plugin by itself.
"""

from __future__ import annotations

from importlib.metadata import entry_points

from .server_settings import load_viz_config
from .viz_registry import VizRegistry, VizRegistryError
from .viz_tool import ENTRY_POINT_GROUP, VizTool


def installed_tools() -> list[VizTool]:
    """Every tool declared by an installed package, each built by calling its entry point."""
    tools: list[VizTool] = []
    for entry in entry_points(group=ENTRY_POINT_GROUP):
        try:
            tools.append(entry.load()())
        except Exception as error:  # noqa: BLE001  # a broken plugin is named, not a traceback
            raise VizRegistryError(
                f"the viz tool {entry.name!r} failed to load: {type(error).__name__}: {error}"
            ) from error
    return tools


def build_registry(installed: list[VizTool] | None = None) -> VizRegistry:
    """The registry for this server: the installed tools, the ``viz.enabled`` and ``viz.default`` settings."""
    enabled, defaults = load_viz_config()
    return VizRegistry(installed_tools() if installed is None else installed, enabled, defaults)
