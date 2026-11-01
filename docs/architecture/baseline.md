# Baseline of the decoupling programme

Measured on `main` at `c8dc365` (2026-10-20) with `python scripts/import_footprint.py`.
CI prints the same report on every PR (job "Static checks", step summary), so each step of
[the implementation plan](implementation-plan.md) can be compared with this table.

| Measure | Baseline (2026-10-20) | After phases 1 to 5 (2026-11-01, `main` at `ff18bcc`) | Target | Phase that moves it |
|---|---|---|---|---|
| ster modules | 306 | 364 | n/a | n/a |
| Largest cycle group (modules that import each other) | 106 | 111 | at most 106, then falling | 2, 4, 5 |
| Modules a test run loads through `tests/conftest.py` | 264 | 301 (the largest conftest) | far below | 3 |
| Reach of a test file (median / max) | 264 / 301 | 301 / 341 | median under 60 | 3 |
| Test files that reach 100 modules or fewer, without `conftest` | 176 | 213 | grows with every brick | 3 |
| Test files | 491 | 584 | n/a | n/a |
| Import contracts kept | 10 (with #388) | 22 | grows each phase | every phase |
| TUI imports of a viz module (the plan counted 11; 15 import statements) | 11 | 0 (held by a contract and a clean-process test) | 0 | 5 |
| `api.py` imports of a viz module | 8 | 1 (`viz_vowl`, the editor's own graph page) plus the contract and registry | falling | 4 |

How the second column reads (an honest reading, not a pass mark). The coupling the plan set out to cut is cut where it
was counted: no viz module is imported by the TUI or by the MCP layer, the editor core imports no store and no
adapter, and the four viz tools plug in through one contract and can each be switched off. The measures that stand for
*test isolation* have **not** moved yet: the median test file still reaches 301 of 364 modules, and the largest cycle
group grew from 106 to 111. Both have the same cause: the TUI package is one cycle (75 of its modules, with `nav`,
`plugins`, `viz_vowl` and a few others), and the seams added in phase 5 (`view_catalog`, `view_actions`, `repository`)
live in it, while most tests are still the tangled ones that load everything through their conftest. Cutting the TUI
cycle and moving the tangled tests into bricks is what moves them; neither is done.

How to read it: a median test reach of 264 of 306 means almost any change can affect almost any
test, so none can be skipped safely. Phase 3 lowers that by giving each brick its own conftest;
phases 2, 4 and 5 cut the cycles that keep the modules tied together.

The numbers are an upper bound (static imports, including those made inside functions), which
is the safe side for deciding which tests a change may skip.
