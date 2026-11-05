"""The app asks two ports for the plugins' screens; without them nothing is coloured, listed or recorded."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.tui import plugin_screens
from ster.tui.plugins.query_trace_ui import QueryTraceScreens
from ster.tui.plugins.semanticlint_ui import SemanticLintScreens


@pytest.fixture
def none(monkeypatch):
    monkeypatch.setattr(plugin_screens, "_lint", None)
    monkeypatch.setattr(plugin_screens, "_trace", None)


def test_without_screens_the_icons_keep_the_default_colour(none) -> None:
    assert plugin_screens.lint().icon_colour("error") == "green"


def test_without_screens_no_row_is_added(none) -> None:
    assert plugin_screens.lint().issue_fields([{"severity": "error"}]) == []
    assert plugin_screens.lint().quality_summary_fields({"error": 1}, title="Issues") == []


def test_without_screens_the_problems_list_cannot_open(none) -> None:
    with pytest.raises(LookupError, match=plugin_screens.NOT_INSTALLED):
        plugin_screens.lint().problems_modal([], lambda _issue, _choice: None)


def test_without_screens_the_trace_panel_says_so_and_recording_is_left_alone(none) -> None:
    assert plugin_screens.trace().trace_panel(None) is not None
    assert plugin_screens.trace().set_recording(True, Path("a.ttl")) is None


def test_installed_screens_are_the_ones_asked(monkeypatch) -> None:
    monkeypatch.setattr(plugin_screens, "_lint", None)
    monkeypatch.setattr(plugin_screens, "_trace", None)
    lint_screens, trace_screens = SemanticLintScreens(), QueryTraceScreens()

    plugin_screens.install(lint_screens, trace_screens)

    assert plugin_screens.lint() is lint_screens
    assert plugin_screens.trace() is trace_screens


def test_the_lint_screens_colour_by_the_worst_severity() -> None:
    screens = SemanticLintScreens()

    assert screens.icon_colour("error") == "red"
    assert screens.icon_colour("warning") == "dark_orange"
    assert screens.icon_colour(None) == "green"


def test_the_lint_screens_turn_issues_into_detail_rows() -> None:
    issue = {"severity": "error", "check_id": "c", "message": "m", "subject": "ex:a"}

    assert SemanticLintScreens().issue_fields([issue])
    assert SemanticLintScreens().quality_summary_fields({"error": 1}, title="Issues")


def test_the_trace_screens_build_the_panel_for_the_project() -> None:
    from ster.tui.plugins.query_trace_ui import TracePanel

    assert isinstance(QueryTraceScreens().trace_panel(None), TracePanel)
