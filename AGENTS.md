# ster — agent guidelines

## Code quality gate (mandatory before every commit)

Use the `/ci` skill — it runs the local gate. Static checks are driven by
**prek** (`.pre-commit-config.yaml`), the same hooks GitHub's `checks` job runs,
so local and CI can't drift.

```
/ci          # full local gate: prek checks + eslint + pip-audit + tests + diff-cover
/ci --fast   # current Python, skips the patch-coverage gate (quick iteration)
/ci --fix    # let prek auto-fix (ruff lint/format), then re-run to verify
/ci --no-tui # skip the `tui`-marked tests (462 Textual-pilot tests, 78% of
             # runtime) — only when your change can't reach ster/tui or
             # ster/nav (see the `tui` marker in pyproject.toml)
```

Or invoke the script directly: `bash scripts/ci.sh`

CI itself mirrors this: the `test` job always runs the full suite on push to
main, but on a PR it runs `-m "not tui"` when the diff is provably confined to
`ster/assets/`, `kai-extension/`, or `docs/` (see the `changes` job in
`.github/workflows/ci.yml`) — everything else still gets the full suite,
because `ster/tui` and `ster/nav` import nearly all of `ster/core`, `store`,
`operations`, and `plugins`, so a narrower path filter would silently skip
real coverage.

**Tests run on the current Python only locally** (fast feedback). GitHub Actions
runs the tests on **Python 3.13** on every PR (3.12 is no longer tested). After
pushing, check `gh pr checks` to confirm they are green.

The git pre-push hook (prek runs `scripts/pre-push.sh`, installed via
`bash scripts/install-hooks.sh`) blocks any `git push` that does not have a
fresh local-gate pass within the last 24 hours.

**Never push while CI is red. Fix every failure before marking a feature done.**

Run the static checks directly with prek:
```bash
uv sync --extra dev          # runtime deps are core; dev adds test/lint tools
prek run --all-files         # ruff · format · mypy · bandit · import-linter · ratchet · hygiene
uv run pip-audit --skip-editable
uv run pytest tests/ -q --cov=ster --cov-report=term-missing
```

## Ruff rules to follow in new code

| Rule | Pattern to avoid | Correct pattern |
|------|-----------------|-----------------|
| I001 | Unsorted imports | stdlib → third-party → local, blank lines between groups |
| F401 | Unused import | Remove it entirely |
| UP037 | `"quoted"` type annotation | Unquoted (file must have `from __future__ import annotations`) |
| SIM103 | `if cond: return False; return True` | `return not cond` |
| B905 | `zip(a, b)` without `strict=` | `zip(a, b, strict=False)` or `strict=True` |

## SonarQube findings: fix once, then make the linters catch them (mandatory)

SonarQube judges new code on the server and nothing else here reproduces most of its rules, so a finding
costs a push and a wait. Before pushing, run `python3 scripts/check_sonar_parity.py --base origin/main`
(`scripts/ci.sh` does). It catches the traps ruff cannot: a `# noqa` reason after a dash instead of a
second `#`, adjacent `\s*` runs that backtrack, a repeated range under IGNORECASE, an exception listed
beside its base class. craft-gate's `CRAFTSMANSHIP.md`, "SonarQube", lists every trap with its fix.

**After you fix a finding SonarQube raised, close the loop in the same PR** so it never comes back:
1. If a ruff rule catches it and adds **no** violation to the repo, add its code to `select` in
   `pyproject.toml`.
2. Otherwise add a check to `scripts/check_sonar_parity.py` (judge only the lines the change added, one
   small function, a unit test in `tests/tooling/unit/test_sonar_parity.py` that fails without it).
3. Never raise a shared ruff setting such as `max-args` to match Sonar: craftCov reads it, so the
   stricter gate would silently weaken.
4. A false positive (an RDF namespace read as a clear-text URL, a parameter an interface imposes) gets its
   documented suppression with a reason, and **no** rule.

## Mypy rules to follow in new code

- `str | None` passed where `str` expected → add `assert x is not None` before the call
- Variable re-defined in separate `elif` branches → add `# type: ignore[no-redef]` on the second definition
- Private attr on third-party type → add `# type: ignore[attr-defined]`
- Every new `.py` file must start with `from __future__ import annotations`

## TDD + BDD workflow (mandatory)

This project follows strict TDD with BDD for behaviour specification.

**Before writing any implementation code for a new feature, you MUST:**

1. **Clarify and challenge the request — before any spec or code:**
   - **Rephrase** the request in your own words (different phrasing, same meaning) to confirm you understood it.
   - **Ask for clarification / validation** — 3–5 focused questions on scope, user-facing behaviour, edge cases, and the success criterion.
   - **Apply YAGNI** ("You Aren't Gonna Need It"): actively challenge the use case. Question anything speculative or not strictly required to meet the goal, and propose the simplest design that satisfies it. Prefer cutting scope to adding it.
   - Proceed only once the user has validated the (possibly reduced) scope.
2. Write the Gherkin `.feature` file under `tests/features/`
3. List every unit test case — happy path, edge cases, error paths
4. Show which files will receive them and the function names
5. Wait for explicit user confirmation

**Only after approval:**
- Write the `pytest-bdd` step definitions and the unit tests in the brick they test (`tests/<brick>/`),
  (see "Where a test goes")
- Write the implementation

## Bug fixes & regressions (mandatory)

A fix is not done until it is locked in by a test:

1. First write a **regression test that reproduces the bug** — it must *fail* against the current (broken) code, then pass once fixed.
2. Cover the **related edge cases** the bug exposes (boundary values, empty / `None`, error paths) — not just the single reported input.
3. Apply the fix; confirm the regression test **and** the full suite pass.
4. Name the test for its intent (e.g. `test_<area>_<symptom>_regression`) and note the root cause in a comment.

A bug-fix change with no new test is incomplete.

## Refactor on touch (mandatory)

When a change modifies existing code, leave it cleaner than you found it:

- Before editing, look for a clean-code refactor of the code you're touching. When a feature would **add complexity** to existing code (yet another `if/elif/else` branch, a growing function, copy-pasted logic), **propose a refactor that factors it out** — dispatch table / polymorphism / strategy, an extracted helper, or a small dataclass — so the code stays easy to maintain and to test, *instead of* piling on branches.
- **Complexity ratchet (cyclomatic *and* cognitive complexity 15):** new functions must stay at or below complexity 15 on both. Cognitive complexity is SonarQube's S3776 and is not the same measure — it charges for **nesting**, and charges a function for anything declared inside it, so a function radon calls simple can still fail. `scripts/check_complexity_ratchet.py` reports both, plus new invariant returns (S3516); see the `sonar-parity` skill. Before the first push of a branch, read the `ci-gates` skill: it lists what the other gates do that is easy to miss (new files must start clean, patch coverage, flaky tests). A modification must **never increase** the complexity of a function that is already above 15 — if your change touches such a function, **refactor it to bring the complexity down** (toward ≤ 15) instead of adding another branch. Raising the limit is not an option.
- **Refactor first, then build — when the ratchet triggers, treat it as the trigger to refactor, not an obstacle to route around.** If a feature would push a function over the limit, or you must modify a function already well over it (a "god-function" such as a 100+-complexity dispatch loop), **STOP and refactor that function first**: pause, surface a small behaviour-preserving refactor plan to the user, make the suite green on that refactor, *then* build the feature on the simpler structure. The goal is that the codebase is genuinely **better after** the change.
- **Do not dodge the ratchet to keep the number flat.** Widening an `isinstance` tuple, relocating branches into a helper dispatcher, splitting one action into many rows, or otherwise shuffling complexity around so the count stays the same is **not** a refactor — the touched function must end up **structurally simpler**. Prefer generic dispatch (dispatch tables / registries / polymorphism / strategy) over long `if/elif` chains.
- Surface the refactor proposal (with its trade-off) to the user before implementing. YAGNI still applies — prefer the simplest structure; don't over-abstract.
- After refactoring, **update the unit tests to match** the new structure: rename/move/retarget existing tests and add tests for any newly extracted unit. Tests must track the refactor, never lag it.

## Tidy First & craftsmanship (mandatory before every feature/fix commit)

Before writing a feature or fix, check the file(s)/function(s)/class(es) it
touches against the catalog in **`CRAFTSMANSHIP.md`** (Kent Beck's *Tidy
First?*, Fowler's *Refactoring* smells, *Clean Code*, and Feathers'
legacy-code method — see also the `tidy-first` skill, which is a thin
wrapper around that same file). If a tidying applies, do it alone, verify
the suite is unchanged, and commit it separately, naming the source:

```
tidy(<type>): <what and where>

Tidy-Type: <type>
Tidy-Source: <author, book>
```

Only then commit the feature/fix. If nothing applies, don't invent one —
commit with a `Tidy-Exempt: <reason>` trailer instead.

This is distinct from the complexity ratchet above: that ratchet blocks a
function from getting *structurally worse*; Tidy First is about proactively
making the surrounding code clearer *before* adding to it, and keeping that
cleanup in its own reviewable commit rather than folded into the feature diff.

The `tidy-ratchet` check (pre-push hook / CI, `scripts/check_tidy_ratchet.sh`)
enforces the discipline — it fails a push/PR with no `tidy(...)` commit, no
`test(characterize):` commit, and no `Tidy-Exempt:` trailer in range. It's a
text check on commit messages only, so it costs milliseconds; it cannot judge
whether the right tidying was picked.

For the 8 catalog heuristics craftCov can detect mechanically (`uv run
scripts/craftcov.py --list-detectors`), skip the judgment call: `uv run
scripts/craftcov.py --file <path>` before touching a file, fix one instance
of every heuristic it finds present, bundle it all into one `tidy(multi):`
commit (see `CRAFTSMANSHIP.md`'s "Refactor First"). CI's `refactor-first` job
(`scripts/check_refactor_first.py`) enforces the *outcome* — a touched
file's total across those heuristics must go down, and no touched file
may gain a finding of any heuristic (a new file must have none).
`Tidy-Exempt:` waives only the "go down" duty, never the second: new code
arrives clean. Write the code you add free of these smells from the start.

The catalog is also a checklist for **new** code, not just a pre-touch
ritual: Beck's four rules of simple design (pass the tests, reveal intention,
no duplication, fewest elements) and Clean Code's function-size/SOLID
principles are the acceptance bar for anything written from scratch, the
same way the complexity ratchet applies to a brand-new function exactly as
it does to a touched one — there's nothing to "tidy" in code that doesn't
exist yet, but there's everything to get right the first time.

**Write within these limits from the start**: CRAFTSMANSHIP.md's "The
mechanical floor" table has the exact numbers `refactor-first`/`complexity`
check (≤5 params, ≤50 statements, ≤12 branches, ≤7 instance attributes, ≤15
cyclomatic/cognitive complexity, no repeated 5+ char literal more than twice
per file, etc.) — know them while writing, not only when a gate flags
something after the fact. Before calling a change done, run both locally
against what you touched: `uv run scripts/craftcov.py --file <path>` and
`uv run scripts/check_complexity_ratchet.py --path ster --base origin/main`.

Touching code with no tests? It's legacy by Feathers' definition regardless
of age — write a `test(characterize):` commit pinning its current behavior
first, *then* tidy under that safety net. See `CRAFTSMANSHIP.md`'s "Working
with legacy code."

## Where a test goes

Tests live in bricks: `tests/<brick>/`, each with a `conftest.py` of its own. The light bricks
(`taxonomy_core`, `taxonomy_store`, `viz`, `query`, `endpoint`, `git`, `nav`, `plugins`, `tui_widgets`,
`server`, `layout`, `live`, `tooling`, ...) take only the fixtures they ask for, so each runs alone with
`pytest tests/<brick> --confcutdir=tests/<brick>`. The heavy ones (`tui`, `cli`, `api`, `mcp`, `editor`) hold
the tests of the editor's front-ends and web layer; their conftest star-imports
`tests/support/all_fixtures.py`, and their scenarios sit in `<brick>/step_defs/`. Put a new test in the brick it
tests, and prefer a light brick: a test that reaches more than 100 `ster` modules on its own belongs in a heavy
one (`python3 scripts/import_footprint.py` shows the reach of every test file). Fixtures and fakes used by
several bricks are modules under `tests/support/`; a conftest takes only the ones its tests use.

Four import contracts (`pyproject.toml`, checked by `lint-imports`) keep this true: a brick's tests import
no other brick's tests, not the root conftest, and (the light ones) no adapter (`ster.api`, `ster.tui`, `ster.cli`,
`ster.plugins`, ...); `tests/support` imports no brick. Share a helper by moving it to `tests/support/`,
not by importing it from another brick.

`python3 scripts/import_footprint.py select --base origin/main` lists the test files a change can affect,
from the import graph: the tests that can load a changed module, a changed test or conftest, the step files
that bind a changed `.feature`. A change it cannot place (a dependency pin, a script, an asset, a deleted
module) prints `ALL`. It errs towards running too much, never too little, and is only as narrow as the
import tangle allows: see its numbers with `python3 scripts/import_footprint.py`.
`scripts/ci.sh --fast` runs only those tests (`--all-tests` for every one); the full `scripts/ci.sh`, GitHub CI
and the nightly run keep running all of them. `python3 scripts/replay_selection.py --run` replays the last
commits to check that the selection never misses a test a full run fails.

Never add a file to `tests/unit/`, `tests/step_defs/`, `tests/characterization/` or the top of `tests/`:
those places were emptied, and `tests/layout` fails when a test file appears in one (a branch cut
before the move can bring one back without a merge conflict).

## BDD conventions

- Feature files live in `tests/features/<domain>/` (e.g. `ci/`, `model/`)
- Step definitions live in `tests/<brick>/test_<domain>.py` (`tests/<brick>/step_defs/` for scenarios, so the `../../features/...` path they carry resolves)
- Unit tests live in `tests/<brick>/test_<module>.py` (`tests/<brick>/unit/` in the heavy bricks)
- One `.feature` file per feature domain
- Scenario names must be human-readable business descriptions
- Use `@pytest.fixture` for shared setup (avoid duplication across step files)
- Shared `@given` / `@then` steps go in `tests/support/steps_common.py` (those that start the web app in `steps_web.py`); a conftest star-imports them, because a step registers itself in the module that defines it

## Writing tests mutants can't survive

A test that runs a line without checking anything specific about the
result "covers" that line without verifying it — the same code with a
`>` flipped to `>=`, a `+` to a `-`, or a condition inverted would still
pass it. (If this repo has the `mutation-ratchet` CI job, that's exactly
what it measures — a surviving mutant in a function you touched.) Write
toward this whether or not the gate is present; it's the difference
between a suite that catches bugs and one that only runs:

- **Assert exact values, not truthiness.** `assert result` or
  `assert result is not None` passes for almost any wrong answer;
  `assert result == 42` doesn't.
- **Assert every field that matters, not just one.** A test that only
  checks `response.status == "ok"` won't notice a mutation to
  `response.count` — check everything the caller actually relies on, not
  just the first convenient field.
- **Test both sides of every boundary.** For `if n > 10`, test `n = 10`
  (the boundary — should be false) *and* `n = 11` (just past it — should
  be true). A test that only tries `n = 1000` can't distinguish `>` from
  `>=`, or `>` from `<`.
- **Test every branch on its own, not just the easiest path.** Each
  `if`/`elif`/`else` needs a test asserting *that branch's* specific
  outcome — one happy-path test leaves every other branch's mutants
  alive.
- **Don't over-mock.** A mock that returns the same fixed value regardless
  of its arguments can't catch a mutation to what your code passes it —
  assert on the call itself (`mock.assert_called_with(...)`), not just
  that some call happened (`mock.assert_called()`).
- **Test the error path deliberately**, not as an incidental side effect
  of another test — a condition that should raise but a mutation silently
  doesn't needs its own test expecting the raise.

This isn't "write more tests" for its own sake — it's the same YAGNI
discipline step 1 already applies, aimed at what each test actually needs
to prove.

## Design the tests before the code

The mutation gate scores the mutants on the lines you change against 80%, on the
first push. There is one bar and no second chance (nothing is compared with an
earlier score), and *touching* a legacy function makes its changed lines yours to
cover. So the design of the tests is where a pushed branch is won or lost — decide it
*before* writing the code, not after the gate refuses it.

1. **Count what has to be killed.** For every function you will add or edit,
   list its mutation points: each comparison, arithmetic operator, boolean
   operator, constant, string literal, default argument, `return` value, and
   each argument passed to a call. Each one is a mutant. A test plan is
   finished when every item on that list has an assertion that would fail if
   that item changed.
2. **Write the cases as a table, one row per mutation point or branch** —
   input, exact expected output — and turn the table into tests (a
   `pytest.mark.parametrize` is the natural shape). A row you cannot fill in
   is a branch you do not understand yet, which is the moment to ask.
3. **Test each function directly.** A whole-file or end-to-end test that
   only checks "it loaded" or "there are 3 rows" can run a function 100% and
   kill none of its mutants — a real case: a promotion helper reached by
   every file-load test scored 0 of 32 until it got its own tests. Keep the
   scenario test for behaviour; add small direct tests for the function.
4. **Make functions small and pure where you can.** The score is per
   function and a large function has many mutants to kill. Splitting a
   branchy function (which the complexity ratchet wants anyway) turns one
   hard target into several easy ones.
5. **Register the tests with the mutation run.** A test file outside
   `pytest_add_cli_args_test_selection`, or without `@pytest.mark.mutation`,
   exists for CI's normal test job but kills nothing in mutmut — the gate
   will report survivors you believe you covered. Add the file to the
   selection and the marker when you create it.
6. **Check before you push, on the function only.** Run mutmut for just the
   functions you changed (`mutmut run "<module>.x_<function>*"`), read the
   survivors, and for each one either add the assertion that kills it or
   decide it is equivalent. Do not wait for CI to find them: a full mutation
   run costs minutes and a failed push costs a round trip.
7. **Equivalent means no test could tell.** `# pragma: no mutate` goes only
   on a mutation that cannot change observable behaviour (a log message, a
   cache key that never collides, an unreachable guard), with a one-line
   comment saying why. If you can write a test that would see the difference,
   the mutant is not equivalent — write the test.
8. **Do not pad.** Duplicate assertions or tests that only call the code to
   raise a number are caught by review, and by the next mutation run. One test
   per surviving mutant, named for the rule it protects.

## Mutation-quality delivery loop

When the mutation-ratchet gate is present, finish each production change with
this loop:

1. Map changed lines to changed functions.
2. Map each function to the smallest focused behavioral test files.
3. Mark those tests with `@pytest.mark.mutation` when the repository uses it.
4. Run mutmut on the configured source/test scope (`scripts/mutation_run.py` tests only the
   mutants on the lines your change touched, from a clean slate).
5. Read survivors for changed functions and add the missing boundary/error
   assertion.
6. Repeat until the mutants on your changed lines reach 80%. (There is one bar:
   new code and old code are judged the same way, and nothing is compared with an
   earlier score.)

Do not add duplicate assertions only to increase a number. Prefer one test
that kills a specific survivor and names the business rule it protects.

## Feature development workflow (mandatory)

Before writing any implementation code for a new feature, you MUST:

1. Rephrase the request, ask for clarification/validation, and apply **YAGNI** to challenge and simplify the use case before committing to scope
2. List every test case you plan to add — happy path, edge cases, error paths
3. Show which test file(s) will receive them and the test function names
4. Wait for explicit user confirmation before writing any code

Only after the user approves the simplified scope and test plan should you proceed: write the tests first, then the implementation.

## Documentation: `docs/knowledge/`

`docs/knowledge/` is an Open Knowledge Format bundle: one page per top-level module or package of `ster/`,
grouped in a folder per hexagonal layer (`architecture.yaml` says which). Each page's frontmatter names the
`code` it describes and its typed `relations` (`imports`, read from the code); `docs/knowledge/bundle.yaml`
says what the rules cover. **Before you propose or design a change, read `docs/knowledge/index.md`** and the
page of every module you expect to touch, plus the pages it links to and the pages that link to it: that is
what already exists and what a change to it can break. Say in your proposal which pages you read and which
ones the change makes untrue.

- A new top-level module or package needs a page: `python3 scripts/sync_knowledge.py` stubs one in
  `docs/knowledge/unsorted/`; write its description and move it into the folder of its layer.
- `python3 scripts/check_knowledge.py` fails on a missing or placeholder page, a page in the wrong layer
  folder, a false `imports` relation or a broken link; `python3 scripts/sync_knowledge.py` rewrites the
  `imports` relations. The prek hook `knowledge` runs both.
- When you modify a module, read its page against your change and update what is no longer true. CI warns
  (`scripts/check_knowledge_touch.py`) when the page is not in the change; a change that needs no page edit
  says why in a `Docs-Exempt: <reason>` trailer.
- Browse it: `python3 scripts/build_site.py && uvx --with mkdocs-material==9.8.1 mkdocs serve`.

## Project conventions

- **Oversized modules split into a package behind a re-export shim.** A flat file that outgrows a few hundred lines (once it can't be justified as one cohesive concern) becomes a package: submodules by business concern, an `__init__.py` that re-exports every public *and* private name callers/tests rely on (with an explicit `__all__` — required to keep ruff's F401 quiet on the re-exports), so every existing `import`/`from ... import` keeps working unchanged. A single stateful class too large for one file (a Textual `App` or widget) splits into mixin classes by business domain instead, composed in the package's `__init__.py` — Textual merges `BINDINGS`/`CSS`/`reactive()` across mixins automatically via `__mro__`, but a mixin's `@on(...)`-decorated handler is never dispatched (the metaclass hook only fires for the class actually decorated) — use the `on_<event>` naming-convention handler on mixins instead. See `docs/architecture/hexagonal-architecture.md` for the worked examples (`ster.cli`, `ster.nav.logic`, `ster.viz_vowl`, `ster.tui.app`, `ster.store`, `ster.sparql_query`, `ster.tui.config_modal`, `ster.git.manager`) and the exact re-export/patch-target pitfalls each one hit.
- Editing routes through `TaxonomyService` (`ster/core/service.py`), the command/service layer both the CLI (`ster/cli/`) and the Textual TUI (`ster/tui/app/`) use — mutations go through it so they're validated and undoable, never applied by writing model state directly from UI code.
- All new features need tests; run the full suite before committing

## External dependencies (mandatory)

Third-party libraries must stay easy to upgrade without breaking changes:

- **Isolate every external library behind a thin internal adapter** — the rest of the code imports our module, never the library directly. Follow the existing pattern: FastAPI is reached only through `api.py`. A library swap or major upgrade should touch one file, not the whole tree.
- **Keep the dependency list minimal** — apply YAGNI to dependencies too. Don't add a library for what the stdlib or an existing dependency already does; justify each new dependency in the PR.
- **Constrain versions deliberately** in `pyproject.toml` (a lower bound on the features you actually use) and commit the resolved `uv.lock` so installs are reproducible.
- **On every upgrade**: read the library's changelog for breaking changes, bump `uv.lock`, then run the full gate (`/ci`) plus `pip-audit` before committing. Pin away from a release only with a comment explaining why.
- Prefer well-maintained, widely-used libraries with stable APIs; treat a hard-to-pin or fast-churning dependency as a risk to flag.

## Architecture

`architecture.yaml` declares the application's layers; `docs/architecture/` is generated from it and
from the code's real imports; `lint-imports --config .architecture.importlinter` enforces it. Read `docs/architecture/overview.md` before
you touch a layer, and put new code in the layer whose purpose it matches. Imports point inward only: a
layer may import the layers listed after it, never one above. Never add a line to `known_violations`
to make a check pass: move the code. After any change to the layers or the imports, run
`uv run python scripts/render_architecture.py` and commit what it writes; `--check` fails CI otherwise.
When you edit a module that appears as the importer in `known_violations`, move code so at least one of
its listed imports goes away and delete that line; `scripts/check_architecture_ratchet.py` (CI job
`architecture-ratchet`) fails the PR otherwise.
