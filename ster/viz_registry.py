"""The registry of viz tools: holds the tools it is given and applies the settings.

It does not discover anything. Finding the tools (entry points of the group ``ster.viz_tools``)
is for the composition root, so the core never loads plugins by itself; the registry receives
the installed tools, the names enabled by the ``viz.enabled`` setting, and the default tool per
kind from ``viz.default.<kind>``, and checks that together they make sense.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from .result_profile import ResultProfile
from .viz_tool import CONTRACT_VERSION, ViewOffer, ViewRequest, VizTool


class VizRegistryError(ValueError):
    """The tools and settings do not fit together; the message says which and what to change."""


def _by_name(tools: Iterable[VizTool]) -> dict[str, VizTool]:
    installed: dict[str, VizTool] = {}
    for tool in tools:
        name = tool.descriptor.name
        if name in installed:
            raise VizRegistryError(f"two viz tools are both named {name!r}")
        installed[name] = tool
    return installed


def _refuse_unsupported(tools: Iterable[VizTool]) -> None:
    for tool in tools:
        wanted = tool.descriptor.contract_version
        if wanted != CONTRACT_VERSION:
            raise VizRegistryError(
                f"the viz tool {tool.descriptor.name!r} targets contract version {wanted}, "
                f"this ster supports {CONTRACT_VERSION}"
            )


def _enabled(installed: Mapping[str, VizTool], names: Iterable[str] | None) -> list[VizTool]:
    if names is None:
        return list(installed.values())
    wanted = list(dict.fromkeys(names))
    missing = [n for n in wanted if n not in installed]
    if missing:
        raise VizRegistryError(
            f"viz.enabled names {', '.join(map(repr, missing))}, which is not installed "
            f"(installed: {', '.join(sorted(installed)) or 'none'})"
        )
    return [installed[n] for n in wanted]


def _defaults(tools: list[VizTool], chosen: Mapping[str, str]) -> dict[str, str]:
    """The tool that answers for each kind: the one chosen, or the only one there is."""
    by_kind: dict[str, list[str]] = {}
    for tool in tools:
        by_kind.setdefault(tool.descriptor.kind, []).append(tool.descriptor.name)
    for kind, name in chosen.items():
        if name not in by_kind.get(kind, []):
            raise VizRegistryError(
                f"viz.default.{kind} is {name!r}, which is not an enabled {kind} tool"
            )
    for kind, names in by_kind.items():
        if len(names) > 1 and kind not in chosen:
            raise VizRegistryError(
                f"{' and '.join(map(repr, names))} are both enabled {kind} tools: "
                f"set viz.default.{kind} to one of them"
            )
    return {kind: chosen.get(kind, names[0]) for kind, names in by_kind.items()}


class VizRegistry:
    """The enabled tools, one default per kind."""

    def __init__(
        self,
        installed: Iterable[VizTool],
        enabled: Iterable[str] | None = None,
        defaults: Mapping[str, str] | None = None,
    ) -> None:
        """*enabled* is ``viz.enabled`` (``None``: every installed tool), *defaults* ``viz.default``."""
        tools = _by_name(installed)
        _refuse_unsupported(tools.values())
        self._tools = _enabled(tools, enabled)
        self._default = _defaults(self._tools, defaults or {})

    @property
    def tools(self) -> tuple[VizTool, ...]:
        return tuple(self._tools)

    def get(self, name: str) -> VizTool | None:
        return next((t for t in self._tools if t.descriptor.name == name), None)

    def default_for(self, kind: str) -> VizTool | None:
        name = self._default.get(kind)
        return self.get(name) if name else None

    def capabilities(self) -> list[dict[str, Any]]:
        """What ``/api/capabilities`` lists: each enabled tool's descriptor, as plain data."""
        return [
            {
                "name": d.name,
                "kind": d.kind,
                "label": d.label,
                "description": d.description,
                "parameters": dict(d.parameters),
                "default": self._default[d.kind] == d.name,
            }
            for d in (t.descriptor for t in self._tools)
        ]

    def offers(self, profile: ResultProfile, request: ViewRequest) -> dict[str, ViewOffer]:
        """What each enabled tool says about *profile*, by tool name."""
        return {t.descriptor.name: t.offer(profile, request) for t in self._tools}
