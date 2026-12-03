"""Unit tests for the New-TUI semanticlint issue modal."""

from __future__ import annotations

import asyncio

import pytest
from textual.app import App
from textual.widgets import OptionList, Static

from ster.tui.lint_modal import LintModal, _issue_text, _short

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests


def test_short_takes_local_name() -> None:
    assert _short("http://example.org/onto#Widget") == "Widget"
    assert _short("http://example.org/onto/Widget") == "Widget"
    assert _short("") == ""


def test_issue_text_renders_severity_check_and_message() -> None:
    text = _issue_text(
        {
            "severity": "error",
            "check_id": "multiple-labels",
            "subject": "http://example.org/onto#C1",
            "message": "duplicate prefLabel",
        }
    ).plain
    assert "ERROR" in text
    assert "multiple-labels" in text
    assert "C1" in text
    assert "duplicate prefLabel" in text


def test_issue_text_warning_is_styled_black() -> None:
    text = _issue_text({"severity": "warning", "check_id": "W", "subject": "", "message": "m"})
    assert "black" in str(text.style)


def test_modal_sorts_issues_worst_first() -> None:
    issues = [
        {"severity": "info", "check_id": "I", "subject": "", "message": "i"},
        {"severity": "error", "check_id": "E", "subject": "", "message": "e"},
        {"severity": "warning", "check_id": "W", "subject": "", "message": "w"},
    ]
    modal = LintModal(issues)
    assert [i["severity"] for i in modal._issues] == ["error", "warning", "info"]


def test_is_navigable_only_for_known_entity_subjects() -> None:
    navigable = {"http://x/C1"}
    modal = LintModal([], navigable)
    assert modal._is_navigable("http://x/C1")  # a known entity
    assert not modal._is_navigable("http://x/Unknown")  # not in the tree
    assert not modal._is_navigable("")  # file-level / coverage issue


def test_coverage_issues_are_disabled_and_skipped() -> None:
    """An issue with a navigable subject is selectable; a file-level (no subject)
    coverage issue is disabled, so the arrows skip it."""
    issues = [
        {
            "severity": "error",
            "check_id": "E",
            "subject": "http://x/C1",
            "message": "missing label",
        },
        {"severity": "warning", "check_id": "COV", "subject": "", "message": "low coverage"},
    ]

    async def scenario() -> None:
        app: App = App()
        async with app.run_test(size=(80, 20)) as pilot:
            app.push_screen(LintModal(issues, {"http://x/C1"}))
            await pilot.pause()
            await pilot.pause()
            ol = app.screen.query_one(OptionList)
            # Errors sort first, so option 0 is the navigable one, option 1 the coverage one.
            assert not ol.get_option_at_index(0).disabled
            assert ol.get_option_at_index(1).disabled

    asyncio.run(scenario())


def test_selecting_an_issue_dismisses_with_its_subject() -> None:
    issues = [
        {"severity": "error", "check_id": "E", "subject": "http://x/C1", "message": "missing label"}
    ]
    captured: list = []

    async def scenario() -> None:
        app: App = App()
        async with app.run_test(size=(80, 20)) as pilot:
            app.push_screen(LintModal(issues, {"http://x/C1"}), captured.append)
            await pilot.pause()
            await pilot.pause()
            await pilot.press("enter")  # activate the highlighted (navigable) issue
            await pilot.pause()

    asyncio.run(scenario())
    assert captured == ["http://x/C1"]


def _line(severity: str, check_id: str, message: str) -> dict[str, str]:
    return {"severity": severity, "check_id": check_id, "subject": "", "message": message}


_APPLIES = _line("info", "SHAPE000", "r.shapes.ttl: <x#A> applies to 2 entities")
_NOTHING = _line("warning", "SHAPE001", "r.shapes.ttl: the shape on <x#G> matches nothing")


def test_the_shapes_section_names_each_shape_and_marks_one_that_matches_nothing() -> None:
    from ster.tui.lint_modal import _shapes_text

    text = _shapes_text([_APPLIES, _NOTHING])

    assert text.plain == (
        "Shapes"
        "\n✓ r.shapes.ttl: <x#A> applies to 2 entities"
        "\n⚠ r.shapes.ttl: the shape on <x#G> matches nothing"
    )
    spans = {text.plain[s.start : s.end]: str(s.style) for s in text.spans}
    assert spans["\n⚠ r.shapes.ttl: the shape on <x#G> matches nothing"] == "black"


def test_a_modal_given_shapes_shows_the_section_and_one_without_shows_none() -> None:
    async def scenario() -> None:
        app: App = App()
        async with app.run_test(size=(100, 24)) as pilot:
            app.push_screen(LintModal([], shapes=[_APPLIES]))
            await pilot.pause()
            await pilot.pause()
            section = app.screen.query_one("#lint-shapes", Static)
            assert "applies to 2 entities" in str(section.render())
            app.pop_screen()
            await pilot.pause()
            app.push_screen(LintModal([]))
            await pilot.pause()
            await pilot.pause()
            assert not app.screen.query("#lint-shapes")

    asyncio.run(scenario())
