"""The screens the TUI shows for its plugins, behind two ports the composition root fills.

The lint plugin colours the tree, adds rows to the detail and lists the blocking errors; the query-trace plugin draws
a panel on the MCP tab and switches recording. The app asks :func:`lint` and :func:`trace` and names no module of those
screens (they live in ``ster/tui/plugins``). Until the root installs them, each answers with nothing to show.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from textual.widgets import Static

NOT_INSTALLED = "no plugin screens are installed: the composition root installs them."


class LintScreens(Protocol):  # noqa: V102  # the lint plugin's screens implement it
    """What the app draws for the lint plugin."""

    def icon_colour(self, worst_severity: str | None) -> str: ...  # noqa: V105  # implemented by the screens

    def issue_fields(self, issues: list[dict]) -> list: ...  # noqa: V105  # implemented by the screens

    def quality_summary_fields(self, counts: dict, *, title: str) -> list: ...  # noqa: V105  # implemented by the screens

    def problems_modal(
        self, problems: list, apply_fix: Callable[[dict, str], str | None]
    ) -> Any: ...  # noqa: V105  # implemented by the screens


class TraceScreens(Protocol):  # noqa: V102  # the query-trace plugin's screens implement it
    """What the app draws for the query-trace plugin."""

    def trace_panel(self, project_path: Path | None) -> Any: ...  # noqa: V105  # implemented by the screens

    def set_recording(self, enabled: bool, file_path: Path | None) -> None: ...  # noqa: V105  # implemented by the screens


class NoLintScreens:
    """No lint screens: nothing is coloured, no row is added, and the problems list cannot open."""

    def icon_colour(self, _worst_severity: str | None) -> str:
        return "green"

    def issue_fields(self, _issues: list[dict]) -> list:
        return []

    def quality_summary_fields(self, _counts: dict, *, title: str) -> list:
        return []

    def problems_modal(self, _problems: list, _apply_fix: Callable[[dict, str], str | None]) -> Any:
        raise LookupError(NOT_INSTALLED)


class NoTraceScreens:
    """No query-trace screens: the panel says so and recording is left alone."""

    def trace_panel(self, _project_path: Path | None) -> Any:
        return Static(NOT_INSTALLED)

    def set_recording(self, _enabled: bool, _file_path: Path | None) -> None:
        return None


_lint: LintScreens | None = None
_trace: TraceScreens | None = None


def install(lint_screens: LintScreens | None, trace_screens: TraceScreens | None) -> None:
    """Make these the screens the app uses; None goes back to showing nothing."""
    global _lint, _trace  # noqa: PLW0603
    _lint, _trace = lint_screens, trace_screens


def lint() -> LintScreens:
    """The installed lint screens, or ones that show nothing."""
    return _lint if _lint is not None else NoLintScreens()


def trace() -> TraceScreens:
    """The installed query-trace screens, or ones that show nothing."""
    return _trace if _trace is not None else NoTraceScreens()
