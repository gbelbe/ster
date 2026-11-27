"""The lint panel: what it is given to list, and what the app asks the lint to read."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster import store
from ster.tui import lint
from ster.tui.app import OntologyApp
from ster.tui.lint_modal import LintModal

from .test_tui_data import DEMO

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests


def _line(severity: str, check_id: str, message: str) -> dict[str, str]:
    return {"severity": severity, "check_id": check_id, "subject": "", "message": message}


_APPLIES = _line("info", "SHAPE000", "r.shapes.ttl: <x#A> applies to 2 entities")
_NOTHING = _line("warning", "SHAPE001", "r.shapes.ttl: the shape on <x#G> matches nothing")
_PLAIN = {
    "severity": "warning",
    "check_id": "OWL001",
    "subject": "https://x/P",
    "message": "no domain",
}
_SUMMARY = ({"error": 0, "warning": 2, "info": 1}, [_APPLIES, _NOTHING, _PLAIN])


class _FakeLint(lint.NoLint):
    """A lint that is active, remembers what it was asked to read, and answers a fixed report."""

    def __init__(self) -> None:
        self.asked: list[tuple[Path, tuple[Path, ...]]] = []

    def is_active(self) -> bool:
        return True

    def overview(self, path: Path, context: tuple[Path, ...] = ()):  # type: ignore[override]
        self.asked.append((path, context))
        return _SUMMARY


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> _FakeLint:
    installed = _FakeLint()
    monkeypatch.setattr(lint, "_installed", installed)
    return installed


def _app(**kwargs) -> OntologyApp:  # noqa: ANN003
    return OntologyApp(store.load(DEMO), source="demo.ttl", path=DEMO, **kwargs)


def test_the_lint_is_asked_to_read_the_opened_files_together(fake: _FakeLint) -> None:
    app = _app()
    app._context_files = [Path("/p/b.ttl"), Path("/p/c.ttl")]

    assert app._compute_lint() == _SUMMARY
    assert fake.asked == [(DEMO, (Path("/p/b.ttl"), Path("/p/c.ttl")))]


def test_the_lint_is_asked_to_read_the_file_alone_when_no_other_is_open(fake: _FakeLint) -> None:
    app = _app()
    app._context_files = None

    app._compute_lint()

    assert fake.asked == [(DEMO, ())]


def test_a_lint_that_fails_gives_no_lint(fake: _FakeLint, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_args, **_kwargs):  # noqa: ANN002, ANN003, ANN202
        raise RuntimeError("broken")

    monkeypatch.setattr(fake, "overview", broken)

    assert _app()._compute_lint() is None


@pytest.mark.parametrize(
    ("severity", "listed", "section"),
    [
        (
            None,
            ["SHAPE001", "OWL001"],
            ["SHAPE000", "SHAPE001"],
        ),  # everything but the "applies" line, plus the section
        (
            "warning",
            ["SHAPE001", "OWL001"],
            [],
        ),  # a severity's list is its problems, with no section
        ("error", [], []),
        ("info", [], []),  # the line that says what a shape applies to is no problem to list
    ],
)
def test_the_panel_lists_the_problems_and_shows_what_shapes_apply_to_in_its_own_section(
    fake: _FakeLint, severity: str | None, listed: list[str], section: list[str]
) -> None:
    app = _app()
    pushed: list[LintModal] = []
    app.push_screen = lambda screen, callback=None: pushed.append(screen)  # type: ignore[method-assign]
    app._set_lint(_SUMMARY)

    app._open_lint(severity)

    (modal,) = pushed
    assert sorted(i["check_id"] for i in modal._issues) == sorted(listed)
    assert [i["check_id"] for i in modal._shapes] == section
    assert (
        modal._kind
        == {"error": "Errors", "warning": "Warnings", None: "semanticlint", "info": "semanticlint"}[
            severity
        ]
    )
