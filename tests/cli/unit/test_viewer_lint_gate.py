"""Opening the viewer reaches the lint through the LintGate port: it warms it, and gives the git manager its check."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ster.cli import _lint_gate, _viewer

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it


class _Gate:
    """A lint gate that notes what it was asked."""

    def __init__(self) -> None:
        self.prewarmed: list[Path] = []
        self.asked: list[tuple] = []
        self.check = object()

    def prewarm(self, path: Path) -> None:
        self.prewarmed.append(path)

    def commit_check(self, fail_on: str | None = None, project: Path | None = None) -> object:
        self.asked.append((fail_on, project))
        return self.check


@pytest.fixture
def gate():  # type: ignore[no-untyped-def]
    installed = _Gate()
    _lint_gate.install(installed)  # type: ignore[arg-type]
    yield installed
    _lint_gate.install(None)


@pytest.fixture
def seen(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """The git managers built, and what was handled, with the terminal and the editor faked."""
    record: dict[str, Any] = {"managers": [], "handled": [], "opened": []}

    class Manager:
        def __init__(self, path: Path, commit_check: object = None) -> None:
            record["managers"].append((path, commit_check))

    taxonomy = SimpleNamespace(file_path=Path("/w/chosen.ttl"))

    class Editor:
        def open_file(self, path, **kw):  # type: ignore[no-untyped-def]
            record["opened"].append((path, kw))
            return taxonomy

    monkeypatch.setattr("ster.git.manager.GitManager", Manager)
    monkeypatch.setattr(_viewer, "_require_interactive_terminal", lambda: None)
    monkeypatch.setattr(_viewer._editor, "current", lambda: Editor())
    monkeypatch.setattr(_viewer, "_start_git_fetch", lambda gm: None)
    monkeypatch.setattr(
        _viewer, "_handle_viewer_git", lambda gm, tax, path, fetch: record["handled"].append(path)
    )
    monkeypatch.setattr(_viewer._state, "converted_from", None)
    return record


def test_the_lint_is_warmed_for_the_file_named_under_a_status_that_names_it(
    gate: _Gate, monkeypatch: pytest.MonkeyPatch
) -> None:
    said: list[tuple[str, list[Path]]] = []

    class Status:
        def __init__(self, text: str) -> None:
            said.append((text, list(gate.prewarmed)))  # what was warmed when the status began

        def __enter__(self) -> None:
            return None

        def __exit__(self, *exc: object) -> None:
            return None

    monkeypatch.setattr(_viewer.console, "status", Status)
    _viewer._prewarm_lint(Path("/w/a.ttl"))
    assert gate.prewarmed == [Path("/w/a.ttl")]
    assert said == [("Checking a.ttl…", [])]  # shown before the warming, not after


def test_the_viewer_warms_the_lint_and_gives_the_manager_the_gates_check(
    gate: _Gate, seen: dict[str, Any]
) -> None:
    file = Path("/w/a.ttl")
    _viewer._open_viewer(file, "fr", [Path("/w/ctx.ttl")])
    assert gate.prewarmed == [file]
    assert gate.asked == [(None, None)]
    assert seen["managers"] == [(file, gate.check)]
    assert seen["opened"] == [
        (file, {"source": "a.ttl", "lang": "fr", "context": [Path("/w/ctx.ttl")]})
    ]
    assert seen["handled"] == [file]


def test_choosing_a_file_gives_the_manager_the_gates_check_for_the_one_chosen(
    gate: _Gate, seen: dict[str, Any]
) -> None:
    _viewer._open_viewer_choosing("de")
    assert gate.asked == [(None, None)]
    assert seen["managers"] == [(Path("/w/chosen.ttl"), gate.check)]
    assert seen["opened"] == [(None, {"lang": "de"})]
    assert seen["handled"] == [Path("/w/chosen.ttl")]
    assert gate.prewarmed == []  # nothing is chosen yet when the editor opens


def test_nothing_chosen_means_no_manager_and_no_check(
    gate: _Gate, seen: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    class Nothing:
        def open_file(self, path, **kw):  # type: ignore[no-untyped-def]
            return None

    monkeypatch.setattr(_viewer._editor, "current", lambda: Nothing())
    _viewer._open_viewer_choosing("en")
    assert seen["managers"] == []
    assert gate.asked == []
