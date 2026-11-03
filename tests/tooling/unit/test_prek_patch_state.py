"""scripts/prek-patch-state.sh: which leftover prek stash patches still matter to this tree.

A patch whose changes are already in the working tree would change nothing if replayed, so the
local gate does not stop for it; a patch that would change the tree, or that belongs to another
project, still stops it.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "prek-patch-state.sh"
BEFORE, AFTER = "one\n", "two\n"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def state(repo: Path, patches: Path) -> list[str]:
    done = subprocess.run(
        ["bash", str(SCRIPT), str(patches)], cwd=repo, capture_output=True, text=True, check=True
    )
    return done.stdout.splitlines()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    (root / "a.txt").write_text(BEFORE)
    git(root, "add", "a.txt")
    git(root, "commit", "-q", "-m", "first")
    return root


@pytest.fixture
def patches(tmp_path: Path) -> Path:
    directory = tmp_path / "patches"
    directory.mkdir()
    return directory


def stash_patch(repo: Path, patches: Path, name: str) -> Path:
    """The patch prek would leave behind for an edit of a.txt, with the edit then undone."""
    (repo / "a.txt").write_text(AFTER)
    patch = patches / name
    patch.write_text(git(repo, "diff"))
    (repo / "a.txt").write_text(BEFORE)
    return patch


def test_a_patch_that_would_change_this_tree_is_stale(repo, patches) -> None:
    patch = stash_patch(repo, patches, "1-mine.patch")

    assert state(repo, patches) == [f"stale:{patch}"]


def test_a_patch_whose_changes_are_already_in_the_tree_is_ignored(repo, patches) -> None:
    patch = stash_patch(repo, patches, "1-mine.patch")
    (repo / "a.txt").write_text(AFTER)

    assert state(repo, patches) == [f"already:{patch}"]


def test_a_patch_from_another_project_is_stale(repo, patches) -> None:
    other = patches / "2-other.patch"
    other.write_text(
        "diff --git a/elsewhere.txt b/elsewhere.txt\n"
        "--- a/elsewhere.txt\n+++ b/elsewhere.txt\n@@ -1 +1 @@\n-x\n+y\n"
    )

    assert state(repo, patches) == [f"stale:{other}"]


def test_each_patch_is_judged_on_its_own(repo, patches) -> None:
    applied = stash_patch(repo, patches, "1-applied.patch")
    other = patches / "2-other.patch"
    other.write_text("diff --git a/b.txt b/b.txt\n--- a/b.txt\n+++ b/b.txt\n@@ -1 +1 @@\n-x\n+y\n")
    (repo / "a.txt").write_text(AFTER)

    assert state(repo, patches) == [f"already:{applied}", f"stale:{other}"]


def test_no_patches_means_no_lines(repo, patches) -> None:
    assert state(repo, patches) == []
