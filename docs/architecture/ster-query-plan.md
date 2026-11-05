# Plan: a deployable `ster-query`, tested on a remote endpoint first

Status: plan, 2026-11-05. It replaces the loose ends of phases 7 and 8 in `implementation-plan.md` with an order
driven by one question: **how soon can someone talk to the MCP, against a remote SPARQL endpoint, from a real client
(GitHub Copilot in VS Code, or any MCP client), and keep iterating?** The design it builds on is
`mcp-query-port.md` (the port) and `target-architecture.md` (profile 2a).

## Objective

One deployable, `ster-query`: an MCP server, with the API under it, whose only data source is a SPARQL endpoint URL
and its credentials. No TUI, no editor, no file on the server. It is tried locally against a remote endpoint, then
deployed by a GitHub Actions workflow, and updated the same way.

## What is true today (measured on `main`, 2026-11-05)

- `ster serve --endpoint URL` already serves the API and `POST /mcp` (JSON-RPC, protocol versions 2025-06-18,
  2025-03-26, 2024-11-05, bearer token). It is reached through the `ster` CLI, which needs the whole install.
- The MCP's import closure reaches `rdflib`, `pyoxigraph`, `truststore`, `uvicorn`, `watchfiles`; the API adds
  `fastapi`, `pydantic`, `httpx`, `anyio`. None reaches `textual`, `typer` or `rich`. This is an upper bound:
  `pyoxigraph` and most `rdflib` uses are on the local-file path, and the one endpoint use of `pyoxigraph` has a
  fallback. **The real minimum is found by the install test (item 6), not by reading imports.**
- `ster/cli/_endpoint.py` builds the endpoint from options but imports `typer` and `rich`; the query root needs its
  own small builder.
- Local assumptions to remove: a `127.0.0.1` default address, a token created in the home folder, an Origin check that
  allows localhost only, settings read from a prefs file only (no environment variables), no `/health`.
- **Security finding that decides the viz order:** `GET /views/<tool>/` needs no authentication and writes the master
  API token into the page. Safe on loopback, not on a public server. The first deployment therefore **has no views**
  (milestone 5 brings them back with signed links).

## Defaults (change any of them before milestone 1 starts)

| Decision | Default |
|---|---|
| First stores to test | Oxigraph (already a dependency), then the store you deploy |
| Packaging | extras first; a second distribution only if the spike (item 7) works |
| Transport | HTTP only; stdio is not needed for a deployed service |
| Auth | one bearer token, from the environment; no OAuth |
| Views (graph, timeline, map) | off in the first milestones |
| Preview deployments | one shared staging first, a preview per pull request when staging works |

## Milestones

Each milestone leaves a working service. Every item is one small pull request under the usual rule (the full local
`scripts/ci.sh` and the behaviour-coverage gate pass; GitHub green).

### M1: it runs (the first remote test)

| # | Item | Checkpoint |
|---|---|---|
| 1 | `ster/compose_query.py` and a `ster-query` entry point, in `argparse` (no `typer`). Flags and environment: `--endpoint` / `STER_ENDPOINT`, `--header` (repeatable) / `STER_ENDPOINT_HEADERS`, `--user` and `STER_ENDPOINT_PASSWORD`, `--token` / `STER_TOKEN` (generated and printed once when absent, never written to the home folder), `--host`, `--port`, `--public-base-url` / `STER_PUBLIC_BASE_URL`, `--reload` for development. It builds the `EndpointSource` itself and starts the existing `serve_target(EndpointTarget(...))`. | `uv run ster-query --endpoint URL --token dev` starts and `tools/list` answers over HTTP |
| 2 | Views off: no viz tool is loaded in this root; `tools/list` has no `open_view` or `show_*`; `/views/*` answers 404; the `run_sparql` reminder no longer mentions `open_view`. | a component test that lists the tools and requests a view |
| 3 | `GET /health` and `GET /version`, unauthenticated, returning no data about the graph. | tests; used by the container and the smoke |
| 4 | Allowed origins and the public base URL from the settings, not from constants. | a test that no answer contains a loopback address when the public URL is set |
| 5 | `docs/`: how to run it against a remote endpoint and how to add it to VS Code's `mcp.json` (URL plus `Authorization` header). | read by someone who did not write it |

**Tests for M1:** a component test with the existing `FakeEndpoint` that starts the app in process and runs
`initialize`, `tools/list` and `tools/call` for `run_sparql`, `get_overview`, `get_vocabulary`, `search_entities`,
`get_entity`; a Gherkin scenario for the behaviour gate; the missing, wrong and right token (401, 401, 200).

**Exit of M1 (the first remote test, by hand):** `ster-query` runs from a worktree against your remote endpoint; an
MCP client of your choice (VS Code with Copilot, the Claude Code CLI, Cursor, or plain `curl` as the baseline) asks a
question and gets it answered by several tool calls. The findings of that
session (what the answers lacked, which queries failed, which stores misbehave) are written down and become the
backlog of M2 and M4.

### M2: it installs thin

| # | Item | Checkpoint |
|---|---|---|
| 6 | The **install test**: build the wheel, install it in a clean environment, start `ster-query` against Oxigraph (a local binary or container), call the five tools over HTTP with the token, assert `/views/*` is 404 and that `textual`, `typer` and `rich` are not importable. The libraries it needs are added one by one until it passes: that list is the `ster[query]` extra. | green on a pull request that touches the query path, and nightly |
| 7 | **Spike (half a day):** two distributions from this tree, `ster-query` (the import closure of the root, `ster/__init__.py` included) and `ster` (everything else, depending on `ster-query` with the same version). If hatch cannot do this cleanly, fall back to the `ster[query]` extra and say in the release notes that `ster` itself keeps the TUI stack. | a decision recorded in this file |
| 8 | A contract: the closure of `ster.compose_query` imports no `ster.tui`, `ster.cli`, `ster.plugins`, `ster.store`, the local sandbox, `textual`, `typer`, `rich`. With a generated module list checked by CI, the thin distribution cannot drift. | `lint-imports` and a list-equals-closure test |

### M3: it deploys and iterates

| # | Item | Checkpoint |
|---|---|---|
| 9 | `scripts/query_smoke.py`: given a URL and a token, checks `/health`, `tools/list`, and one `run_sparql`. Works against localhost, a preview and production. | runs by hand and in CI |
| 10 | A `Dockerfile` (multi-stage, non-root user, health check, token and endpoint credentials from the environment) and a `compose.example.yml` with Oxigraph beside it. | `docker compose up --build` then the smoke passes |
| 11 | The GitHub Actions workflow, with `paths:` filters so unrelated changes do not redeploy: **pull request** builds the image, pushes `ster-query:<branch>-<sha>`, deploys it to a staging or preview environment and runs the smoke; **main** deploys staging; **a release tag** deploys production behind an environment approval. Rolling update, image tags pinned by sha, the smoke is the gate. | a branch change visible on the staging URL within one workflow run |

Needs from you before item 11: where it runs, which registry, who approves production, where secrets live.

### M4: public-ready

| # | Item | Checkpoint |
|---|---|---|
| 12 | Per-token rate limits and a request size and time budget; read-only endpoint credentials documented as the required setup. | a test that a client over its limit is refused with a clear message |
| 13 | A real client check: the VS Code `mcp.json` entry, and `GET /mcp` answering what a streaming client expects (405 is allowed). | recorded in the docs |
| 14 | One token per client, revocable. OAuth only if a client you need requires it. | decided with you |

### M5: views from the server

| # | Item | Checkpoint |
|---|---|---|
| 15 | **Signed, expiring view links**: `open_view` and `run_sparql` return a link whose path, query and expiry are signed; the page host checks it and puts a view-scoped token, not the master token, in the page; the unauthenticated page route is closed. | a test that a view without a valid link is refused and that the page never contains the master token |
| 16 | The viz tools in the thin distribution (they add no Python dependency); the public base URL in every link; map tiles and scripts: check where they load from and add a tile-source setting if the deployment cannot reach them. | the install test fetches `/views/map/` with a valid link and without |

### M6: cleanup of the core

| # | Item | Checkpoint |
|---|---|---|
| 17 | `QuerySession` (see `mcp-query-port.md`): the tool handlers stop taking a `Taxonomy`; the eight `live_endpoint_of(tax)` branches go; the closure drops the editor model. | the contract of item 8 gets stricter (no `ster.model` in the closure) |

## Risks

- **Interop with a real client is unproven** (item 13). The first manual test in M1 is the earliest signal.
- **Two distributions sharing one package** may not build cleanly (item 7); the fallback is stated.
- **A store that differs from Oxigraph** (GraphDB, Fuseki) may reject a generic query; the conformance test per store
  decides which per-store options exist.
- **A shared token is not per-user**; acceptable for a team, not for an open service (M4).

## Order of work

M1 (items 1 to 5) first and alone: that is the shortest path to a real conversation with the MCP against a remote
endpoint. M2 and M3 can overlap. M4 follows the first real session. M5 and M6 wait for demand.
