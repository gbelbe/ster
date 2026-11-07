# Test impact: a pull request runs only the tests it can affect

craft-gate's `scripts/test_impact.py` (design: craft-gate's `docs/design/test-impact.md`) picks the test
files a diff can affect from what the last full run saw each test execute.

## How it is wired (`.github/workflows/ci.yml`, job `test`)

- **Merge queue (`merge_group`):** the whole suite runs on the change about to land, with
  `--cov-context=test`. This is what makes a selection safe: a change the selection missed cannot reach
  `main`. `test_impact.py record` writes `.test-impact.json`, and the job keeps it as
  `test-impact-map-<tree>` with the coverage reports as `coverage-<tree>` (14 days). The map names the
  *tree* (the tested content), which a squash merge keeps. The jobs that need a pull request's base ref
  skip on this event.
- **Push to `main`:** looks for `coverage-<tree>` of its own tree. Found and downloaded: the queue already
  ran every test on exactly this content, so the push runs none and hands those reports to Sonar and
  Codecov. Not found (an administrator pushed past the queue) or not downloadable: it runs the whole suite
  and records the map itself. The suite therefore runs once per change.
- **Pull request:** with the repository variable `TEST_IMPACT_ON_PR=true`, the job restores the newest
  `test-impact-map-*`, asks `test_impact.py select`, and runs only those files. Anything it cannot place (a
  lock file, a workflow, a `conftest.py`, a map that is missing, old, or of a tree this checkout lacks) runs
  everything. Without the variable, a pull request runs the whole suite as before.

## The settings it relies on

Checked on `main` on 2026-11-07. The workflow is only as safe as these:

| Setting | Value | Why |
|---|---|---|
| Branch rule: Require merge queue | on, Squash, "Only merge non-failing pull requests", group size 1 (up to 5 entries build in parallel) | the queue is what runs the whole suite before a change lands; a group of one means a flaky run ejects one pull request, not several |
| Required checks | Lint JS, Test (Python 3.13), Complexity ratchet, Static checks (prek) | all report on the queue's run (`merge_group`); Complexity ratchet is skipped there, which counts as passing |
| Approving reviews | 0 | an approval nobody can give would force a merge past the queue |
| Signed commits | required | GitHub signs the squash commit the queue creates |
| Repository variable `TEST_IMPACT_ON_PR` | `true` only once the queue is on | without the queue nothing runs the whole suite before a merge |

Merge through the queue (`gh pr merge --squash`, or the button), never with administrator privileges: that
skips the queue, so a change that ran only a selection would land with no full run before it merged.

## Turning it on

1. Settings > Branches > the rule for `main` > **Require merge queue** (keep "Test (Python 3.13)" and the
   other required checks; they report on the queue's commit too).
2. Settings > Secrets and variables > Actions > Variables: add `TEST_IMPACT_ON_PR` = `true`.

Turn the variable off to go back to the full suite on every pull request. Do not set it without the merge
queue: nothing would run the whole suite before the merge.
