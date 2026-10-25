#!/usr/bin/env python3
"""The open pull requests as one merge train: what order to merge them in, and keeping them mergeable.

    python scripts/pr_train.py status            # the order, and what stands in the way of each
    python scripts/pr_train.py sync --only 413,414 [--dry-run]  # rebase those PRs onto what they stand on, push
    python scripts/pr_train.py sync --all [--dry-run]           # every recent PR of the author (see below)

``main`` requires a branch to be up to date and history to be linear, so every merge makes each other
open PR out of date, and a squash merge of a parent leaves its children carrying commits that are no
longer there. Both are the same chore: rebase the child onto what the parent became. ``sync`` does that
chore for every PR, parents first, so the train can be merged in the printed order with nothing to do
in between.

A PR declares what it stands on with ``Stacked-On: #N`` in its body, or by having that PR's branch as
its base. The merged parent's last head commit marks where the child's own commits begin.

``sync`` pushes to the branches it rebases, so it names them: ``--only`` for the PRs you mean, ``--all`` for every
recent PR of the author, other sessions' included. Plain ``sync`` is refused.

Needs ``git`` (with the repository's ``origin``) and an authenticated ``gh``. Nothing is pushed in
``--dry-run``; a conflict that is not a known, mechanical one is reported and left alone.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

MAIN = "main"
BASELINE = ".mutation-baseline.json"
STACKED_ON = re.compile(r"^Stacked-On:\s*#(\d+)", re.MULTILINE)
GATE = re.compile(r"Quality Gate (passed|failed)", re.IGNORECASE)
PR_FIELDS = (
    "number,title,baseRefName,headRefName,body,isDraft,reviewDecision,statusCheckRollup,updatedAt"
)
GREEN = {"SUCCESS", "SKIPPED", "NEUTRAL"}


@dataclass(frozen=True)
class Standing:
    """Where a PR is in review and in CI, as opposed to what it changes."""

    draft: bool = False
    review: str = ""
    checks: dict[str, str] = field(default_factory=dict)
    updated: str = ""


@dataclass(frozen=True)
class Pr:
    number: int
    title: str
    base: str
    head: str
    body: str = ""
    standing: Standing = field(default_factory=Standing)

    @property
    def stacked_on(self) -> int | None:
        found = STACKED_ON.search(self.body)
        return int(found.group(1)) if found else None


def parse_pr(raw: dict) -> Pr:
    checks = {
        (c.get("name") or c.get("context") or "?"): (c.get("conclusion") or c.get("state") or "")
        for c in raw.get("statusCheckRollup") or []
    }
    return Pr(
        number=raw["number"],
        title=raw["title"],
        base=raw["baseRefName"],
        head=raw["headRefName"],
        body=raw.get("body") or "",
        standing=Standing(
            draft=bool(raw.get("isDraft")),
            review=raw.get("reviewDecision") or "",
            checks=checks,
            updated=raw.get("updatedAt") or "",
        ),
    )


def parent_of(pr: Pr, prs: list[Pr]) -> Pr | None:
    """The open PR this one stands on, or None when it stands on main (or on a parent already merged)."""
    by_head = {p.head: p for p in prs}
    if pr.base in by_head:
        return by_head[pr.base]
    declared = {p.number: p for p in prs}
    return declared.get(pr.stacked_on) if pr.stacked_on else None


def merge_order(prs: list[Pr]) -> list[Pr]:
    """Parents before their children; otherwise by number, so the order is the same every time."""
    ordered: list[Pr] = []
    pending = sorted(prs, key=lambda p: p.number)
    while pending:
        placed = {p.number for p in ordered}
        ready = [
            p for p in pending if (parent := parent_of(p, prs)) is None or parent.number in placed
        ]
        if not ready:  # a cycle cannot be ordered: say so rather than loop
            raise ValueError(
                "PRs stand on each other: " + ", ".join(f"#{p.number}" for p in pending)
            )
        ordered.append(ready[0])
        pending.remove(ready[0])
    return ordered


def failing(pr: Pr) -> list[str]:
    return sorted(
        name for name, conclusion in pr.standing.checks.items() if conclusion not in GREEN | {""}
    )


def waiting(pr: Pr) -> list[str]:
    return sorted(name for name, conclusion in pr.standing.checks.items() if conclusion == "")


# ── git and gh ──────────────────────────────────────────────────────────────


def run(*cmd: str, check: bool = True, input_text: str | None = None) -> str:
    done = subprocess.run(cmd, capture_output=True, text=True, input=input_text, check=False)
    if check and done.returncode:
        raise RuntimeError(f"{' '.join(cmd)}\n{done.stderr.strip() or done.stdout.strip()}")
    return done.stdout.strip() if done.returncode == 0 else ""


def git(*args: str, check: bool = True) -> str:
    return run("git", *args, check=check)


def succeeds(*cmd: str) -> bool:
    return subprocess.run(cmd, capture_output=True, check=False).returncode == 0


def open_prs(author: str) -> list[Pr]:
    out = run(
        "gh", "pr", "list", "--author", author, "--state", "open", "--limit", "100",
        "--json", PR_FIELDS,
    )  # fmt: skip
    return [parse_pr(raw) for raw in json.loads(out)]


def merged_head(number: int) -> str | None:
    out = run("gh", "pr", "view", str(number), "--json", "state,headRefOid", check=False)
    data = json.loads(out) if out else {}
    return data.get("headRefOid") if data.get("state") == "MERGED" else None


def sonar_gate(number: int) -> str:
    out = run("gh", "pr", "view", str(number), "--json", "comments", check=False)
    for comment in reversed(json.loads(out).get("comments", [])) if out else []:
        found = GATE.search(comment.get("body", ""))
        if found:
            return found.group(1).lower()
    return "-"


def conflicts_with(branch: str, other: str) -> bool:
    """True when merging *branch* into *other* cannot be done without a person."""
    return not succeeds("git", "merge-tree", "--write-tree", f"origin/{other}", f"origin/{branch}")


def behind_main(branch: str) -> int:
    return int(git("rev-list", "--count", f"origin/{branch}..origin/{MAIN}", check=False) or 0)


# ── status ──────────────────────────────────────────────────────────────────


def blockers(pr: Pr, prs: list[Pr]) -> list[str]:
    found = [f"failing: {name}" for name in failing(pr)]
    found += [f"running: {name}" for name in waiting(pr)]
    if pr.standing.draft:
        found.append("draft")
    if (parent := parent_of(pr, prs)) is not None:
        found.append(f"merge #{parent.number} first")
    if pr.standing.review == "CHANGES_REQUESTED":
        found.append("changes requested")
    return found


def status_table(prs: list[Pr]) -> str:
    rows = [
        "| # | PR | on | behind main | conflicts | sonar | needs |",
        "|--:|----|----|--:|--|--|-------|",
    ]
    for position, pr in enumerate(merge_order(prs), start=1):
        parent = parent_of(pr, prs)
        on = f"#{parent.number}" if parent else MAIN
        needs = "; ".join(blockers(pr, prs)) or "ready (needs a review)"
        clash = "YES" if conflicts_with(pr.head, parent.head if parent else MAIN) else "no"
        rows.append(
            f"| {position} | #{pr.number} {pr.title[:60]} | {on} | {behind_main(pr.head)} "
            f"| {clash} | {sonar_gate(pr.number)} | {needs} |"
        )
    return "\n".join(rows)


# ── sync ────────────────────────────────────────────────────────────────────


def union_baseline(ours: str, theirs: str) -> str:
    """Two edits of the mutation baseline: every function score from both, the fingerprint of the newer."""
    merged = {**json.loads(ours), **json.loads(theirs)}
    body = {k: v for k, v in merged.items() if k != "__meta__"}
    result = {"__meta__": merged.get("__meta__", {}), **dict(sorted(body.items()))}
    return json.dumps(result, indent=2) + "\n"


def resolve_known_conflicts() -> bool:
    """Settle the conflicts that are mechanical; False when one needs a person."""
    conflicted = git("diff", "--name-only", "--diff-filter=U").splitlines()
    if not conflicted or set(conflicted) != {BASELINE}:
        return False
    merged = union_baseline(git("show", f":2:{BASELINE}"), git("show", f":3:{BASELINE}"))
    Path(BASELINE).write_text(merged)
    git("add", BASELINE)
    return True


def rebase(branch: str, target: str, upstream: str | None) -> str:
    """Rebase *branch* onto *target*; 'done', or 'conflict' with the rebase left aborted."""
    sign = ["-S"] if git("config", "--get", "user.signingkey", check=False) else []
    args = (
        ["rebase", *sign, "--onto", target, upstream, branch]
        if upstream
        else ["rebase", *sign, target, branch]
    )
    if succeeds("git", *args):
        return "done"
    while resolve_known_conflicts():
        if succeeds("env", "GIT_EDITOR=true", "git", "rebase", "--continue"):
            return "done"
    git("rebase", "--abort", check=False)
    return "conflict"


def merged_heads(limit: int = 30) -> list[str]:
    out = run(
        "gh", "pr", "list", "--state", "merged", "--limit", str(limit), "--json", "headRefOid"
    )
    return [entry["headRefOid"] for entry in json.loads(out)]


def is_ancestor(commit: str, of: str) -> bool:
    return succeeds("git", "merge-base", "--is-ancestor", commit, of)


def left_behind_parent(branch: str, heads: list[str]) -> str | None:
    """The last head of a merged PR this branch still carries and main does not: its parent, squashed away.

    A child whose parent was squash-merged has the parent's commits in its history, and main has only
    their squash, so those commits would come back as conflicts. The newest such head is where the
    child's own commits begin.
    """
    carried = [
        h
        for h in heads
        if is_ancestor(h, f"origin/{branch}") and not is_ancestor(h, f"origin/{MAIN}")
    ]
    return next(
        (h for h in carried if not any(o != h and is_ancestor(h, o) for o in carried)), None
    )


def target_and_upstream(pr: Pr, prs: list[Pr]) -> tuple[str, str | None]:
    """What the PR must stand on, and the commit below its own (None: everything not in the target)."""
    parent = parent_of(pr, prs)
    if parent is not None:
        tip = f"origin/{parent.head}"
        return tip, git("merge-base", "--fork-point", tip, f"origin/{pr.head}", check=False) or None
    merged = merged_head(pr.stacked_on) if pr.stacked_on else None
    return f"origin/{MAIN}", merged or left_behind_parent(pr.head, merged_heads())


def needs_sync(pr: Pr, target: str) -> bool:
    return not succeeds("git", "merge-base", "--is-ancestor", target, f"origin/{pr.head}")


def remember_parent(pr: Pr, prs: list[Pr]) -> None:
    """Write ``Stacked-On: #N`` into the body, so the PR still knows its parent once GitHub retargets it."""
    parent = parent_of(pr, prs)
    if parent is not None and pr.stacked_on != parent.number:
        body = f"{pr.body.rstrip()}\n\nStacked-On: #{parent.number}\n"
        run("gh", "pr", "edit", str(pr.number), "--body", body)


def sync_pr(pr: Pr, prs: list[Pr], dry_run: bool) -> str:
    target, upstream = target_and_upstream(pr, prs)
    if not dry_run:
        remember_parent(pr, prs)
    if not needs_sync(pr, target):
        return "up to date"
    if dry_run:
        return f"would rebase onto {target}"
    if upstream is None and parent_of(pr, prs) is not None:
        return "CONFLICT: cannot tell where it left its parent"
    if not succeeds("git", "checkout", "-q", "-B", pr.head, f"origin/{pr.head}"):
        return "busy: its branch is checked out in another worktree"
    outcome = rebase(pr.head, target, upstream)
    if outcome == "conflict":
        return "CONFLICT: needs a person"
    git("push", "--force-with-lease", "origin", pr.head)
    if pr.base != MAIN and parent_of(pr, prs) is None:
        run("gh", "pr", "edit", str(pr.number), "--base", MAIN)
    return f"rebased onto {target}"


def is_recent(pr: Pr, days: int) -> bool:
    """Touched within *days* days: a PR nobody has touched since is left alone, not pushed to for nothing."""
    if days <= 0 or not pr.standing.updated:
        return True
    cutoff = datetime.now(UTC) - timedelta(days=days)
    return datetime.fromisoformat(pr.standing.updated.replace("Z", "+00:00")) >= cutoff


def parse_only(text: str) -> frozenset[int]:
    """The PR numbers of ``--only 413,414``; anything but numbers is refused, not guessed at."""
    try:
        numbers = frozenset(int(part) for part in text.replace(" ", "").split(",") if part)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"--only takes PR numbers: {text!r}") from error
    if not numbers:
        raise argparse.ArgumentTypeError("--only needs at least one PR number")
    return numbers


def is_selected(pr: Pr, only: frozenset[int] | None) -> bool:
    """Whether *pr* is one to push to: every PR with ``--all`` (only is None), else the ones named."""
    return only is None or pr.number in only


def sync(author: str, dry_run: bool, days: int, only: frozenset[int] | None = None) -> int:
    if git("status", "--porcelain"):
        print("working tree is not clean", file=sys.stderr)
        return 2
    git("fetch", "--prune", "origin")
    prs = open_prs(author)
    stuck = 0
    for pr in merge_order(prs):
        if not is_selected(pr, only):
            print(f"#{pr.number:<4} not named by --only: left alone")
            continue
        if not is_recent(pr, days):
            print(f"#{pr.number:<4} left alone: untouched for {days} days")
            continue
        result = sync_pr(pr, prs, dry_run)
        stuck += result.startswith("CONFLICT")
        print(f"#{pr.number:<4} {result}")
        git("fetch", "origin", pr.head, check=False)
    return 1 if stuck else 0


def current_user() -> str:
    return run("gh", "api", "user", "--jq", ".login")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=("status", "sync"))
    parser.add_argument("--author", help="whose PRs (default: the authenticated user)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--days", type=int, default=14, help="sync only PRs touched this recently (0: all)"
    )
    who = parser.add_mutually_exclusive_group()
    who.add_argument("--only", type=parse_only, help="sync: these PR numbers, comma separated")
    who.add_argument("--all", action="store_true", help="sync: every recent PR of the author")
    args = parser.parse_args(argv)
    if args.command == "sync" and args.only is None and not args.all:
        parser.error("sync pushes to branches: name the PRs with --only, or say --all")
    author = args.author or current_user()
    if args.command == "status":
        git("fetch", "--prune", "origin")
        print(status_table(open_prs(author)))
        return 0
    return sync(author, args.dry_run, args.days, args.only)


if __name__ == "__main__":
    sys.exit(main())
