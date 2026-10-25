"""The merge train: the order of the open PRs and the chore of keeping them mergeable."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

import pr_train  # noqa: E402
from pr_train import (
    Pr,
    Standing,
    blockers,
    failing,
    merge_order,
    parent_of,
    parse_pr,
    union_baseline,
    waiting,
)  # noqa: E402

META = "__meta__"
FINGERPRINT = "diff_fingerprint"
KEY_A, KEY_B, KEY_C = "a.py::g", "b.py::f", "c.py::h"
PARENT_BRANCH = "branch-1"
DECLARED_PARENT = 41


FUTURE = "2999-01-01T00:00:00Z"
USAGE_ERROR = 2  # argparse exits with 2 on a command line it refuses


def pr(number, base="main", head=None, body="", **rest):
    return Pr(number, f"title {number}", base, head or f"branch-{number}", body, Standing(**rest))


def numbers(prs):
    return [p.number for p in prs]


def test_a_pr_is_read_from_what_gh_lists():
    raw = {
        "number": 7, "title": "t", "baseRefName": "main", "headRefName": "h",
        "body": None, "isDraft": True, "reviewDecision": "REVIEW_REQUIRED",
        "statusCheckRollup": [
            {"name": "Lint", "conclusion": "SUCCESS"},
            {"context": "Sonar", "state": "FAILURE"},
            {"name": "Test", "conclusion": ""},
        ],
    }  # fmt: skip
    read = parse_pr(raw)
    assert (read.number, read.body) == (7, "")
    assert (read.standing.draft, read.standing.review) == (True, "REVIEW_REQUIRED")
    assert read.standing.checks == {"Lint": "SUCCESS", "Sonar": "FAILURE", "Test": ""}


def test_a_declared_parent_is_read_from_the_body():
    assert pr(2, body=f"text\n\nStacked-On: #{DECLARED_PARENT}\n").stacked_on == DECLARED_PARENT
    assert pr(2, body="no marker").stacked_on is None


def test_the_parent_is_the_pr_whose_branch_is_the_base():
    parent, child = pr(1), pr(2, base=PARENT_BRANCH)
    assert parent_of(child, [parent, child]) is parent
    assert parent_of(parent, [parent, child]) is None


def test_the_parent_can_be_declared_when_the_base_is_main():
    parent, child = pr(1), pr(2, body="Stacked-On: #1")
    assert parent_of(child, [parent, child]) is parent


def test_a_declared_parent_that_is_no_longer_open_is_no_parent():
    assert parent_of(pr(2, body="Stacked-On: #1"), [pr(2)]) is None


def test_parents_come_before_their_children_and_the_rest_by_number():
    prs = [pr(5, base="branch-3"), pr(3), pr(4), pr(2, body="Stacked-On: #5")]
    assert numbers(merge_order(prs)) == [3, 4, 5, 2]


def test_prs_that_stand_on_each_other_cannot_be_ordered():
    with pytest.raises(ValueError, match="#1, #2"):
        merge_order([pr(1, base="branch-2"), pr(2, base=PARENT_BRANCH)])


def test_failing_and_waiting_checks_are_told_apart_from_green_ones():
    checks = {
        "a": "SUCCESS",
        "b": "FAILURE",
        "c": "",
        "d": "SKIPPED",
        "e": "CANCELLED",
        "f": "NEUTRAL",
    }
    one = pr(1, checks=checks)
    assert failing(one) == ["b", "e"]
    assert waiting(one) == ["c"]


def test_what_stands_in_the_way_is_named():
    parent = pr(1)
    child = pr(
        2,
        base=PARENT_BRANCH,
        draft=True,
        review="CHANGES_REQUESTED",
        checks={"x": "FAILURE", "y": ""},
    )
    assert blockers(child, [parent, child]) == [
        "failing: x", "running: y", "draft", "merge #1 first", "changes requested",
    ]  # fmt: skip
    assert blockers(parent, [parent, child]) == []


def test_two_edits_of_the_mutation_baseline_keep_every_function_and_the_newer_fingerprint():
    ours = json.dumps({META: {FINGERPRINT: "old"}, KEY_B: 50.0, KEY_A: 90.0})
    theirs = json.dumps({META: {FINGERPRINT: "new"}, KEY_B: 70.0, KEY_C: 100.0})
    merged = json.loads(union_baseline(ours, theirs))
    assert merged == {META: {FINGERPRINT: "new"}, KEY_A: 90.0, KEY_B: 70.0, KEY_C: 100.0}
    assert list(merged) == [META, KEY_A, KEY_B, KEY_C]


def test_the_script_is_a_command():
    assert callable(pr_train.main)


def test_a_pr_nobody_touched_for_a_while_is_left_alone():
    fresh = pr(1, updated=FUTURE)
    stale = pr(2, updated="2000-01-01T00:00:00Z")
    assert pr_train.is_recent(fresh, 14)
    assert not pr_train.is_recent(stale, 14)
    assert pr_train.is_recent(stale, 0)
    assert pr_train.is_recent(pr(3), 14)


def _git(*args):
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True, capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip


def _commit(name):
    Path(name).write_text(name)
    _git("add", name)
    _git("commit", "-q", "-m", name)
    return _git("rev-parse", "HEAD")


def test_a_child_knows_the_parent_that_was_squashed_away(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _git("init", "-q", "-b", "main")
    _commit("base")
    _git("checkout", "-q", "-b", "parent")
    first = _commit("parent-1")
    parent_head = _commit("parent-2")
    _git("checkout", "-q", "-b", "child")
    _commit("child-1")
    _git("checkout", "-q", "main")
    _commit("squash of the parent")
    for branch in ("main", "parent", "child"):
        _git("update-ref", f"refs/remotes/origin/{branch}", branch)

    heads = [first, parent_head, "0" * 40]
    assert pr_train.left_behind_parent("child", heads) == parent_head
    assert pr_train.left_behind_parent("child", ["0" * 40]) is None
    assert pr_train.left_behind_parent("child", []) is None


def test_only_takes_pr_numbers_with_or_without_spaces():
    assert pr_train.parse_only("413,414") == frozenset({413, 414})
    assert pr_train.parse_only(" 7 , 8 ,") == frozenset({7, 8})


@pytest.mark.parametrize("text", ["", ",", "abc", "1,x", "#4"])
def test_only_refuses_what_is_not_a_pr_number(text):
    with pytest.raises(argparse.ArgumentTypeError):
        pr_train.parse_only(text)


def test_a_named_pr_is_selected_and_the_others_are_not():
    only = frozenset({2})

    assert pr_train.is_selected(pr(2), only)
    assert not pr_train.is_selected(pr(3), only)


def test_with_all_every_pr_is_selected():
    assert pr_train.is_selected(pr(3), None)


def test_sync_refuses_to_run_without_saying_which_prs(capsys):
    with pytest.raises(SystemExit) as stopped:
        pr_train.main(["sync", "--author", "someone"])

    assert stopped.value.code == USAGE_ERROR
    assert "--only" in capsys.readouterr().err


def test_only_and_all_cannot_be_given_together():
    with pytest.raises(SystemExit):
        pr_train.main(["sync", "--only", "1", "--all"])


def test_sync_leaves_a_pr_it_was_not_told_about_untouched(monkeypatch, capsys):
    mine, theirs = pr(1, updated=FUTURE), pr(2, updated=FUTURE)
    touched = []
    monkeypatch.setattr(pr_train, "git", lambda *args, **kwargs: "")
    monkeypatch.setattr(pr_train, "open_prs", lambda _author: [mine, theirs])
    monkeypatch.setattr(pr_train, "sync_pr", lambda one, *_a: touched.append(one.number) or "done")

    code = pr_train.sync("someone", False, 14, frozenset({1}))

    assert code == 0
    assert touched == [1]
    assert "#2    not named by --only" in capsys.readouterr().out
