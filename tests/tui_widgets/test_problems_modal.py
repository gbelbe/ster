"""Unit tests for the scan-on-open Problems modal (inline-fix worklist)."""

from __future__ import annotations

import asyncio

from textual.app import App
from textual.widgets import Button, Input

from ster.plugins.semanticlint.fixes import Fix
from ster.tui.plugins.semanticlint_ui.problems_modal import ProblemRow, ProblemsModal, _headline


def _issue(check_id: str, subject: str = "http://ex.org/C1", message: str = "m") -> dict:
    return {"severity": "error", "check_id": check_id, "subject": subject, "message": message}


# ── pure helpers ────────────────────────────────────────────────────────────────


def test_headline_shows_check_subject_message_and_suggestion() -> None:
    text = _headline(
        _issue("multiple-labels", message="dup label"), Fix("pick", "Choose one")
    ).plain
    assert "multiple-labels" in text
    assert "C1" in text
    assert "dup label" in text
    assert "Choose one" in text


def test_row_choice_reads_edit_field_over_button_name() -> None:
    # Not mounted here; choice() for a pick reads the button name directly.
    row = ProblemRow(_issue("X"), Fix("pick", "s", options=(("A", "urn:a"),)))
    assert row.choice(Button("A", name="urn:a")) == "urn:a"


# ── modal behaviour (Textual harness) ───────────────────────────────────────────


def _run(coro_factory) -> None:
    async def scenario() -> None:
        app: App = App()
        async with app.run_test(size=(90, 30)) as pilot:
            await coro_factory(app, pilot)

    asyncio.run(scenario())


def test_auto_row_fix_button_applies_and_drops_the_row() -> None:
    calls: list = []
    problems = [(_issue("skos-label-overlap"), Fix("auto", "Remove dup"))]

    async def scenario(app, pilot) -> None:
        app.push_screen(ProblemsModal(problems, lambda i, c: calls.append((i, c))))
        await pilot.pause()
        await pilot.pause()
        app.screen.query_one(".problem-fix", Button).press()
        await pilot.pause()
        await pilot.pause()
        assert calls and calls[0][1] == ""  # auto → empty choice
        # last error resolved → modal dismissed itself
        assert not app.screen.query(ProblemRow)

    _run(scenario)


def test_edit_row_passes_field_value_as_choice() -> None:
    calls: list = []
    problems = [
        (
            _issue("invalid-iri", subject="http://ex.org/x y"),
            Fix("edit", "rename", prefill="http://ex.org/x%20y"),
        )
    ]

    async def scenario(app, pilot) -> None:
        app.push_screen(ProblemsModal(problems, lambda i, c: calls.append((i, c))))
        await pilot.pause()
        await pilot.pause()
        app.screen.query_one(".problem-fix", Button).press()
        await pilot.pause()
        assert calls and calls[0][1] == "http://ex.org/x%20y"  # the prefilled field value

    _run(scenario)


def test_pick_row_offers_a_button_per_option_and_passes_its_value() -> None:
    calls: list = []
    fix = Fix("pick", "choose", options=(("Dog", "Dog"), ("Hound", "Hound")))
    problems = [(_issue("multiple-labels"), fix)]

    async def scenario(app, pilot) -> None:
        app.push_screen(ProblemsModal(problems, lambda i, c: calls.append((i, c))))
        await pilot.pause()
        await pilot.pause()
        buttons = list(app.screen.query(".problem-fix").results(Button))
        assert [b.label.plain for b in buttons] == ["Dog", "Hound"]
        buttons[1].press()  # pick "Hound"
        await pilot.pause()
        assert calls and calls[0][1] == "Hound"

    _run(scenario)


def test_suggest_row_has_no_fix_control() -> None:
    problems = [(_issue("incompatible-entity-types"), Fix("suggest", "Give distinct URIs"))]

    async def scenario(app, pilot) -> None:
        app.push_screen(ProblemsModal(problems, lambda i, c: None))
        await pilot.pause()
        await pilot.pause()
        assert not app.screen.query(".problem-fix")  # guidance only
        assert not app.screen.query(Input)

    _run(scenario)


def test_failed_fix_keeps_the_row() -> None:
    problems = [(_issue("skos-label-overlap"), Fix("auto", "Remove dup"))]

    async def scenario(app, pilot) -> None:
        app.push_screen(ProblemsModal(problems, lambda i, c: "Concept not found"))  # fix fails
        await pilot.pause()
        await pilot.pause()
        app.screen.query_one(".problem-fix", Button).press()
        await pilot.pause()
        row = app.screen.query_one(ProblemRow)  # row stays
        assert row.has_class("problem-failed")  # and says so, rather than looking untried

    _run(scenario)


def test_resolving_one_of_two_keeps_the_modal_open() -> None:
    problems = [
        (_issue("skos-label-overlap", subject="http://ex.org/A"), Fix("auto", "s")),
        (_issue("skos-label-overlap", subject="http://ex.org/B"), Fix("auto", "s")),
    ]

    async def scenario(app, pilot) -> None:
        app.push_screen(ProblemsModal(problems, lambda i, c: None))
        await pilot.pause()
        await pilot.pause()
        list(app.screen.query(".problem-fix").results(Button))[0].press()
        await pilot.pause()
        await pilot.pause()
        assert len(app.screen.query(ProblemRow)) == 1  # one left, modal still open

    _run(scenario)


# ── the keyboard reaches the fix ────────────────────────────────────────────────
# Regression: focus began on the scroll area, so the footer's "↵ apply fix" did nothing
# until Tab was pressed, and a person who pressed Enter saw no reaction and closed the modal.


def test_the_first_fix_button_has_focus_when_the_modal_opens() -> None:
    problems = [(_issue("skos-label-overlap"), Fix("auto", "Remove dup"))]

    async def scenario(app, pilot) -> None:
        app.push_screen(ProblemsModal(problems, lambda i, c: None))
        await pilot.pause()
        await pilot.pause()
        assert app.focused is app.screen.query_one(".problem-fix", Button)

    _run(scenario)


def test_enter_applies_the_fix_straight_after_the_modal_opens() -> None:
    calls: list = []
    problems = [(_issue("skos-label-overlap"), Fix("auto", "Remove dup"))]

    async def scenario(app, pilot) -> None:
        app.push_screen(ProblemsModal(problems, lambda i, c: calls.append((i, c))))
        await pilot.pause()
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        assert [c for _, c in calls] == [""]

    _run(scenario)


def test_an_edit_row_starts_in_its_field_and_enter_submits_its_value() -> None:
    calls: list = []
    fix = Fix("edit", "rename", prefill="http://ex.org/x%20y")
    problems = [(_issue("invalid-iri", subject="http://ex.org/x y"), fix)]

    async def scenario(app, pilot) -> None:
        app.push_screen(ProblemsModal(problems, lambda i, c: calls.append((i, c))))
        await pilot.pause()
        await pilot.pause()
        assert app.focused is app.screen.query_one(Input)
        await pilot.press("enter")
        await pilot.pause()
        assert [c for _, c in calls] == ["http://ex.org/x%20y"]

    _run(scenario)


def test_focus_goes_to_the_first_row_that_has_a_control_not_the_first_row() -> None:
    problems = [
        (
            _issue("incompatible-entity-types", subject="http://ex.org/A"),
            Fix("suggest", "Give distinct URIs"),
        ),
        (_issue("skos-label-overlap", subject="http://ex.org/B"), Fix("auto", "Remove dup")),
    ]

    async def scenario(app, pilot) -> None:
        app.push_screen(ProblemsModal(problems, lambda i, c: None))
        await pilot.pause()
        await pilot.pause()
        assert app.focused is app.screen.query_one(".problem-fix", Button)

    _run(scenario)


def test_a_modal_of_guidance_only_opens_without_a_focused_control() -> None:
    problems = [(_issue("incompatible-entity-types"), Fix("suggest", "Give distinct URIs"))]

    async def scenario(app, pilot) -> None:
        app.push_screen(ProblemsModal(problems, lambda i, c: None))
        await pilot.pause()
        await pilot.pause()
        assert not isinstance(app.focused, (Button, Input))

    _run(scenario)
