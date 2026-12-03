"""BDD step definitions for tests/features/git/commit_check.feature."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import ask
from ster.git.manager import GitManager
from ster.plugins.turtle_lsp import binary
from ster.plugins.turtle_lsp.commit_check import TurtleLspCommitCheck

scenarios("../../features/git/commit_check.feature")

YES = "yes"
SKOS_ERRORS = (
    "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n"
    "<urn:c> a skos:Concept ;\n"
    '  skos:prefLabel "One"@en ;\n'
    '  skos:prefLabel "Uno"@en .\n'
)


class Finding:
    """What a fake check found; it counts how often the user was shown it."""

    def __init__(self, blocking: bool) -> None:
        self.blocking, self.shown = blocking, 0

    def blocks(self) -> bool:
        return self.blocking

    def show(self) -> None:
        self.shown += 1


class FakeCheck:
    def __init__(self, finding: Finding) -> None:
        self.finding = finding

    def run(self, files: list[Path]) -> Finding:
        return self.finding


@pytest.fixture
def world(tmp_path: Path) -> SimpleNamespace:
    taxonomy = tmp_path / "vocab.ttl"
    taxonomy.write_text(SKOS_ERRORS, encoding="utf-8")
    return SimpleNamespace(
        taxonomy=taxonomy, repo=tmp_path, check=None, finding=None, git_calls=[], confirmations=0
    )


@given("staged changes in a linked repository")  # noqa: V103
def staged(world: SimpleNamespace) -> None:
    return None


@given("the manager was given no check")  # noqa: V103
def no_check(world: SimpleNamespace) -> None:
    world.check = None


@given("the manager was given a check that finds something blocking")  # noqa: V103
def blocking_check(world: SimpleNamespace) -> None:
    world.finding = Finding(blocking=True)
    world.check = FakeCheck(world.finding)


@given("the manager was given a check that finds only a warning")  # noqa: V103
def warning_check(world: SimpleNamespace) -> None:
    world.finding = Finding(blocking=False)
    world.check = FakeCheck(world.finding)


@given(parsers.parse("the lint is {state} and the file has a duplicate label"))  # noqa: V103
def plugin_check(world: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, state: str) -> None:
    if state == "active":  # the program is the one on this machine, or the one a test names
        assert binary.find() is not None, "turtle-lsp is needed for this scenario"
    else:
        monkeypatch.setattr(binary, "find", lambda: None)
    world.check = TurtleLspCommitCheck()


def commit(world: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, answer: str) -> None:
    mgr = GitManager(world.taxonomy, commit_check=world.check)
    mgr._cfg = {"repo_path": str(world.repo)}

    def confirm(*args, **kwargs) -> bool:
        world.confirmations += 1
        return answer == YES

    def git(*args, **kwargs):
        world.git_calls.append(args[0])
        return MagicMock(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(ask, "confirm", confirm)
    monkeypatch.setattr(ask, "text", lambda *a, **k: "Update vocabulary")
    with (
        patch.object(mgr, "has_staged_changes", return_value=True),
        patch("ster.git.manager._subprocess._git", side_effect=git),
    ):
        mgr.commit_and_push()


@when("the user commits")  # noqa: V103
def user_commits(world: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    commit(world, monkeypatch, "yes")


@when(parsers.parse('the user commits and answers "{answer}" to commit anyway'))  # noqa: V103
def user_commits_and_answers(
    world: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, answer: str
) -> None:
    commit(world, monkeypatch, answer)


@then(parsers.parse("the commit was {outcome}"))  # noqa: V103
def made_or_not(world: SimpleNamespace, outcome: str) -> None:
    assert ("commit" in world.git_calls) == (outcome == "made")


@then("the user was not asked to confirm")  # noqa: V103
def not_asked(world: SimpleNamespace) -> None:
    assert world.confirmations == 0


@then(parsers.parse("the findings were shown {times:d} time(s)"))  # noqa: V103
def shown(world: SimpleNamespace, times: int) -> None:
    assert world.finding.shown == times
