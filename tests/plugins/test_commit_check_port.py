"""The commit check as the git manager sees it, and the lint as one such check.

The manager is given a check (or none) and asks it three things: run on the file, does what it found
block the commit, show it. It names no plugin, so these tests need none: a few lines of fake do.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ster import ask
from ster.git.manager import GitManager
from ster.plugins.turtle_lsp import binary, commit_check, service
from ster.plugins.turtle_lsp.commit_check import TurtleLspCommitCheck, blocks

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

TAXONOMY = "vocab.ttl"


class Found:
    """What a fake check found: it blocks or not, and counts how often it was shown."""

    def __init__(self, blocking: bool) -> None:
        self.blocking, self.shown = blocking, 0

    def blocks(self) -> bool:
        return self.blocking

    def show(self) -> None:
        self.shown += 1


class FakeCheck:
    def __init__(self, result: Found | None) -> None:
        self.result, self.asked_about = result, []

    def run(self, files: list[Path]):
        self.asked_about.append(files)
        return self.result


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / TAXONOMY


def manager(path: Path, check: FakeCheck | None) -> GitManager:
    return GitManager(path, commit_check=check)


# -- the manager without a check, and with one -----------------------------------


def test_a_manager_without_a_check_runs_no_gate(path) -> None:
    assert manager(path, None)._run_commit_lint() is None


def test_a_manager_asks_its_check_about_the_file_it_manages(path) -> None:
    check = FakeCheck(Found(blocking=False))
    mgr = manager(path, check)

    result = mgr._run_commit_lint()

    assert result is check.result
    assert check.asked_about == [[mgr.taxonomy_path]]


def test_a_check_that_is_switched_off_runs_no_gate(path) -> None:
    assert manager(path, FakeCheck(None))._run_commit_lint() is None


# -- what a blocking result does to the commit -----------------------------------


@pytest.mark.parametrize(("confirmed", "cancelled"), [(False, True), (True, False)])
def test_a_blocking_result_is_shown_and_the_user_decides(
    path, monkeypatch, confirmed, cancelled
) -> None:
    found = Found(blocking=True)
    monkeypatch.setattr(ask, "confirm", lambda *a, **k: confirmed)

    assert manager(path, None)._lint_blocks_commit(found) is cancelled
    assert found.shown == 1


def test_a_result_that_does_not_block_lets_the_commit_through_unshown(path, monkeypatch) -> None:
    found = Found(blocking=False)
    monkeypatch.setattr(ask, "confirm", lambda *a, **k: pytest.fail("nothing to confirm"))

    assert manager(path, None)._lint_blocks_commit(found) is False
    assert found.shown == 0


def test_no_result_never_blocks(path) -> None:
    assert manager(path, None)._lint_blocks_commit(None) is False


# -- showing the result after the commit -----------------------------------------


def test_the_result_is_shown_after_the_commit(path) -> None:
    found = Found(blocking=True)

    manager(path, None)._display_lint(found)

    assert found.shown == 1


def test_only_when_clean_a_blocking_result_is_not_shown_twice(path) -> None:
    blocking, clean = Found(blocking=True), Found(blocking=False)
    mgr = manager(path, None)

    mgr._display_lint(blocking, only_when_clean=True)
    mgr._display_lint(clean, only_when_clean=True)

    assert (blocking.shown, clean.shown) == (0, 1)


def test_showing_no_result_does_nothing(path) -> None:
    manager(path, None)._display_lint(None)


# -- the lint as a commit check -------------------------------------------------


def _issue(severity: str) -> dict[str, str]:
    return {"severity": severity, "check_id": "x", "message": "m", "subject": ""}


@pytest.mark.parametrize(
    ("severities", "fail_on", "expected"),
    [
        (["error"], "error", True),
        (["warning"], "error", False),
        (["warning"], "warning", True),
        (["info"], "warning", False),
        (["info"], "info", True),
        ([], "info", False),
        (["warning"], "odd", False),  # an unknown threshold is the default, error
        (["error"], "odd", True),
    ],
)
def test_issues_block_from_the_configured_severity(severities, fail_on, expected) -> None:
    assert blocks([_issue(s) for s in severities], fail_on) is expected


def test_the_check_is_skipped_without_the_program(monkeypatch) -> None:
    monkeypatch.setattr(binary, "find", lambda: None)

    assert TurtleLspCommitCheck().run([Path(TAXONOMY)]) is None


def test_the_check_lints_each_file_and_blocks_from_the_configured_severity(
    monkeypatch, tmp_path
) -> None:
    linted = []
    monkeypatch.setattr(binary, "find", lambda: tmp_path / "turtle-lsp")
    monkeypatch.setattr(commit_check.config, "_config_path", lambda: tmp_path / "quality.json")
    monkeypatch.setattr(
        service,
        "lint_issues",
        lambda f, root, settings=None: linted.append((f, root)) or [_issue("error")],
    )
    files = [tmp_path / "a.ttl", tmp_path / "b.ttl"]

    result = TurtleLspCommitCheck().run(files)

    assert result is not None
    assert [f for f, _ in linted] == files
    assert result.blocks() is True


def test_a_clean_result_does_not_block(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(binary, "find", lambda: tmp_path / "turtle-lsp")
    monkeypatch.setattr(commit_check.config, "_config_path", lambda: tmp_path / "quality.json")
    monkeypatch.setattr(service, "lint_issues", lambda f, root, settings=None: [])

    result = TurtleLspCommitCheck().run([tmp_path / "a.ttl"])

    assert result is not None
    assert result.blocks() is False


def test_showing_the_result_prints_each_finding_and_the_threshold(
    monkeypatch, tmp_path, capsys
) -> None:
    monkeypatch.setattr(binary, "find", lambda: tmp_path / "turtle-lsp")
    monkeypatch.setattr(commit_check.config, "_config_path", lambda: tmp_path / "quality.json")
    issue = {
        "severity": "error",
        "check_id": "syntax",
        "message": "bad [x]",
        "subject": "http://e/A",
    }
    monkeypatch.setattr(service, "lint_issues", lambda f, root, settings=None: [issue])

    result = TurtleLspCommitCheck().run([tmp_path / "a.ttl"])
    assert result is not None
    result.show()

    out = capsys.readouterr().out
    assert "ERROR" in out and "[syntax]" in out and "A: bad [x]" in out
    assert "1 finding(s)" in out and "fail-on: error" in out


def test_showing_a_clean_result_says_so(monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.setattr(binary, "find", lambda: tmp_path / "turtle-lsp")
    monkeypatch.setattr(commit_check.config, "_config_path", lambda: tmp_path / "quality.json")
    monkeypatch.setattr(service, "lint_issues", lambda f, root, settings=None: [])
    result = TurtleLspCommitCheck().run([tmp_path / "a.ttl"])
    assert result is not None
    result.show()
    assert "No issues found" in capsys.readouterr().out
