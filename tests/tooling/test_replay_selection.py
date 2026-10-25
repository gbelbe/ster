"""scripts/replay_selection.py: would the selector have missed a test that a full run fails?"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from tests.support.scripts import load_script

replay = load_script("replay_selection")
footprint = replay.footprint

TEST_A = "tests/test_a.py"
TEST_B = "tests/test_b.py"
STER_A = "ster/a.py"
PYPROJECT = "pyproject.toml"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
NEWEST_FIRST = [
    "dependency pin",
    "tests only",
    "docs only",
    "code with its test",
]  # the repo fixture's commits
ROOT_FILES = {
    "ster/__init__.py": "",
    STER_A: "VALUE = 1\n",
    "ster/b.py": "",
    "tests/__init__.py": "",
    TEST_A: "from ster import a\n",
    TEST_B: "from ster import b\n",
}


def commit(repo: Path, subject: str, files: dict[str, str]) -> str:
    for name, text in files.items():
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    subprocess.run([*GIT, "add", "-A"], cwd=repo, check=True, capture_output=True)
    subprocess.run([*GIT, "commit", "-qm", subject], cwd=repo, check=True, capture_output=True)
    done = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    commit(tmp_path, "root", ROOT_FILES)
    commit(tmp_path, "code with its test", {STER_A: "VALUE = 2\n", TEST_A: "# updated\n"})
    commit(tmp_path, "docs only", {"docs/note.md": "x\n"})
    commit(tmp_path, "tests only", {TEST_B: "# reworded\n"})
    commit(tmp_path, "dependency pin", {PYPROJECT: "[tool]\n"})
    return tmp_path


def sha_of(repo: Path, subject: str) -> str:
    return next(sha for sha, found in replay.history(repo, "HEAD", 10) if found == subject)


class Runner:
    """A stand-in for running pytest: answers with canned failing files and remembers what it was asked."""

    def __init__(self, *answers: set[str]) -> None:
        self.answers = list(answers)
        self.asked: list[list[str]] = []

    def __call__(self, tree: Path, targets: list[str]) -> set[str]:
        self.asked.append(targets)
        return self.answers.pop(0) if self.answers else set()


def test_history_lists_the_commits_newest_first_without_the_root(repo: Path) -> None:
    assert [subject for _, subject in replay.history(repo, "HEAD", 10)] == NEWEST_FIRST


def test_history_stops_after_the_count(repo: Path) -> None:
    assert [subject for _, subject in replay.history(repo, "HEAD", 2)] == [
        "dependency pin",
        "tests only",
    ]


def test_the_source_changes_leave_out_the_tests_that_came_with_them(repo: Path) -> None:
    sha = sha_of(repo, "code with its test")

    assert replay.source_changes(repo, sha) == [("M", STER_A)]


def test_the_parent_gets_the_code_change_but_not_the_test_change(repo: Path) -> None:
    sha = sha_of(repo, "code with its test")

    with replay.parent_with_source(repo, sha) as tree:
        seen = ((tree / STER_A).read_text(), (tree / TEST_A).read_text())
        kept = tree

    assert seen == ("VALUE = 2\n", "from ster import a\n")
    assert not kept.exists()
    listed = subprocess.run(
        ["git", "worktree", "list"], cwd=repo, check=True, capture_output=True, text=True
    )
    assert len(listed.stdout.splitlines()) == 1


def test_a_commit_without_source_changes_leaves_the_parent_as_it_was(repo: Path) -> None:
    sha = sha_of(repo, "tests only")

    with replay.parent_with_source(repo, sha) as tree:
        assert (tree / TEST_B).read_text() == "from ster import b\n"
        assert replay.source_changes(repo, sha) == []


def test_a_document_is_a_source_change_and_is_applied(repo: Path) -> None:
    sha = sha_of(repo, "docs only")

    with replay.parent_with_source(repo, sha) as tree:
        assert (tree / "docs/note.md").read_text() == "x\n"


def test_the_failing_files_are_the_ones_named_by_failed_and_error_lines() -> None:
    report = (
        "FAILED tests/x/test_one.py::test_a - assert 1 == 2\n"
        "FAILED tests/x/test_one.py::test_b\n"
        "ERROR tests/y/test_two.py - ImportError\n"
        "1 failed, 4 passed\n"
    )

    assert replay.failing_files(report) == {"tests/x/test_one.py", "tests/y/test_two.py"}
    assert replay.failing_files("5 passed\n") == set()


def test_a_selection_of_everything_leaves_nothing_out() -> None:
    assert replay.left_out(None, {TEST_A}) == []


def test_the_failing_files_outside_the_selection_are_left_out_sorted() -> None:
    assert replay.left_out([TEST_A], {TEST_B, TEST_A, "tests/c.py"}) == ["tests/c.py", TEST_B]
    assert replay.left_out([TEST_A, TEST_B], {TEST_A}) == []


def test_a_miss_is_confirmed_by_running_the_files_alone(tmp_path: Path) -> None:
    run = Runner({TEST_A, TEST_B}, {TEST_B})

    assert replay.confirmed_misses(tmp_path, [TEST_A], run) == [TEST_B]
    assert run.asked == [replay.EVERYTHING, [TEST_B]]


def test_a_test_that_passes_the_second_time_was_a_flake_not_a_miss(tmp_path: Path) -> None:
    assert replay.confirmed_misses(tmp_path, [TEST_A], Runner({TEST_B}, set())) == []


def test_without_a_miss_nothing_is_run_again(tmp_path: Path) -> None:
    run = Runner({TEST_A})

    assert replay.confirmed_misses(tmp_path, [TEST_A], run) == []
    assert run.asked == [replay.EVERYTHING]


def test_a_commit_is_replayed_without_running_anything_by_default(repo: Path) -> None:
    sha = sha_of(repo, "code with its test")

    result = replay.replay_commit(repo, sha, "code with its test", None)

    assert (result.selected, result.total, result.ran, result.missed) == ([TEST_A], 2, False, [])


def test_a_commit_with_a_source_change_is_run_and_its_misses_are_kept(repo: Path) -> None:
    sha = sha_of(repo, "code with its test")
    run = Runner({TEST_A, TEST_B}, {TEST_B})

    result = replay.replay_commit(repo, sha, "code with its test", run)

    assert (result.ran, result.missed) == (True, [TEST_B])


def test_a_commit_that_only_changes_tests_selects_nothing_and_is_not_run(repo: Path) -> None:
    run = Runner({TEST_A})

    result = replay.replay_commit(repo, sha_of(repo, "tests only"), "tests only", run)

    assert (result.selected, result.ran, run.asked) == ([], False, [])


def test_a_commit_the_selector_cannot_place_selects_everything_and_misses_nothing(
    repo: Path,
) -> None:
    run = Runner({TEST_A, TEST_B}, {TEST_A})

    result = replay.replay_commit(repo, sha_of(repo, "dependency pin"), "pin", run)

    assert (result.selected, result.ran, result.missed) == (None, True, [])


def test_the_summary_counts_commits_by_how_the_selection_went() -> None:
    results = [
        replay.Replay("a", "x", None, 10),
        replay.Replay("b", "x", ["t"], 10),
        replay.Replay("c", "x", ["t", "u", "v"], 10, ran=True, missed=["w"]),
    ]

    assert replay.summarize(results) == {
        "commits": 3,
        "selected_everything": 1,
        "narrowed": 2,
        "median_selected_fraction": 0.2,
        "full_runs": 1,
        "missed": 1,
    }


def test_the_summary_of_nothing_narrowed_has_no_median() -> None:
    assert replay.summarize([replay.Replay("a", "x", None, 10)])["median_selected_fraction"] is None
    assert replay.summarize([])["commits"] == 0


def test_the_report_shows_each_commit_its_size_and_its_misses() -> None:
    results = [
        replay.Replay("0123456789", "pin", None, 10),
        replay.Replay("abcdefabcd", "code", ["t", "u"], 10, ran=True, missed=[TEST_B]),
    ]

    report = replay.render(results, replay.summarize(results))

    assert report.splitlines()[:3] == [
        "01234567        ALL  pin",
        "abcdefab       2/10  code",
        f"          MISSED {TEST_B}",
    ]
    assert "missed: 1" in report


def test_the_command_reports_without_running_and_succeeds(repo: Path, capsys) -> None:
    assert replay.main(["--root", str(repo), "--ref", "HEAD", "--json"]) == 0

    out = json.loads(capsys.readouterr().out)
    assert out["summary"]["commits"] == len(NEWEST_FIRST)
    assert [r["subject"] for r in out["replays"]] == NEWEST_FIRST


def test_the_command_fails_when_a_full_run_finds_a_miss(repo: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(replay, "run_suite", lambda tree, targets: {TEST_A, TEST_B})
    base = ["--root", str(repo), "--ref", "HEAD", "--run"]

    assert (
        replay.main([*base, "--commits", "1"]) == 0
    )  # the pin selects everything: nothing to miss
    assert (
        replay.main([*base, "--commits", "4"]) == 1
    )  # code that reaches test_a only; test_b fails too
    assert "MISSED" in capsys.readouterr().out


def test_the_suite_run_returns_the_failing_files(tmp_path: Path) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_ok.py").write_text("def test_ok():\n    assert True\n")
    (tmp_path / "tests/test_bad.py").write_text("def test_bad():\n    assert False\n")

    assert replay.run_suite(tmp_path, ["tests"]) == {"tests/test_bad.py"}
    assert replay.run_suite(tmp_path, ["tests/test_ok.py"]) == set()
