# Tests by brick: what the survey found (phase 3, step 3.1)

Measured on `main` at `10a7b20` (2026-10-22) with `python scripts/import_footprint.py` (which now also reports
a test file's reach *without* `conftest`).

## The finding

| | |
|---|---|
| ster modules | 321 |
| Reach of `tests/conftest.py` | 274 |
| Test files | 530 |
| Reach of a test file, median / max | 274 / 315 |
| Reach of a test file **without** `conftest`, median | 273 |
| Test files that reach at most 100 modules without `conftest` | **176** (of which 27 import no ster module) |

Two different things keep the median at 274.

1. **The shared `conftest` loads the world.** It imports `ster.store` and `ster.model`, and its eight `autouse`
   fixtures patch `ster.ask`, `ster.analysis_cache`, `ster.store._cache`, `ster.warmup`, `ster.api_server` and
   `typer` by name. Every test, including one that only tests a model dataclass, pays for all of it and is tied to
   all of it.
2. **350 of the 530 files really import into the tangle.** Their own imports reach more than 200 modules (the
   107-module cycle group). Moving them into folders changes nothing until the cycles are cut (phases 2, 4, 5);
   the selector cannot narrow them yet.

The 176 files that stand alone are where phase 3 can show its worth now.

## The bricks that already stand alone

What the 153 files that import a small ster module test (the other 27 test scripts and docs, no ster module):

| Brick (target architecture) | ster modules tested | Test files | Reach at most |
|---|---|---|---|
| taxonomy-core | `model`, `exceptions`, `handles`, `paths`, `project`, `working_file`, `display`, `help`, `wizard` | about 41 | 36 |
| taxonomy-store | `store`, `analysis_cache`, `analysis_base`, `source_lines` | about 25 | 19 |
| viz (map, timeline) | `geo_shapes`, `geo_results`, `geo_map_html`, `time_shapes`, `time_results`, `viz_shared`, `graph_layout` | about 18 | 24 |
| viz contract and kit | `result_profile`, `viz_registry`, `viz_kit` | 7 | 6 |
| query | `sparql_query`, `graph_source`, `query_shaping`, `query_trace`, `agent_view`, `single_flight`, `entity_source` | about 24 | 39 |
| endpoint | `endpoint_cache`, `endpoint_history`, `endpoint_credentials`, `live_schema` | 5 | 38 |
| git | `git` | 4 | 19 |
| mcp views | `mcp_views` | 2 | 10 |

## What step 3.1 therefore is

Not "move 176 files". In this order:

1. **Split the shared `conftest`**: the isolation fixtures belong to the bricks that need them (the store and cache
   fixtures with the store tests, the terminal and typer ones with the CLI and TUI tests, the server one with the
   server tests); what is left at the root is what every test needs (the `tests` package settings and nothing that
   imports ster). Without this, a model test is "reaching" 274 modules whatever folder it sits in. Each fixture moved is
   its own commit, and the suite must stay green after each.
2. **Lay out `tests/<brick>/`** for the bricks above, `git mv` only, with a small `conftest` per brick, starting with
   taxonomy-core (nothing below it) then taxonomy-store, then the viz and query ones.
3. Leave the 350 tangled files where they are, under `tests/tangled/` or untouched, until their imports are cut.

The measure that says it works: `tests standing alone` goes up, and a one-file change in a standing-alone brick no
longer reaches the other 170 test files.

## Open question

The fixtures `taxonomy`, `simple_taxonomy`, `tmp_ttl` and `minimal_turtle` (shared by well over a hundred tests across
folders) are the hard case: a `conftest` is visible only below its folder. Two ways: a plain module of fixtures that
each brick's `conftest` re-exports (`from tests.support.taxonomies import taxonomy`), or `pytest_plugins` in the
root. The first keeps a brick's imports readable and is the proposal.
