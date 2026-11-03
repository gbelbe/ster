# The MCP's query port: design note

Status: proposal for Phase 6 of `implementation-plan.md`. One slice is built: the `get_entity` endpoint branch now
lives in `LiveKnowledge.entity` (#506). The rest is not.

## Objective

Deploy a stack of **the MCP, the API and a configurable SPARQL endpoint** (GraphDB, Fuseki, Oxigraph, ...), with
**no dependence on a particular store** and **no TUI, editor or taxonomy file on the server**. The MCP and the API
are then one deployable (`ster-query`, profile 2a in `target-architecture.md`) whose only data source is a URL and
its credentials. The workstation (a file in the editor) is the other adapter of the same port.

Everything below is ordered by that objective: the endpoint is a first-class adapter, not a special case of a file.

## What the MCP depends on today

`ster/mcp_server.py` (860 lines) and `ster/mcp_context.py` (852) take a `Taxonomy` in every tool handler
(`_tool_x(tax, call, args)`) and reach, by direct import, 25 modules of the query side, the store and the endpoint.
Most of what they need already sits behind a port:

| It needs | Where it comes from today | Used by |
|---|---|---|
| Overview, one entity, search, vocabulary | `knowledge.Knowledge`, picked by `knowledge_of(tax)`: `LocalKnowledge` for a file, `LiveKnowledge` for an endpoint, one voice for both (`graph_api.service` has the same protocol) | `get_overview`, `get_entity`, `search_entities`, `get_vocabulary` |
| Run a read-only query, one window of rows | `graph_source.GraphSource` (`LocalSource`, `LiveSource`): `source_of(tax).run(query, window, timeout)` | `run_sparql`, `get_timeline` |
| Open a view | `ViewOpener` (`mcp_views`) | `open_view`, `show_*` |
| Query traces | `query_trace`, a portable library that imports nothing of ster | `get_query_trace`, `export_query_trace`, every call |
| Is this a live endpoint? | `graph_source.live_endpoint_of(tax)`, **still called in 8 places** (`mcp_server` 4, `mcp_context` 4) | tool list, vocabulary facts, two tool branches, prefixes, trace folder |
| Prefixes, known names, trace folder | `_prefix_table(tax)`, `_known_names(tax)`, `trace_root(path)` | prefix declaration, schema check, traces |
| Where the server is | `api_server.load_server_config` | links in answers |

So the port is mostly built. What is missing is the `live_endpoint_of(tax)` branching, three small lookups, and a
way to stop passing a `Taxonomy` around. The work is **plumbing, not invention**: each handler should ask the
session's `Knowledge`/`GraphSource` and branch on nothing.

## The port

The interface is `Knowledge` and `GraphSource` plus the few lookups below, shaped by what a tool call needs. It stays
in `ster/knowledge.py` and `ster/graph_source.py` until the MCP is split out; a separate `ster/mcp/ports.py` that
imports nothing of ster is the end state, not step 1. The target shape, as one object a handler receives:

```python
class QuerySession(Protocol):
    """One loaded graph, as the MCP sees it. The composition root builds one per request."""

    @property
    def is_endpoint(self) -> bool: ...                       # replaces live_endpoint_of(tax) is not None
    def run(self, query: str, window: Window | None, timeout: float | None) -> Answer: ...
    def prefixes(self) -> dict[str, str]: ...                # replaces _prefix_table(tax)
    def vocabulary(self) -> dict[str, Any]: ...              # replaces mcp_context.vocabulary(tax)
    def known_names(self) -> list[str]: ...                  # replaces _known_names(tax), for the schema check
    def overview(self, lang: str) -> dict[str, Any]: ...
    def entity(self, uri: str, lang: str) -> dict[str, Any]: ...
    def search(self, text: str, **options: Any) -> dict[str, Any]: ...
    def trace_folder(self) -> Path | None: ...               # where this graph's traces are kept
```

`Window`, `Answer` and `Failure` are small value types the MCP owns (today `query_shaping.Window`,
`graph_source.Answer`, `query_fault.Failure`); the adapters convert. Every tool handler changes from
`(tax, call, args)` to `(session, call, args)`. Behaviour that is MCP logic stays in the MCP: the read-only guard,
prefix declaration, the schema check, paging, the reminders, the trace of each call.

## Two adapters and a fake

1. **In-process** (`ster/mcp_adapters/in_process.py`, or beside `graph_api`): wraps a `Taxonomy` and calls what
   `mcp_context` calls today, via `graph_api.GraphService` where it already has the method (`overview`,
   `vocabulary`, `run_query`). This is the adapter the workstation uses; no behaviour changes.
2. **HTTP** (`ster/mcp_adapters/http.py`): a client of the API routes that exist: `/api/overview`, `/api/vocabulary`,
   `/api/search`, `/api/sparql_query`, `/api/query_trace/answers`. It lets the MCP run in another process from the
   API, which is the Phase 6 checkpoint. Probably missing today (not checked against `ster/api.py`): a route for one entity
   (`get_entity`) and one for the prefix table. Both would be small and read-only.
3. **Fake** (`tests`): a dictionary-backed `QuerySession`, so MCP tool tests need no graph, no store and no server.

A **contract suite** runs the same cases against the three (a query answers with the same columns and rows; a write
is refused; an unknown entity answers the same way; a failure has the same shape), as the plan asks.

## One query path: every graph is an endpoint

Today there are two ways to answer a query. A **file** is parsed into an rdflib graph and queried in process
(`LocalSource`); an **endpoint** is queried over the SPARQL protocol (`LiveSource`, the `live_*` modules). Every
tool has to know which one it has (`live_endpoint_of(tax)`), and the two answer slightly differently (a local run
knows the total row count; an endpoint does not).

The proposal is to keep only the endpoint path on the query side:

- The **default adapter is an embedded Oxigraph store** (`pyoxigraph`, already a dependency). A file is loaded into
  it and queried through the same `LiveSource` code, in process, with no HTTP hop (an `EndpointSource` whose
  transport is the store itself).
- A **configured URL** (GraphDB, Fuseki, a standalone Oxigraph server) is the same session with an HTTP transport.
  Changing the database is a configuration change; no handler changes.
- The `GraphSource` port stays the seam: `run(query, window, timeout) -> Answer`. `LocalSource` is retired from the
  server once the answers are shown equal (below), and stays in the editor.

What must hold before the local path can go (each is a test; only the first is covered today, by the 14 tests in
`tests/live/test_oxigraph_conformance.py`; paging and CONSTRUCT/DESCRIBE are not verified yet):

1. SELECT and ASK answers equal a local graph's (columns, rows, query type): covered by the Oxigraph conformance.
2. Paging matches: a window with one spare row says "more" without a total. The API and the MCP must stop promising a
   total they cannot get from an endpoint (`row_count` is optional in the answer). **This is a visible change for API
   clients** that read the total of a file's answer today, so it needs its own decision before `LocalSource` leaves
   the server.
3. CONSTRUCT and DESCRIBE come back as triples, one cell a row.
4. Unsaved edits are not a server concern: the editor (TUI) keeps building its graph from the in-memory taxonomy, as
   it does now. Only the server side uses the endpoint path.

## Order of work (each step is a mergeable PR)

1. **Move the endpoint branches behind `Knowledge`**, one PR each, no behaviour change. Done: the `get_entity`
   branch (#506). To do: the tool list, the vocabulary facts, the two tool branches in `mcp_server`, the four in
   `mcp_context`. Then `session_of(tax)` bundles `Knowledge`, `GraphSource` and the three lookups, carried in
   `CallContext`.
2. **The endpoint session.** `EndpointSession` with two transports, HTTP (`url`, `credentials`) and the embedded
   Oxigraph store (a file is loaded into it). The HTTP one is first: `EndpointSession(url, credentials)` over the existing `live_*` modules. It is mostly
   wiring: `live_source` runs queries, `live_overview`/`live_entity`/`live_search`/`live_vocabulary` answer the
   rest, `endpoint_credentials`, `live_breaker` and `live_guard` stay as they are. It needs no `Taxonomy`, so the
   placeholder taxonomy that carries `LIVE_ENDPOINT_ATTRIBUTE` goes away at the end of step 3.
3. **Move the tools one family at a time** (model tools, vocabulary, `run_sparql`, traces) to take a
   `QuerySession`. Each PR deletes imports from `mcp_server`/`mcp_context` and `live_endpoint_of(tax)` branches.
4. **Contract: the MCP imports no `graph_api`, `store`, `graph_source` or `live_*`**, and **the API routes of the
   query side import no `store` and no `nav`** (they take the session too; this is what lets a server run without the
   editor model).
5. **The fake and the contract suite**, then move the MCP tool tests onto the fake.
6. **Configuration and entry point.** Endpoint URL, credentials, public base URL and trace sink come from
   environment/config (Phase 7); a `ster-query` entry point and composition root that installs only the query-side
   ports; the CLI keeps installing the workstation ones.
7. **Packaging.** Split the wheel: `ster-query` (MCP, API, `live_*`, trace library, and `pyoxigraph` because the embedded store
   is the default adapter; no `textual`) and `ster` (TUI, editor, store) depending on it.
8. **The HTTP client adapter** (the MCP in one process, the API in another), only if a deployment needs the two apart.

**Checkpoint of the objective:** in a clean environment that installs only `ster-query`, start it against a
configured endpoint (a local Fuseki or Oxigraph in CI) and answer `run_sparql`, `get_overview`, `get_entity`,
`search_entities` and `get_vocabulary` over the MCP and `/api/sparql_query` over HTTP, with `textual` and the
editor model absent from the environment. Run nightly, as the plan's profile smokes.

## Independence from a store

The query side talks to an endpoint through the SPARQL protocol and nothing else. What that rules out and in:

- No store-specific query: the `live_*` queries use SPARQL 1.1 only. Where a store offers more (a full-text index,
  named graphs, repository ids), that is a **per-endpoint option** in the configuration, off by default, and the
  generic query is the fallback. I have not verified `live_entity`/`live_search` against GraphDB, Fuseki and
  Oxigraph yet; step 2 includes a **conformance test per store** (a container each, in the nightly smoke), and the
  results decide which options exist.
- No local copy: the endpoint session never loads the graph (`live_source` pushes the window to the endpoint).
- The read-only guard stays in the MCP and the API. It is a check on the query text, so it is a second line, not the
  first: the deployment should give the endpoint **read-only credentials**, and the configuration documents that.

## Decisions I would make, and the one I need

- Keep `GraphSource` where it is for now: it is the file/endpoint source port, and the MCP's `run` delegates to it
  through the adapter. Step "graph-sources split" is independent and can come before or after.
- One `QuerySession` rather than four small ports: a tool call uses all of them for the same graph, and the plan
  says interfaces are shaped by the consumer. If it grows past ten methods, split it then.
- `Taxonomy` stays visible in the in-process adapter only.
- The HTTP client adapter (step 8) becomes optional: the objective needs the MCP and the API in one process on an
  endpoint, which the in-process endpoint session already gives. Build it when two processes are wanted.
- **Needs a decision:** which stores must the nightly conformance test cover first? I would start with Oxigraph
  (already a dependency, trivial to start) and the one you deploy (GraphDB?), and add Fuseki after.
