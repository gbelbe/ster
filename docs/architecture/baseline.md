# Baseline of the decoupling programme

Measured on `main` at `c8dc365` (2026-10-20) with `python scripts/import_footprint.py`.
CI prints the same report on every PR (job "Static checks", step summary), so each step of
[the implementation plan](implementation-plan.md) can be compared with this table.

| Measure | Baseline (2026-10-20) | After phases 1 to 5 (2026-11-01, `main` at `ff18bcc`) | After the TUI cycle work (2026-11-02, `main` at `f1d647d`) | After the tangled tests moved into bricks (2026-11-03, `main` at `4f75bc0`) | Target | Phase that moves it |
|---|---|---|---|---|---|---|
| ster modules | 306 | 364 | 364 | 365 | n/a | n/a |
| Largest cycle group (modules that import each other) | 106 | 111 | **23** (all in `ster.tui.app`) | 23 (unchanged) | at most 106, then falling | 2, 4, 5 |
| Modules a test run loads through `tests/conftest.py` | 264 | 301 (the largest conftest) | 168 | 162 | far below | 3 |
| Reach of a test file (median / max) | 264 / 301 | 301 / 341 | 168 / 340 | **92** / 341 | median under 60 | 3 |
| Test files that reach 100 modules or fewer, without `conftest` | 176 | 213 | 298 | **382** (337 counting the conftest each runs with) | grows with every brick | 3 |
| Test files | 491 | 584 | 589 | 590 | n/a | n/a |
| Import contracts kept | 10 (with #388) | 22 | 24 | 25 | grows each phase | every phase |
| TUI imports of a viz module (the plan counted 11; 15 import statements) | 11 | 0 (held by a contract and a clean-process test) | 0 (held) | 0 (held) | 0 | 5 |
| `api.py` imports of a viz module | 8 | 1 (`viz_vowl`, the editor's own graph page) plus the contract and registry | 1 (unchanged) | 1 (unchanged) | falling | 4 |

How the second column reads (an honest reading, not a pass mark). The coupling the plan set out to cut is cut where it
was counted: no viz module is imported by the TUI or by the MCP layer, the editor core imports no store and no
adapter, and the four viz tools plug in through one contract and can each be switched off. The measures that stand for
*test isolation* had **not** moved yet in the second column: the median test file still reaches 301 of 364 modules, and the largest cycle
group grew from 106 to 111. Both have the same cause: the TUI package is one cycle (75 of its modules, with `nav`,
`plugins`, `viz_vowl` and a few others), and the seams added in phase 5 (`view_catalog`, `view_actions`, `repository`)
live in it, while most tests are still the tangled ones that load everything through their conftest.

The third column: the TUI cycle has since been cut in two steps (`nav` moved below the TUI, #483; the entry points moved out of
`ster/tui/__init__.py` into `_launch.py`, #487, which stopped every `ster.tui.X` from reaching the app). The largest
cycle group fell from 111 to 23 modules, all inside `ster.tui.app`, the median test reach from 301 to 168, and the
test files that stand alone from 213 to 298. What is left: most tests are still the tangled ones that load everything
through their conftest (median 168, max 340), the TUI still imports `ster.store` directly in about eight modules, and
the foundation modules (`ster.model`, `ster.paths`, `ster.exceptions`, `ster.domain.skos`) stay reachable from 60 to 67%
of the tests, which is what makes a change to an unmutated module stale so many mutation verdicts. Moving the tangled
tests into bricks is the next lever.

The fourth column: `tests/tangled` is gone (#493). Its files moved into the brick of the module they test, the
shared fixtures into `tests/support`, and the server's web app went behind a seam (`ster.server_app`, #492) so a server
lifecycle test no longer loads 139 modules. The median test reach fell from 168 to 92 and the files that stand alone
rose from 298 to 382. What is left: the five heavy bricks (`tui`, `cli`, `api`, `mcp`, `editor`, about 210 files) still
carry the full fixture set and reach more than 100 modules by their own imports, and the TUI imports `ster.store`
directly in about eight modules.

How to read it: a median test reach of 264 of 306 means almost any change can affect almost any
test, so none can be skipped safely. Phase 3 lowers that by giving each brick its own conftest;
phases 2, 4 and 5 cut the cycles that keep the modules tied together.

The numbers are an upper bound (static imports, including those made inside functions), which
is the safe side for deciding which tests a change may skip.

## Hexagonal migration, final figures (2026-11-05, `main` after #534)

Measured with a second method, on the static import graph of `scripts/import_footprint.py` (function-local and
type-checking imports included), counting only the `ster` modules a test file reaches by its own imports, without the
`conftest` it runs with. The table above counts the conftest too, so the two do not compare line by line; this section
compares itself before and after the CLI/TUI work. The figures can be reproduced with the reach script in the
session notes of this change (a few lines over `import_footprint.build_graph`).

| Measure | Before the CLI/TUI work | Final |
|---|---|---|
| `ster.cli` reach (modules) | 340 | **195** |
| `ster.tui.app` reach (modules) | 273 | **164** |
| Test files reaching more than 200 modules | 117 | **31** (the CLI ones went from 45 to 7; the TUI ones are now under the line) |
| Reach of a test file, p90 | 340 | **195** |
| Reach of a test file, median | 62 | **58** |
| Import contracts kept | 29 | **39** |
| CLI imports of a TUI module / TUI imports of a CLI module | 16 / 0 | **0 / 0** |
| TUI modules naming a plugin module or a plugin's screens outside the composition root | 18 | **0** (lint, query-trace and talk-to-graph, each held by a contract; the screens are two ports) |
| TUI modules naming the SPARQL engine or the store | 3 and 8 | **0 and 0** (a port, light value-type modules, and a type-hint fix) |

What is left in the reach of `ster.tui.app` (164) is the editor itself: the TUI's own screens (about 90 modules), the
editor model (`nav`, `core`, `domain`) and the config screen. Cutting more would mean splitting the editor from its
screens, which is not worth it: 140 is the floor, and the TUI tests now sit under the 200-module line.

What moved `ster.tui.app`'s reach, each step measured on its own: the file-activity port and Talk to graph's endpoint
(#512, #514: 273 to 219, mostly the git module), the loader types out of the endpoint module (-12), the lint port (-6),
the SPARQL port (-6), the entity source's type hint that pulled in the store (-11), the plugins' screens as ports (-21).
The selector's own
gain comes from placing scripts, assets, tooling and `agent-app/` changes (#510, #518): over the last 50 commits the
median selected fraction of the suite is 0.54, with no missed test across 47 full replays.

Cost of a merge: the full local gate took 93 minutes while `mutmut run` mutated its 13 files whatever the diff; it
takes 6 minutes when the diff touches none of them (the guard of #517 and #520) and about 24 when it
does. Since the move to craft-gate v0.38.0 a mutation run starts from an empty `mutants/` and tests only the mutants
on the lines the diff changed, so what it costs is mutmut's fixed start-up plus those mutants.
