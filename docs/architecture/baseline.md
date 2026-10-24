# Baseline of the decoupling programme

Measured on `main` at `c8dc365` (2026-10-20) with `python scripts/import_footprint.py`.
CI prints the same report on every PR (job "Static checks", step summary), so each step of
[the implementation plan](implementation-plan.md) can be compared with this table.

| Measure | Baseline | Target | Phase that moves it |
|---|---|---|---|
| ster modules | 306 | n/a | n/a |
| Largest cycle group (modules that import each other) | 106 | at most 106, then falling | 2, 4, 5 |
| Modules a test run loads through `tests/conftest.py` | 264 | far below | 3 |
| Reach of a test file (median / max) | 264 / 301 | median under 60 | 3 |
| Test files that reach 100 modules or fewer, without `conftest` (added 2026-10-22, on `main` at `10a7b20`: 176 of 530) | 176 | grows with every brick | 3 |
| Test files | 491 | n/a | n/a |
| Import contracts kept | 10 (with #388) | grows each phase | every phase |

How to read it: a median test reach of 264 of 306 means almost any change can affect almost any
test, so none can be skipped safely. Phase 3 lowers that by giving each brick its own conftest;
phases 2, 4 and 5 cut the cycles that keep the modules tied together.

The numbers are an upper bound (static imports, including those made inside functions), which
is the safe side for deciding which tests a change may skip.
