"""TUI integration for the semanticlint plugin (icon colours, detail annotations,
quality block). Imported lazily by the app, only when the plugin is active."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from . import hooks


class SemanticLintScreens:
    """The lint plugin's screens, as the app's :class:`~ster.tui.plugin_screens.LintScreens`."""

    def icon_colour(self, worst_severity: str | None) -> str:
        return hooks.icon_colour(worst_severity)

    def issue_fields(self, issues: list[dict]) -> list:
        return hooks.issue_fields(issues)

    def quality_summary_fields(self, counts: dict, *, title: str) -> list:
        return hooks.quality_summary_fields(counts, title=title)

    def problems_modal(self, problems: list, apply_fix: Callable[[dict, str], str | None]) -> Any:
        from .problems_modal import ProblemsModal  # noqa: PLC0415  # a modal is built only when it is opened

        return ProblemsModal(problems, apply_fix)
