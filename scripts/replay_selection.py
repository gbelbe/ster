#!/usr/bin/env python3
"""Replay the test selector over past commits: would it ever have missed a test that fails?

    python scripts/replay_selection.py [--ref origin/main] [--commits 50] [--run] [--json]

For each of the last commits on *ref* (first parent), this builds the state "the parent, plus only the
commit's changes outside tests/": the code change without the test changes that came with it. Then it
asks ``import_footprint.py select`` which test files that code change can affect. With ``--run`` it also
runs the full suite on that state and reports every failing test file the selection left out: a test the
change really broke, and the selector did not point at. A file that fails is run again alone first, so
a flaky test is not counted as a miss. Exit status 1 when any file was missed.

Without ``--run`` it only reports how narrow the selection is (fast: no test is run). The full run takes
as long as the suite, once per commit with a source change: meant for the nightly job and for a check
before the selector is trusted with something new.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import import_footprint as footprint

SOURCE_ONLY = ["--", ".", ":(exclude)tests"]  # a pathspec: everything but the tests
FAILED_LINE = re.compile(r"^(?:FAILED|ERROR) (\S+?\.py)", re.MULTILINE)
PYTEST = ["-m", "pytest", "-q", "--tb=no", "-rfE", "-n", "auto", "-p", "no:cacheprovider"]
EVERYTHING = ["tests"]

Runner = Callable[
    [Path, list[str]], set[str]
]  # a checkout and what to run -> the failing test files


@dataclass
class Replay:
    commit: str
    subject: str
    selected: list[str] | None  # None: every test (the selector could not narrow)
    total: int  # test files in the replayed state
    ran: bool = False
    missed: list[str] = field(default_factory=list)


def history(root: Path, ref: str, count: int) -> list[tuple[str, str]]:
    """The last *count* commits on *ref* that have a parent, newest first, as (sha, subject)."""
    out = footprint.git(root, "log", "--first-parent", f"-n{count}", "--format=%H\t%P\t%s", ref)
    rows = [line.split("\t", 2) for line in out.splitlines()]
    return [(sha, subject) for sha, parents, subject in rows if parents]


def source_changes(root: Path, commit: str) -> list[footprint.Change]:
    """What *commit* changed outside tests/."""
    status = footprint.git(root, "diff", "--name-status", "-M", f"{commit}^", commit, *SOURCE_ONLY)
    return footprint.parse_changes(status, "")


@contextmanager
def parent_with_source(root: Path, commit: str) -> Iterator[Path]:
    """A checkout of the parent of *commit* with only the commit's changes outside tests/ applied."""
    with tempfile.TemporaryDirectory() as scratch:
        tree = Path(scratch) / "tree"
        footprint.git(root, "worktree", "add", "--detach", "-q", str(tree), f"{commit}^")
        try:
            patch = footprint.git(
                root, "diff", "--binary", "-M", f"{commit}^", commit, *SOURCE_ONLY
            )
            if patch:
                footprint.git(tree, "apply", "--binary", "-", stdin=patch)
            yield tree
        finally:
            footprint.git(root, "worktree", "remove", "--force", str(tree))


def failing_files(report: str) -> set[str]:
    """The test files named by the FAILED and ERROR lines of a pytest short summary."""
    return set(FAILED_LINE.findall(report))


def run_suite(tree: Path, targets: list[str]) -> set[str]:
    """Run *targets* in *tree*, importing ster from there, and return the failing test files."""
    env = {**os.environ, "PYTHONPATH": str(tree)}
    proc = subprocess.run(
        [sys.executable, *PYTEST, *targets], cwd=tree, env=env, capture_output=True, text=True
    )
    return failing_files(proc.stdout)


def left_out(selected: list[str] | None, failed: set[str]) -> list[str]:
    """The failing files the selection did not name; selecting every test leaves none out."""
    return [] if selected is None else sorted(failed - set(selected))


def confirmed_misses(tree: Path, selected: list[str] | None, run: Runner) -> list[str]:
    """The files a full run fails that the selection left out and that still fail when run alone."""
    first = left_out(selected, run(tree, EVERYTHING))
    return left_out(selected, run(tree, first)) if first else []


def replay_commit(root: Path, commit: str, subject: str, run: Runner | None) -> Replay:
    changes = source_changes(root, commit)
    with parent_with_source(root, commit) as tree:
        built = footprint.Tree.load(tree, "HEAD")
        replay = Replay(commit, subject, footprint.select(changes, built), len(built.reaches))
        if run is not None and changes:
            replay.ran = True
            replay.missed = confirmed_misses(tree, replay.selected, run)
    return replay


def summarize(replays: list[Replay]) -> dict:
    """How often the selection narrowed, by how much, and what a full run found it had missed."""
    narrowed = [r for r in replays if r.selected is not None and r.total]
    fractions = [len(r.selected or []) / r.total for r in narrowed]
    return {
        "commits": len(replays),
        "selected_everything": sum(1 for r in replays if r.selected is None),
        "narrowed": len(narrowed),
        "median_selected_fraction": round(statistics.median(fractions), 2) if fractions else None,
        "full_runs": sum(1 for r in replays if r.ran),
        "missed": sum(len(r.missed) for r in replays),
    }


def render(replays: list[Replay], summary: dict) -> str:
    lines = []
    for r in replays:
        size = "ALL" if r.selected is None else f"{len(r.selected)}/{r.total}"
        lines.append(f"{r.commit[:8]}  {size:>9}  {r.subject}")
        lines += [f"          MISSED {name}" for name in r.missed]
    lines.append("")
    lines += [f"{key.replace('_', ' ')}: {value}" for key, value in summary.items()]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--ref", default="origin/main", help="the branch whose last commits are replayed"
    )
    parser.add_argument("--commits", type=int, default=50, help="how many commits back")
    parser.add_argument(
        "--run", action="store_true", help="also run the full suite on each replayed state"
    )
    parser.add_argument(
        "--json", action="store_true", help="print the replays and the summary as JSON"
    )
    args = parser.parse_args(argv)
    runner = run_suite if args.run else None
    replays = [
        replay_commit(args.root, sha, subject, runner)
        for sha, subject in history(args.root, args.ref, args.commits)
    ]
    summary = summarize(replays)
    if args.json:
        print(json.dumps({"summary": summary, "replays": [vars(r) for r in replays]}))
    else:
        print(render(replays, summary))
    return 1 if summary["missed"] else 0


if __name__ == "__main__":
    sys.exit(main())
