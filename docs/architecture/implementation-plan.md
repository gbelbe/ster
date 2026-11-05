# Implementation plan: from the tangle to the target

Status: see "Status on 2026-11-04" below for where each phase stands. The plan turns [target-architecture.md](target-architecture.md) into phases, each one
small enough to merge on its own, each ending in a **checkpoint**: something measured, not a feeling. Nothing here
changes behaviour until its phase is started.

## Status on 2026-11-04 (read this first)

The sections below were written before the work started. This one says where each phase stands, what the design learned on the way, and what is left until the hexagonal migration is finished. If it disagrees with a phase below, this section is right.

| Phase | State | Note |
|---|---|---|
| 0 Baseline | done | contracts hold; the metrics table is `baseline.md` |
| 1 Contract, suite, scaffold | done | |
| 2 Query side without viz | done | MCP to viz imports are 0 |
| 3 Tests by brick, selector | done, and still being used | tests live in bricks; the selector places scripts, assets and contract edits (#510); a follow-up for deleted modules, tooling and `agent-app/` waits for its replay. The reach work is Phase 6b below |
| 4 `api.py` split, viz tools behind the contract | done | |
| 5 The editor stands alone | done | TUI to viz is 0; the editor core does no I/O; `TaxonomyRepository` and the store adapter exist |
| 6 Ports and the sources split | partly done | plugins import no query module (#503); the MCP reaches the graph through `Knowledge` and `GraphSource.live` (#504 to #508); not yet: the `graph-sources` split and the contract suites |
| 7 Server profiles, 8 Packaging | deferred by decision | a fully independent MCP, the `ster-query` root and a single embedded-Oxigraph query path come later; the work now only makes them easier |

### What the design learned (so the phases below are read with these changes)

1. **The composition root is `ster/compose.py`.** `wire()` installs every adapter and `main()` wires and then runs the commands; the `ster` script and `python -m ster` start there; the tests call `wire()`. The command line no longer chooses adapters at import time.
2. **The command line and the terminal UI are peers.** Neither imports the other (two import contracts). What joins them is the `EditorLauncher` port: the CLI asks, `ster.tui.launcher` answers, `ster.compose` installs it. The clipboard and the browser are neutral modules both use. CLI to TUI imports went from 16 to 0.
3. **Test reach is a goal of its own, not a side effect.** A change selects the tests that can load it, so what the heavy entry points import decides how much runs. Measured on the import graph: `ster.cli` reaches 193 modules (was 340); tests reaching more than 200 modules went from 117 to 77, and 65 of the rest are TUI tests through `ster.tui.app` (273 modules). Each remaining cut is a single import path behind a small port.
4. **The TUI's ports will be injected, not read from install slots.** One `ports` object passed to the app, not one constructor parameter per port. Until then a new port uses the same slot as the four existing ones.
5. **Plugins are found by entry point in the root.** The TUI imports them by name today (about fifty imports in eighteen modules).
6. **How a PR is merged.** The full local `scripts/ci.sh` must pass, diff-scoped mutation ratchet and patch coverage included, and the GitHub checks must be green; the GitHub mutation job is not waited on.
7. **Timing tests are a family.** Tests that give themselves a sub-second wall-clock budget fail under load. One cause is fixed (#513); the rest are listed in `test-flakiness.md` and fixed at the source, not by rerunning.

### What is left to finish the hexagonal migration

Each item is one small PR, merged only under the rule above. The migration is finished when every item is done and the checkpoints hold.

| # | Item | Checkpoint |
|---|---|---|
| R0 | Land what is in flight: the live-breaker flake fix (#513), Talk to graph's endpoint seam (#512), the `FileActivity` port, the architecture schema (section 3.3 of the target), the selector follow-up | all merged; `main` green |
| R1 | TUI ports for the remaining single paths: `store` through `entity_source`, `query_trace` through the config screen, `sparql_query` through the query screen | an import contract per path; `ster.tui.app` reach re-measured and written in `baseline.md` |
| R2 | Plugins found by entry point in the root | a contract: the TUI imports no plugin implementation module; semanticlint, semanticdiff, query_trace and talk_to_graph arrive through the registry |
| R3 | The TUI's ports injected through one `ports` object | no module-level install slot left in `ster/tui`; tests build the app with fakes |
| R4 | Split `graph-sources` (`live_source`, `sparql_endpoint`, `endpoint_*`) from `graph-core` | a contract: `graph-core` imports no `graph-sources` |
| R5 | A fake and a contract suite for each driven port: `TaxonomyRepository`, `TaxonomyGraphs`, `Workspace`, `Validator`, `GraphSource`, `Knowledge`, `FileActivity`, `EditorLauncher` | each suite runs against the real adapter and the fake |
| R6 | What can be done now toward the MCP's own query port, with no embedded Oxigraph: the contract "the MCP layer imports no `graph-api`, `graph-core` or `graph-http`" where it already holds, and a list of where it does not | the contract in place; the remainder named for phase 7 |
| R7 | The schema and vocabulary question (section 13 of the target): a short decision note | the note merged |
| R8 | Re-measure, refresh `baseline.md` and the target's section 3.3, and mark this status | the numbers written; no item above open |

### State of R0 to R8 on 2026-11-05 (read this first)

| # | State | What landed, or why not |
|---|---|---|
| R0 | done | #513 (flake fix), #512 (Talk to graph endpoint), #514 (`FileActivity`), #515 (section 3.3), #518 (selector places deleted modules, tooling, `agent-app/`; 47 full replays, 0 missed), #517 and #520 (the mutation run is skipped when the diff touches no mutated file) |
| R1 | done | #516 (loader types out of `sparql_endpoint`), #530 (`SparqlRunner` port, the query types and presets in light modules, a contract: the TUI loads no SPARQL engine), #533 (the entity source's type hint that pulled in the store) |
| R2 | done, narrower than written | lint (#519), the agent (#522) and the plugins' screens (#534) are ports; the query-trace panel moved into the TUI (#521); a contract holds each, so the TUI names no plugin module and no plugin screen. Not done: finding plugins by entry point; it waits for a plugin that ships apart |
| R3 | narrowed | #525: one `Ports` object fills the slots (now ten fields). The slots stay, because tests use them as their seam |
| R4 | done | #523 and #529: graph-core (the `GraphSource` port, the fault model, shaping, the schema check, the query runner) imports no graph-sources module (one contract); `ster/sources.py` picks the source, `ster/live_facts.py` holds the endpoint's plain values. `live_guard` is on the sources side, so its import of `sparql_endpoint` is right |
| R5 | mostly done | #524 and #531: fake and contract for `FileActivity`, `Validator`, `TaxonomyGraphs`, and the null `Lint` and `Agent` against the real adapters (the repository, `GraphSource`, `Knowledge`, viz tools, viewer server and view catalog already had one). Not done: `EditorLauncher`, whose real adapter launches the TUI |
| R6 | done as far as it holds | #527: the MCP layer imports no `graph-api` or `graph-http` module. The one web-server coupling left is `mcp_context` importing `api_server` for the address and token (phase 7) |
| R7 | done | section 13 of the target: two adapters behind `Knowledge`, as built; a file adapter over RDF would be a third, in phase 7 |
| R8 | done (#526, #535) | `baseline.md` re-measured with the final figures, section 3.3 refreshed |

What it bought, measured on `main` after #534: `ster.cli` reach 340 to 195, `ster.tui.app` 273 to 164, test p90 340 to 195, tests over 200 modules 117 to 31, contracts 29 to 39. The TUI tests are now under the line. What is left in the reach is the editor itself (140 is the floor). The cost of a merge went from 93 minutes to 6 when the diff touches no mutated file.

### Progress log (newest first)

- 2026-11-05: R0 landed (see the table above): #513 (flake fix), #512 (Talk to graph endpoint), #514 (`FileActivity` port), #515 (section 3.3). First R1 step merged as #516: the loader type aliases move to `core/ports`, a contract keeps `ster.tui.app` off the SPARQL endpoint module. Reach of `ster.tui.app`: 273 (before #512/#514), 219 (main), 207 (with #516).
- What the remaining cuts buy, measured on main after #516 (`ster.tui.app` reach 207): all `ster.plugins.*` -19; `config_modal` -21; both -40 (to 167); with `tui.detail` and `nav.logic` -65 (to 142). The reach cannot go much below 140 because `model`, `core` and the editor itself stay. R2 and R3 are worth doing for the architecture (the TUI no longer names a plugin; tests build the app from fakes), but they will not change test selection by much: say so in the R8 numbers.
- What the measurement says is left in the reach of `ster.tui.app` (modules lost if the import is cut): `config_modal` 21, `nav.logic` 13, `tui.detail` 11, `query_screen` 4, the semanticlint runner 4, `query_trace` 3+3. The TUI reaches the lint plugin by name in 18 modules (`config`, `report`, `fixes`, `shapes_author`, `runner`, `lint_cache`), because lint is a feature of the tree and the problems list, not an add-on. R2 therefore needs a driven port for lint (`Linter`: report, fixes, config, shapes authoring), not only entry-point discovery; the plugin UI already lives in `ster/tui/plugins/*_ui`.
- Cost of a merge: the full local gate took 93 minutes on a clean worktree (`mutmut run` mutates 4,336 mutants of the whole project; the ratchet then scores only touched functions). A `mutants/` directory copied from another worktree is not reused. Docs-only diffs get `ci.sh --fast` and say so in the PR. A change to `ci.sh` that skips the mutation run when the diff touches no Python file is proposed, not done.

Out of scope on purpose: phases 7 and 8, an independent MCP service, the embedded-Oxigraph single query path, the real-server nightly job beyond Oxigraph.

## How to read this plan

- **Strangler, not big bang.** Every phase leaves `main` working and shippable. The old path keeps running until the
  new one has the same tests; then the old path is deleted in a PR of its own.
- **One kind of change per PR.** A tidy (moving code, no behaviour change) and a behaviour change never share a PR,
  as the repository's own gates ask (`tidy(...)` commits, refactor-first, behaviour coverage).
- **A checkpoint is a command and a number.** `scripts/import_footprint.py` (largest cycle group, median test
  reach), the import contracts, the golden `tools/list`, the conformance suite, the profile smokes. A phase is done
  when its numbers are met, and it is allowed to stop there.
- **Stop rules.** If a checkpoint is missed twice, the phase is re-cut, not pushed through. If a phase makes tests
  slower or the cycle group larger, it is reverted.

Starting numbers (main, measured): largest import cycle group 117 of 304 modules (106 with #378); median test file
reaches 263 modules; query / MCP to viz 4 imports, TUI to viz 11, `api` to viz 8, viz to `api` 5, plugins to query
12; `ster/api.py` is 1,942 lines, 367 unit-test files.

## Which model for which phase

A suggestion, not a measurement; revisit it after phase 1 by looking at how much review rework each phase caused.
The rule: **spend the strongest model where a wrong decision is expensive to undo (contracts, boundaries, the
selector), and a faster one where the pattern is already set and the tests catch mistakes (moving code, writing
tests to a pattern, boilerplate).**

| Model | Use it for | Why |
|---|---|---|
| **Opus 5.5** | designing a contract or a boundary, splitting `api.py`, the selector, the security-relevant parts of the server profile, reviewing a phase's design | careful reasoning over many interacting files; mistakes here are costly |
| **Sonnet 5.5** | moving one tool or one port behind an established pattern, writing the tests and scenarios of a phase, applying a rename or an import rewrite across files, CI wiring | fast, reliable when the pattern and the checkpoint are explicit |
| **Haiku 5.5** | scaffold output, generated docs, reading CI logs, listing call sites, mechanical edits with a grep as the check | cheap and quick for work a command can verify |
| **Fable 5.1** | optional: one independent review of the design of phases 1, 2 and 6, given the base ref only | a second pair of eyes that did not write the design |

Every PR also gets the repository's `craft-reviewer` pass (an independent reviewer that is told nothing of how the
change was written), whichever model wrote it.

## Phase 0: Baseline and guard rails

**Goal.** Know where we are, and lock what is already true so it cannot regress while we work.

**How.**
1. Merge the open groundwork: #378 (git commit check port), #383 (one config home, `import_footprint.py`), craft-gate
   #34 (mutation rounding) and the craft-gate bump.
2. Add the import contracts that already hold: the visualisations import no query or MCP module (one known import,
   `viz_vowl` to `sparql_query`, ignored until phase 4), and the query side and MCP import no `tui` (pull request #388).
3. Record the metrics in a small table checked into `docs/architecture/` and refresh it at each checkpoint.
4. Run `import_footprint.py` in CI as a report, never a gate.

**Refactor.** None.

**Test.** The new contracts fail on a deliberately bad import (a throwaway commit), then pass.

**Checkpoint.** Contracts green on `main`; baseline table committed; cycle group at most 106.

**Model.** Haiku 5.5 for the table and the contract wiring, Sonnet 5.5 if a conflict needs resolving.

## Phase 1: The contract, the conformance suite and the scaffold (additive)

**Goal.** Everything a viz tool will need exists, with no tool using it yet. This phase adds code and removes none.

**How.**
1. In `graph-api`, add the `VizTool` Protocol (its driven role `descriptor` and `offer(profile)`, its driving role
   `mount(host)`), `ViewDescriptor`, `ViewOffer`, `PageHost`, `ToolSamples`, and the view registry. The registry only
   *holds* the tools it is given and applies the setting `viz.enabled`; **the entry-point discovery for
   `ster.viz_tools` lives in the composition root**, not in `graph-api`, so the core never loads plugins by itself.
2. Add `ResultProfile` to `graph-api`: one pure classification of a query result (measure, category, date, coordinate,
   IRI columns; aggregate or not; graph-shaped), with tests first. It is the single copy of the data-kind rules.
3. Add `ster_viz_kit.testing` with the eight conformance checks of section 6.1, run against a **fake tool** that
   lives in the test folder.
4. Add `ster viz new <name>` that writes a tool skeleton with its three-line conformance test.
5. Add `/api/capabilities` listing the enabled tools.

**Refactor.** Nothing existing moves. Read `view_links`, `geo_results` / `time_results` and the `profile` function of
`agent-app`'s `viz.js` first, so `ResultProfile` and the Protocol are
shaped by what they really decide (a link, a reason, hints), not by an imagined shape.

**Test.**
- Unit tests of the registry: installed but not enabled, enabled but missing, two tools, a tool of another
  `contract_version` refused.
- The conformance suite passes on the fake tool, and **fails on deliberately broken fakes** (one per check), which
  proves each check can fail.
- A Gherkin scenario: "a tool is installed and not enabled: the capabilities list does not show it".
- A test that the scaffold's output passes the suite.

**Checkpoint.** The suite has eight checks, each shown red on a broken fake; `ster viz new demo` produces a tool
that passes with no edit; nothing in the product imports the new code yet.

**Model.** **Opus 5.5** for the contract and the checks (the part everything else rests on); Sonnet 5.5 for the
broken fakes, the scaffold and the scenarios. Optional Fable 5.1 review of the contract before phase 3 builds on it.

## Phase 2: The query side without viz (profile 2a, first visible result)

**Goal.** `ster-query` data and MCP work with no viz module installed, and the MCP content follows what is enabled.

**How.**
1. Make `run_sparql` pure: remove the `view`, `open` and timeline-only arguments and the `view_*` result fields.
2. Add one `show_<view>` tool per enabled viz tool, built from its descriptor; `get_timeline` becomes
   `show_timeline`. The result carries one generic `links` field.
3. Give the views group a `ViewOpener` port instead of `api_post` / `open_browser` / `inline_views` in the call
   context; the composition root supplies the local or the remote implementation.
4. Replace the four imports of `view_links` and `time_shapes` in `mcp_context`, `mcp_server`, `mcp_views`.
5. Update `agent-app` in the same phase, because it reads the `view_*` fields today.

**Refactor.** First, as separate tidy commits: extract the view fields out of `sparql_payload`; split the tool list
building out of `mcp_server.py`. Then the behaviour change. This is a **breaking change for MCP clients**, so it is
announced in the changelog and `agent-app` moves with it.

**Test.**
- Golden `tools/list` and `initialize` per profile: with no viz, with one tool, with all.
- Golden JSON-RPC transcript of `run_sparql` (data only) followed by `show_on_map`.
- Import test in a subprocess: importing the MCP server loads no `viz*`, `tui` or `nav` module (checks `sys.modules`).
- Gherkin: "the agent asks for data, then for a map; with no map installed the tool is absent".
- Mutation focus: the capability filter and the `links` builder; both sides of every condition.

**Checkpoint.** MCP-to-viz imports go from 4 to 0; the 2a import test is green; the golden lists are reviewed and
committed; `agent-app` tests are green against the new shapes.

**Model.** **Opus 5.5**, because it changes a public interface and several callers; Sonnet 5.5 for the `agent-app`
update and the golden files; Haiku 5.5 to list the remaining call sites with grep.

## Phase 3: Tests by brick, and the selector

**Goal.** A change can be tested without running everything, and that is proved on the cuts that are already clean.

**How.**
1. Lay out `tests/<brick>/` with a small `conftest` per brick, starting with the bricks that already stand alone
   (`taxonomy-core`, the viz folders as they appear). Move tests by `git mv`; a test's content does not change.
2. Add the import contract on the tests (a test imports only its brick, the ones below, and fakes).
3. Extend `import_footprint.py` with `select --base <ref>` that prints the tests a change selects, from the static
   import graph, with the rules of section 11.1 (unowned path or selector change means everything).
4. Add the replay check: for the last N commits, compare the selection to the tests a full run fails, and report any
   test a full run would have failed that the selection missed.
5. Use the selector in `scripts/ci.sh` for the pre-push run; keep the full run on `main`, nightly and on release.

**Refactor.** Tests only. Where a test reaches into a brick it should not, replace the real adapter by a fake of the
port; each such replacement is its own commit.

**Test.** The selector's own tests: a change in an adapter selects its contract suite and no consumer; a change in a
port selects the consumers; an unowned file selects everything; a change in the selector selects everything.

**Checkpoint.** The replay over the last 50 commits misses nothing; the median test reach falls measurably from 263;
a one-file change in a viz folder runs its brick's tests and the profile components, not the suite.

**Model.** **Opus 5.5** for the selector and its replay check (a wrong selection hides a failure); Sonnet 5.5 for
moving tests and for writing fakes; Haiku 5.5 for the bulk `git mv` and the contract wiring.

## Phase 4: Move the viz tools behind the contract, one at a time

**Goal.** Each viz tool becomes a brick that passes the conformance suite, and `api.py` shrinks with each move.

**Order.** First **step 0, the hexagonal split of `api.py`**: introduce `GraphService` in `graph-api` and move the
routes, auth and OpenAPI into `graph-http`, as pure tidy moves with the tests unchanged, so no web framework is left
in the use cases. Then the tools: `viz-charts` first (it is JavaScript with no Python entanglement, and its rules move
into `ResultProfile` and its `offer` as decided), then `viz-timeline`, then `viz-map`, then `viz-graph`. Smallest and cleanest first, so the pattern is proved
before the hardest tool.

**How, for each tool.**
1. Write its Python `offer(profile)` (it decides from `ResultProfile`, it does not re-classify the data) and its
   `descriptor`, with tests first.
2. Move its page routes out of `api.py` behind `mount`, its assets into its own folder, its JavaScript tests with it.
3. Register it by entry point; add `class TestX(VizToolConformance)`.
4. Delete the old route and the old import in a separate PR, once the new path has the same scenarios.
5. For `viz-charts`: vendor Chart.js with a pinned version, port the classification of `viz.js` into `ResultProfile` and
   the chart choice into its `offer`, and have
   `agent-app` embed charts through the views mechanism.

**Refactor.** Split `api.py` by tool, not all at once: after each move the file is smaller and its remaining read
routes are closer to the read contract. The editing routes are moved to the editor in a later PR of their own.

**Test.** The conformance suite for the tool; the old scenarios for that view, unchanged, still green (they are the
proof that nothing was lost); the JS tests; a browser smoke against an API fake; for charts, the existing node tests
turned into tests of `offer` plus a drawing test.

**Checkpoint, step 0.** `graph-api` imports no `fastapi` or `starlette` (a contract, tightening the existing "fastapi
only via ster.api"); the full suite is unchanged. **Per tool:** conformance green; old and new path both pass the old scenarios; `api` to viz edges fall
(8 and 5 at the start); the tool can be disabled with one setting and the product still starts.

**Model.** **Opus 5.5** for `viz-charts` (it sets the pattern, and the rule port from JavaScript to Python is the
risky part) and for the first `api.py` split; **Sonnet 5.5** for timeline, map and graph once the pattern is set;
Haiku 5.5 for moving assets and rewriting import lines under a grep check.

## Phase 5: The editor stands alone (1a)

**Goal.** The TUI no longer imports any viz module and runs with no web stack installed, and `taxonomy-core` does no
I/O: it is tested in memory behind a repository port.

**How.**
1. Define the TUI's view port in the TUI (list available views, open one), widening the `ViewerServer` port.
2. Replace the 11 imports (`geo_shapes`, `time_shapes`, `viz_shared`, `viz_vowl`) with calls through the port.
3. The composition root `ster` implements the port over `graph-api`; with no viz installed it implements it with the
   null object (no views listed, no menu entry).
4. Make the "Open in ..." actions read the capabilities.
5. Add `TaxonomyRepository` to `taxonomy-core` and make `ster/store/` the file adapter `taxonomy-store`, with an
   in-memory repository for tests; the composition root `ster` wires it. Moves first (tidy), then the callers.

**Refactor.** Tidy first: group the TUI's actions that open views behind one function, so the port has one place to
sit.

**Test.** TUI unit tests with a fake view port (no web); a scenario for "viz not installed: the menu has no view
entries"; the import contract "`tui` and `nav` import no `viz`, `api`, `mcp`, `graph-core`"; the subprocess import
test for 1a; the repository contract suite run against the file adapter and the in-memory fake; an import contract
that `taxonomy-core` imports no I/O adapter.

**Checkpoint.** TUI-to-viz imports from 11 to 0; `taxonomy-core` imports no `store` or file I/O; a clean environment
with `taxonomy-core`, `taxonomy-store` and `ster-tui` starts and answers (the first profile smoke).

**Model.** Sonnet 5.5, since the pattern (a port, a null object, a composition root) was set in #372 and #378; Opus
5.5 only if the port needs reshaping.

## Phase 6: The remaining ports and the sources split

**Goal.** MCP depends only on a port it owns; `graph-core` does not know its adapters; plugins stop importing query code.

**How.**
1. Define the MCP's query port; implement it in-process over `graph-api` and, separately, over HTTP.
2. Split `graph-sources` (file, SPARQL endpoint) from `graph-core` (the `GraphSource` port, guard, shaping, traces).
3. Replace the 12 plugin-to-query imports (`query_trace`, `talk_to_graph`) with a port owned by the plugins.
4. Decide the schema and vocabulary question (section 13): one adapter or two behind a port.

**Refactor.** Move `live_source`, `sparql_endpoint`, `endpoint_*` as pure moves with their tests, then fix imports.

**Test.** A **contract suite per port**, run against the real adapters and the fake: `GraphSource` (file, endpoint,
fake), the MCP query port (in-process, HTTP, fake). The contracts of section 11 (`mcp` imports no `graph-api`;
`graph-core` imports no `graph-sources`).

**Checkpoint.** MCP runs against the HTTP adapter in a test with the API in another process; the cycle group is
measurably smaller; plugin-to-query imports 12 to 0.

**Model.** **Opus 5.5** for the ports and the contract suites; Sonnet 5.5 for the moves and the HTTP adapter; optional
Fable 5.1 review of the ports.

## Phase 7: The server profiles (2a and 2b)

> The order of work for this phase and the next is in [ster-query-plan.md](ster-query-plan.md): a running service against a remote endpoint first, then the thin install, the deployment workflow and the views.

**Goal.** `ster-query` runs on a server, reachable by a remote agent or by browsers.

**How.**
1. Add the `ster-query` entry point and its composition root (`--no-mcp` for 2b).
2. Public base URL in the settings, used for every link; no `127.0.0.1` in any result.
3. Auth: the bearer token on the MCP, the API, and the viz pages (2b uses the same token).
4. Configurable trace sink (file, stdout, a collector); the workstation keeps its folder.
5. Add the MCP HTTP transport with auth next to stdio.

**Refactor.** Remove the remaining local assumptions found by a grep for `127.0.0.1`, `localhost`, `webbrowser`,
and home-folder paths in the query side.

**Test.** Component tests of 2a and 2b with a fake endpoint and fake agent client; a wire test of the HTTP transport
(auth missing, wrong, right); a test that no result contains a loopback address when the public base URL is set;
profile smokes in a clean environment, nightly.

**Checkpoint.** A smoke that installs only the 2a packages, starts the server, and answers `run_sparql` from a
separate process with a token; the same for 2b; both nightly and green.

**Model.** **Opus 5.5** for auth and the transport (security-relevant); Sonnet 5.5 for settings, the trace sink and
the smokes; Haiku 5.5 for the grep inventory and the smoke scripts.

## Phase 8: Packaging

**Goal.** The profiles can be installed as such.

**How.** First one wheel with extras per brick (`ster[viz-map,viz-graph,viz-charts,mcp]`) and the import contracts as
the guard; the profile smokes become the install tests. Separate distributions only once the contracts have held for
a release, and only if there is a reason (a different release rhythm, or a size constraint).

**Test.** The profile smokes install from the built wheel, not from the source tree.

**Checkpoint.** Each profile installs from its extras in a clean environment; one image carries every tool and the
setting selects which are on.

**Model.** Sonnet 5.5; Haiku 5.5 for the CI wiring.

## Summary

| Phase | Result | Main number | Model |
|---|---|---|---|
| 0 Baseline | contracts that already hold, metrics table | cycle group at most 106 | Haiku 5.5 / Sonnet 5.5 |
| 1 Contract, suite, scaffold | everything a tool needs, nothing using it | 8 checks, each shown red | **Opus 5.5** (+ Sonnet 5.5) |
| 2 Query side without viz | 2a works with no viz | MCP to viz 4 to 0 | **Opus 5.5** (+ Sonnet 5.5) |
| 3 Tests by brick, selector | a change runs what it can reach | replay misses nothing; reach below 263 | **Opus 5.5** (+ Sonnet 5.5) |
| 4 Split `api.py`, move the viz tools | use cases apart from HTTP; each tool behind the contract | no web framework in `graph-api`; `api` to viz edges fall | **Opus 5.5** for charts, then Sonnet 5.5 |
| 5 The editor stands alone | 1a stands alone, core has no I/O | TUI to viz 11 to 0; core imports no store | Sonnet 5.5 (Opus 5.5 for the repository port) |
| 6 Ports and sources split | MCP and plugins on ports | plugin to query 12 to 0 | **Opus 5.5** (+ Sonnet 5.5) |
| 7 Server profiles | 2a and 2b on a server | smokes green nightly | **Opus 5.5** (+ Sonnet 5.5) |
| 8 Packaging | install by profile | clean install per profile | Sonnet 5.5 |

Phases 0 to 2 are the minimum for the first visible result (query-graph with no viz). Phase 3 can start as soon as
phase 1 has put the first bricks in place, and runs beside phase 4; phase 5 is independent of phases 2 to 4 and can
be taken in parallel by a second person. Phases 6 to 8 depend on 2 and 5.

## Hexagonal conformance, by phase

The rules of section 3.2 of the architecture become checks, so the shape cannot drift while the work is going on.

| Check | Lands in |
|---|---|
| a viz tool imports only `viz-kit` and the `VizTool` contract; no core imports a tool | 1, 4 |
| the core loads no plugin by itself (discovery only in the composition root) | 1 |
| `graph-api`, `graph-core` import no web framework; only `graph-http` does | 4 |
| `taxonomy-core` imports no store or file I/O | 5 |
| `mcp` imports no `graph-api`, `graph-core`, `graph-http` | 6 |
| `graph-core` imports no `graph-sources` | 6 |
| every driven port has a fake and a contract suite run against its real adapters | each phase that adds a port |

## Risks and how the plan handles them

| Risk | Handling |
|---|---|
| A contract shaped too early is wrong for the second tool | phase 1 reads the existing code first; the charts move (phase 4) is the first real test, and the contract is version 1 on purpose |
| Breaking the MCP clients in phase 2 | announced in the changelog; `agent-app` moves in the same phase; golden transcripts show the change |
| The selector hides a failure | static import graph; replay check; full run on `main` and nightly; unowned path runs everything |
| Moving a view loses a behaviour | the old scenarios for that view stay and must pass unchanged on the new path |
| The plan outgrows its steps | each phase is allowed to stop at its checkpoint; a missed checkpoint twice re-cuts the phase |
