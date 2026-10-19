"""The commit check as the git manager sees it, and the semanticlint plugin as one such check.

The manager is given a check (or none) and asks it three things: run on the file, does what it found
block the commit, show it. It names no plugin, so these tests need none: a few lines of fake do.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ster import ask
from ster.git.manager import GitManager
from ster.plugins import semanticlint
from ster.plugins.semanticlint import config, runner
from ster.plugins.semanticlint.commit_check import SemanticlintCommitCheck

TAXONOMY = "vocab.ttl"
FOUND = ["a violation"]
THRESHOLD = "error"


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


# -- the semanticlint plugin as a commit check -----------------------------------


def test_the_plugin_check_is_skipped_when_the_plugin_is_inactive(monkeypatch) -> None:
    monkeypatch.setattr(semanticlint, "is_active", lambda: False)

    assert SemanticlintCommitCheck().run([Path(TAXONOMY)]) is None


def test_the_plugin_check_lints_the_files_with_its_own_config(monkeypatch) -> None:
    linted = {}
    monkeypatch.setattr(semanticlint, "is_active", lambda: True)
    monkeypatch.setattr(config, "build_check_config", lambda: "the config")
    monkeypatch.setattr(config, "fail_on_severity", lambda: THRESHOLD)

    def lint(files, cfg):
        linted.update(files=files, cfg=cfg)
        return FOUND

    monkeypatch.setattr(runner, "lint_files", lint)

    result = SemanticlintCommitCheck().run([Path(TAXONOMY)])

    assert result is not None
    assert linted == {"files": [Path(TAXONOMY)], "cfg": "the config"}


def test_the_plugin_result_blocks_and_shows_through_the_runner(monkeypatch) -> None:
    seen = {}
    monkeypatch.setattr(semanticlint, "is_active", lambda: True)
    monkeypatch.setattr(config, "build_check_config", lambda: None)
    monkeypatch.setattr(config, "fail_on_severity", lambda: THRESHOLD)
    monkeypatch.setattr(runner, "lint_files", lambda files, cfg: FOUND)
    monkeypatch.setattr(
        runner,
        "has_blocking_violations",
        lambda found, fail_on: seen.update(blocks=(found, fail_on)) or True,
    )
    monkeypatch.setattr(
        runner, "display_violations", lambda found, fail_on: seen.update(show=(found, fail_on))
    )
    result = SemanticlintCommitCheck().run([Path(TAXONOMY)])

    assert result.blocks() is True
    result.show()

    assert seen == {"blocks": (FOUND, THRESHOLD), "show": (FOUND, THRESHOLD)}
