"""scripts/pytest_targets.sh: which tests a quick run executes, and how ci.sh --fast uses it."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.support.scripts import SCRIPTS

SCRIPT = SCRIPTS / "pytest_targets.sh"
CI = SCRIPTS / "ci.sh"
EVERY_TEST = ["tests/"]
PICKED = "tests/git/test_a.py\ntests/query/test_b.py\n"


def targets(selector: str) -> tuple[list[str], str]:
    """The PYTEST_TARGETS a selector command line leaves behind, and what was written to stderr."""
    show = 'source "$SCRIPT"; pytest_targets; for t in "${PYTEST_TARGETS[@]}"; do echo "$t"; done'
    done = subprocess.run(
        ["bash", "-c", show],
        env={"SCRIPT": str(SCRIPT), "SELECT_CMD": selector, "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.splitlines(), done.stderr


def test_the_files_the_selector_names_are_the_ones_run(tmp_path: Path) -> None:
    answer = tmp_path / "answer.txt"
    answer.write_text(PICKED)

    assert targets(f"cat {answer}") == (["tests/git/test_a.py", "tests/query/test_b.py"], "")


def test_a_selector_that_cannot_narrow_runs_every_test() -> None:
    assert targets("echo ALL") == (EVERY_TEST, "")


def test_no_affected_test_runs_nothing() -> None:
    assert targets("true") == ([], "")


def test_a_selector_that_fails_runs_every_test_and_says_so() -> None:
    assert targets("false") == (
        EVERY_TEST,
        "the test selector failed: running every test\n",
    )


def test_a_selector_that_names_one_file_runs_that_file() -> None:
    assert targets("echo tests/git/test_a.py")[0] == ["tests/git/test_a.py"]


@pytest.mark.parametrize(
    "needle",
    [
        'source "$(dirname "${BASH_SOURCE[0]}")/pytest_targets.sh"',
        "--all-tests) ALL_TESTS=1",
        "--fast --all-tests",
        "no test can be affected by this change",
    ],
)
def test_the_quick_gate_uses_the_selector_and_can_be_told_not_to(needle: str) -> None:
    assert needle in CI.read_text()


def test_the_full_gate_still_runs_every_test() -> None:
    text = CI.read_text()
    full = text[text.index("else\n  uv run pytest tests/ -q") :]

    assert full.startswith("else\n  uv run pytest tests/ -q --tb=short -n auto")
    assert "--cov=ster" in full.split("fi\n", 1)[0]
