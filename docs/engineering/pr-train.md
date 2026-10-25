# Merging many PRs without going back and forth

`main` asks for a linear history and for a branch to be **up to date** before it merges. Each merge
therefore makes every other open PR out of date, and a squash merge of a parent leaves its children
carrying commits that no longer exist. Merging N PRs costs N rounds of "update, wait for CI, merge" unless
something does the updating.

## The train

```bash
python scripts/pr_train.py status          # the order, and what stands in the way of each PR
python scripts/pr_train.py sync --only 413,414 --dry-run  # what would be rebased
python scripts/pr_train.py sync --only 413,414            # rebase and push those PRs, parents first
python scripts/pr_train.py sync --all                     # every recent PR of the author (see below)
```

* The order is: a parent before its children, then by number. A PR declares its parent with its base
  branch or with `Stacked-On: #N` in its body (`sync` writes that line, so the PR still knows its parent
  after GitHub retargets it to `main`).
* `sync` pushes to the branches it rebases, so it must be told which: `--only` names the PRs, `--all` takes every recent PR of the author. Other sessions' PRs of the same author are in that set, so `--all` is rarely what you want; plain `sync` is refused.
* `sync` rebases each PR it is told about onto what it now stands on. For a child whose parent was
  squash-merged, the parent's last head commit marks where the child's own commits begin, so none of the
  parent's commits come back as conflicts.
* The one conflict that is always mechanical, `.mutation-baseline.json`, is settled by keeping every
  function's score and the newer fingerprint. Any other conflict is reported and left alone.
* PRs nobody touched for 14 days are not pushed to (`--days 0` for all of them); `status` still says
  whether they conflict with `main`.

Merge in the order `status` prints. After each merge run `sync` again (or let the agent do it) and the
next PR is ready as soon as its checks are green.

## What still costs a round, and the settings that remove it

These are repository settings, not code, so they are for a maintainer to decide:

| Setting | Today | Effect of changing it |
|---|---|---|
| Merge queue on `main` | off | The queue tests each PR on top of the ones ahead of it: no manual "update branch", no stale approvals. The structural fix. |
| "Require branches to be up to date" | on | Off removes the round, at the price of a possible semantic conflict between two green PRs. A merge queue gives the same safety without the rounds. |
| Auto-merge | off | A PR whose checks pass and that has its review merges by itself, in the order it was enabled. |

## SonarQube: what it has flagged, so it is not written again

SonarQube reads PR code only through its decoration comment (counts, not the issues), so the list below
grows from what a person sees on the dashboard. Add a line each time one is found.

| Rule | What it flags | Write instead |
|---|---|---|
| malformed suppression comment | `# noqa: BLE001 - reason` | `# noqa: BLE001  # reason`: the code, then a second `#` for the reason |
| duplicated string literal (S1192) | a string repeated three times in one function | a module constant (the complexity ratchet flags the same thing) |
| hard-coded address (rule number not recorded) | `"http://127.0.0.1"` as a default | keep it, with `# NOSONAR - local-only address, not a network destination` |

A changed line is a line to prove: the patch-coverage, behaviour-coverage and mutation gates read a
comment-only edit on an `except` line as new code. Before moving a suppression comment, check that the
line it sits on is exercised by a scenario.
