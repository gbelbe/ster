# Target architecture: independently deployable pieces

Status: **proposal for discussion**, drawn from the principles stated on 2026-10-19. Nothing here changes
behaviour yet. It builds on [decoupling-adapters.md](decoupling-adapters.md) (the method: ports owned by the
consumer, a composition root per deployable) and tells that work *where it is going*.

Two beginner guides, with examples from ster, explain the vocabulary used below:
[dependency inversion, injection and the composition root](guides/dip-explained-with-ster.pdf) and
[hexagonal architecture (ports and adapters)](guides/hexagonal-architecture-explained-with-ster.pdf).

## 1. Principles

1. **The TUI is decoupled from the web visualisations.** The terminal editor (ontologies and taxonomies) does not
   depend on the graph, timeline or map views.
2. **query-graph runs alone, or with the viz libraries when they are installed.** With them it can show a result
   visually: a map or a timeline for geographic or temporal data, the graph view for a graph result. Without them
   it works fully and simply returns data.
3. **One common, independent API layer.** query-graph and every visualisation depend on it, never on each other.
4. **The MCP layer is cut so it can evolve** (new tools, new transports) without touching the rest.
5. **Independent deployment.** For example: query-graph on its own, with or without the viz, reached by an agent
   that is *not* on the same machine. So nothing may assume `localhost`, a shared file system or a local browser.
6. **The visualisation tools are chosen one by one**, whatever the deployment: graph, map, timeline, and tools
   not written yet. Installing a tool makes it available; configuring it turns it on.

Two families of use have to work, each in variants:

| Family | Variant | What runs |
|---|---|---|
| **1. Workstation** | 1a. TUI alone | the editor, no web stack |
| | 1b. TUI with viz | the editor, plus the local views it opens |
| | 1c. TUI with viz and agents | the above, plus the agentic query service (MCP) and the local agent app |
| **2. Server side** | 2a. query-graph: API + MCP | a service reached by an agent in the cloud or on a server |
| | 2b. API + viz, no agent | a service that serves the views to browsers |

## 2. Where the code stands today

A measurement of the static imports between groups of `ster/` modules (imports inside functions included):

| From to | Imports | What it tells us |
|---|---|---|
| query / MCP to viz | **4** | A very small seam: `view_links` and `time_shapes`, used by `mcp_context`, `mcp_server`, `mcp_views`. This is what stops query-graph from running without the viz. |
| viz to query / MCP | **0** | Clean: the graph view no longer runs a query; the graph tool asks the server's own query route. An import contract keeps it at zero. |
| TUI to viz | **11** | `geo_shapes`, `time_shapes`, `viz_shared`, `viz_vowl` (and its `_claim`, `_render`) used by the TUI's actions and query screen. |
| viz to `api` / `api_server` | **5** | The pages reach into the server's lifecycle and settings. |
| `api` to viz | **8** | `api.py` serves the pages itself and imports their renderers. |
| plugins to query / MCP | **12** | `query_trace` and `talk_to_graph`. |

Charts exist already, but in the wrong place: the chooser (`viz.js`) and the Chart.js mounting live inside
`agent-app`, not behind a contract (see 5.1).

Pieces that already point the right way, and are kept: `GraphSource` (a window of rows from a file or an
endpoint, `graph_source.py`), `mcp_server.py` (a transport-free JSON-RPC layer), `view_links.py` (returns a URL and
a reason, never opens anything), `mcp_views.py` (a client of the HTTP API, not a second implementation), the
`ViewerServer` and `CommitCheck` ports, and `agent_app` (a separate package that talks to ster over MCP and HTTP).

## 3. The bricks

The unit of composition is a **brick**: a package that has one reason to exist, depends only on bricks below
it, and can be left out. Every deployment in section 4 is a list of bricks.

```mermaid
flowchart TB
    subgraph editor["Editor side"]
        TUI["ster-tui<br/>TUI + nav"]
        EXT["editor extensions<br/>semanticlint, semanticdiff"]
        TC["taxonomy-core<br/>model, operations, validation,<br/>TaxonomyService,<br/>TaxonomyRepository port"]
        TS["taxonomy-store<br/>adapter: files, graph I/O"]
    end

    subgraph query["query-graph (the agent-facing query service)"]
        AGENT["agent-app<br/>talk to graph (local client)"]
        MCP["mcp<br/>tool registry + transports"]
        HTTP["graph-http<br/>REST routes, auth, page host"]
        API["graph-api<br/>use cases, GraphService,<br/>read contract, view registry"]
        GC["graph-core<br/>GraphSource port, guard,<br/>shaping, traces"]
        GS["graph-sources<br/>adapters: file, SPARQL endpoint"]
    end

    subgraph viz["viz tools: each optional, chosen one by one"]
        KIT["viz-kit<br/>page shell, shared assets,<br/>conformance suite"]
        VG["viz-graph"]
        VM["viz-map"]
        VT["viz-timeline"]
        VC["viz-charts<br/>Chart.js, moved from agent-app"]
    end

    ROOT["composition roots: ster, ster-query<br/>the only code that sees both sides of a port"]

    TUI --> TC
    EXT -. "plugs into" .-> TUI
    AGENT -- "MCP" --> MCP
    AGENT -- "HTTP" --> HTTP
    HTTP --> API
    API --> GC
    TS -- "implements<br/>TaxonomyRepository" --> TC
    GS -- "implements GraphSource" --> GC
    ROOT -. "adapter for the TUI's<br/>view port" .-> TUI
    ROOT -. "adapter for the MCP's<br/>query port" .-> MCP
    ROOT --> HTTP
    ROOT --> TS
    VG --> KIT
    VM --> KIT
    VT --> KIT
    VC --> KIT
    KIT -- "implements VizTool,<br/>mounted through the page host" --> API
```

| Brick | Owns | Depends on | Must not import |
|---|---|---|---|
| `graph-core` | the `GraphSource` port, the read-only guard, shaping policy, traces | nothing of ster | tui, viz, mcp, api, http, editor, graph-sources |
| `graph-sources` | the adapters of that port: local file, SPARQL endpoint (credentials, cache, probe) | `graph-core` | tui, viz, mcp, api, editor |
| `graph-api` | the **application**: the use cases (run a query, schema, vocabulary, search, entity detail), the `GraphService` driving port, the versioned read contract (types), the **view registry and the `VizTool` contract it owns**, `ResultProfile`, capabilities. "API" here means the programmatic API, not HTTP | `graph-core` | tui, viz, editor, fastapi or any web framework, graph-http |
| `graph-http` | the **driving adapter** over `GraphService`: REST routes, auth, the page host that viz tools mount into, OpenAPI | `graph-api` | tui, viz, editor, mcp |
| `mcp` | the JSON-RPC wire, the MCP tool registry, transports (stdio, HTTP), **the small query port it consumes** | nothing of ster: the port is its own | tui, viz, editor model, graph-api, graph-http, graph-core |
| `agent-app` | the local "talk to graph" page and its agent drivers | MCP and HTTP only (already so) | everything else |
| `viz-kit` | the page shell, the shared front-end assets, the conformance suite | the `VizTool` contract of `graph-api` | tui, mcp, editor |
| `viz-graph`, `viz-map`, `viz-timeline`, `viz-charts` | one view each: its page, its assets, its test of "can this result be shown this way". `viz-graph` shows graph-shaped **query results only** (decided); the ontology of the TUI reaches it as a file read through a `graph-sources` adapter, not through the editor model | `viz-kit` | each other, tui, mcp |
| `taxonomy-core` | the editor's **application**: model, operations, validation, `TaxonomyService` (the driving port), and the **`TaxonomyRepository` port** it owns | nothing of ster | any adapter, file or graph I/O, taxonomy-store |
| `taxonomy-store` | the **driven adapter** of that port: reading and writing taxonomy files and graphs (today `ster/store/`), plus an in-memory fake for tests | `taxonomy-core` | tui, viz, graph-*, mcp |
| `ster-tui` | the terminal editor, **and the port it uses to open a view** | `taxonomy-core`; ports for everything else | viz, api, mcp, graph-core |
| editor extensions | semanticlint, semanticdiff | `ster-tui` ports | viz, api |

### 3.1 The dependency rule these bricks follow

The checklist the design is held to (Dependency Inversion Principle, ports and adapters):

1. **The consumer owns the interface.** `ster-tui` owns the port it uses to open a view; `mcp` owns the query port it
   consumes; `graph-api` owns `VizTool`; `graph-core` owns `GraphSource`; `taxonomy-core` owns `TaxonomyRepository`. No interface lives with its implementer.
2. **Source dependencies point at the abstraction.** Implementers (`graph-sources`, `viz-*`, the adapters in the
   composition roots) import the interface; the consumers never import them.
3. **Concrete wiring happens in one place per deployable**: the composition roots `ster` and `ster-query`. They are the
   only code allowed to see both sides of a port. Bricks never build each other.
4. **Interfaces are small and shaped by the consumer** (the MCP query port has what MCP needs, not the whole service),
   so a test double is a few lines.
5. **Every port has a null or fake implementation** and a contract test run against the real adapters and the fake.
6. **Plugins are discovered by entry point** in the composition root, never imported by name in a brick.
7. **The rules are executable**: the import contracts in section 11 fail the build when a brick imports what it
   must not.

Two ports resemble each other: the TUI's "open a view" and the MCP's `ViewOpener`. They stay **two**, each owned by
its own consumer and shaped by it (the TUI lists and opens views; MCP returns a link for a named view). One adapter
in the composition root can implement both over the same `graph-api` view registry.

### 3.2 The same bricks read as hexagons

This is a ports-and-adapters (hexagonal) design, and the bricks map onto it. There are two application cores, each
with its own ports, and a small third one:

- **The editor hexagon.** Core: `taxonomy-core`. Driving adapter: `ster-tui` (and the CLI). Driven adapters:
  `taxonomy-store`, the commit check, the viewer server.
- **The query hexagon.** Core: `graph-api` over `graph-core`. Driving adapters: `graph-http`, and `mcp` through its
  query port. Driven adapters: `graph-sources`, the trace sink, the view catalog (the viz tools).
- **The MCP hexagon.** `mcp` is an application in its own right: its core is the tool registry and tool logic, its
  driving adapters are the JSON-RPC transports (stdio, HTTP), and its **driven port is the query port**, which has an
  in-process adapter over `GraphService` and an HTTP-client adapter. That is why `mcp` owns a port instead of calling
  the query core's driving port directly: it can run apart from the query service.

| Kind | Port | Owned by | Adapters | Fake |
|---|---|---|---|---|
| Driving | `TaxonomyService` | `taxonomy-core` | `ster-tui`, CLI | none needed |
| Driving | `GraphService` | `graph-api` | `graph-http`, the MCP in-process adapter, the TUI view adapter | none needed |
| Driving | the MCP tool surface | `mcp` | stdio, streamable HTTP | a client double |
| Driven | `TaxonomyRepository` | `taxonomy-core` | `taxonomy-store` | in-memory repository |
| Driven | `GraphSource` | `graph-core` | `graph-sources` (file, endpoint) | `FakeEndpoint`, in-memory source |
| Driven | `TraceSink` | `graph-core` | file, stdout, a collector | in-memory sink |
| Driven | view catalog (`VizTool` as seen by the core: descriptor and `offer`) | `graph-api` | the `viz-*` bricks | a fake tool, none installed |
| Driven | the MCP's query port | `mcp` | in-process over `GraphService`, HTTP client | a fake query service |
| Driven | the TUI's view port (`ViewerServer`) | `ster-tui` | the local server adapter | null object |
| Driven | `CommitCheck` | the git manager | the semanticlint plugin | no-op check |

Two rules from the hexagonal pattern the bricks must keep: **no framework or I/O library inside a core** (so
`fastapi`, `starlette`, `rdflib` file reading and the file system stay in adapters), and **the core never knows which
adapter is plugged in**. Section 11 turns both into import contracts.

### 3.3 As built: driving adapters, driven ports and composition roots

Sections 3 and 3.2 describe where the code is going. This one shows what exists on `main` now, so a reader can tell
a finished seam from a planned one. Solid boxes are built; dashed boxes are planned.

**The rule the picture shows.** A *driving* adapter calls the application (a person at a terminal, a command, an HTTP
client, an agent). A *driven* adapter is called by it (files, git, a SPARQL endpoint, a viewer, the viz tools). The
application owns the port in between, so it never imports what answers. The **composition root** is the one place that
imports both sides and joins them. The command line and the terminal UI are **peers**: neither imports the other
(import contracts "the command line imports no TUI module" and "the TUI imports no command-line module").

```mermaid
flowchart LR
    subgraph DRIVING["DRIVING ADAPTERS: they call the application"]
        direction TB
        TUI["ster.tui<br/>terminal editor"]
        CLI["ster.cli<br/>commands"]
        API["ster.api<br/>REST routes and pages"]
        MCPS["ster.mcp_server<br/>read-only MCP tools"]
        AGENT["agent-app<br/>client of MCP and HTTP"]
    end

    subgraph APPS["APPLICATIONS: each owns its ports"]
        direction TB
        ED["Editor application<br/>ster.core, model, operations"]
        QRY["Query application<br/>Knowledge, GraphSource,<br/>graph_api use cases"]
    end

    subgraph PORTS["DRIVEN PORTS"]
        direction TB
        P1["TaxonomyRepository<br/>TaxonomyGraphs"]
        P2["ViewerServer<br/>ViewCatalog"]
        P3["FileActivity"]
        P4["GraphSource<br/>Knowledge"]
        P5["VizTool contract<br/>ViewOpener"]
        P6["EditorLauncher<br/>(used by the CLI)"]
        P7["Talk to graph slots:<br/>vocabulary, MCP endpoint"]
    end

    subgraph DRIVEN["DRIVEN ADAPTERS"]
        direction TB
        A1["ster.store<br/>files, graph I/O"]
        A2["viewer_server, view_catalog<br/>local web server"]
        A3["ster.git<br/>commit history"]
        A4["graph sources<br/>local file, SPARQL endpoint"]
        A5["viz tools<br/>graph, map, timeline, charts"]
        A6["ster.tui.launcher<br/>opens the editor"]
        A7["compose.file_vocabulary<br/>compose.mcp_endpoint"]
    end

    TUI --> ED
    CLI --> ED
    API --> QRY
    MCPS --> QRY
    AGENT -- "MCP, HTTP" --> MCPS
    AGENT -- "MCP, HTTP" --> API
    CLI --> P6

    ED --> P1
    ED --> P2
    ED --> P3
    ED --> P7
    QRY --> P4
    QRY --> P5

    A1 -. implements .-> P1
    A2 -. implements .-> P2
    A3 -. implements .-> P3
    A4 -. implements .-> P4
    A5 -. implements .-> P5
    A6 -. implements .-> P6
    A7 -. implements .-> P7

    ROOT["COMPOSITION ROOT<br/>ster.compose: wire() and main()<br/>the only module that imports both sides"]
    ROOT == "installs the adapters" ==> PORTS
    ROOT -. "starts" .-> DRIVING

    QROOT["ster-query root<br/>(planned, phase 7)"]:::planned
    QROOT -.-> QRY

    classDef planned stroke-dasharray: 5 5
```

The TUI appears twice on purpose. Facing a person it is a driving adapter; facing the CLI it is a driven adapter,
because `ster show` asks the `EditorLauncher` port to open an editor and `ster.tui.launcher` is what answers. That is
how two peers meet without importing each other.

#### The composition roots

| Root | What it wires | State |
|---|---|---|
| `ster.compose` (`wire()`, `main()`) | the `ster` command: viewer server, view catalog, repository, graphs, file activity, editor launcher, Talk to graph's vocabulary and MCP endpoint, the web app. The `ster` script and `python -m ster` start here; the tests call `wire()` | built |
| `ster.api` per request | the MCP call context: the query source of the open file, the view opener (`HttpViewOpener`) and whether the caller is local | built |
| `agent_app.cli` | the separate agent app: its own wiring, talking to ster over MCP and HTTP only | built |
| `ster.query_trace.cli` | the standalone trace library's own command (`ster-trace`) | built |
| `ster-query` | only the query side, without the editor: an MCP and HTTP service with no TUI | planned (phase 7) |

#### The ports

| Port | Owned by | Used by | Adapter | Installed through | State |
|---|---|---|---|---|---|
| `TaxonomyRepository` | `ster/core/ports.py` | TUI, editor core | `store.repository.FileRepository` | `ster.tui.repository` slot | built |
| `TaxonomyGraphs` | `ster/core/ports.py` | TUI | `store.graphs.StoreGraphs` | `ster.tui.graphs` slot | built |
| `ViewerServer` | `ster/core/ports.py` | TUI | `viewer_server.ApiServerViewer` | `ster.tui.viewer_server` slot | built |
| `ViewCatalog` | `ster/core/ports.py` | TUI | `view_catalog.ApiViews` | `ster.tui.view_catalog` slot | built |
| `FileActivity` | `ster/core/ports.py` | TUI overview | `git.activity.GitActivity` | `ster.tui.file_activity` slot | built |
| `EditorLauncher` | `ster/core/ports.py` | CLI | `tui.launcher.TuiEditor` | `ster.cli._editor` slot | built |
| `GraphSource` | `ster/graph_source.py` | query side, MCP | `LocalSource`, `live_source.LiveSource` | `source_of(taxonomy)` | built |
| `Knowledge` | `ster/knowledge.py` | MCP tools | `LocalKnowledge`, `LiveKnowledge` | `knowledge_of(taxonomy)` | built; the MCP does not yet own it as its own port |
| `ViewOpener` | `ster/mcp_views.py` | MCP view tools | `HttpViewOpener` | the call context | built |
| `VizTool` (with `PageHost`, `DataAccess`) | `ster/viz_tool.py` | the web host | graph, map, timeline, charts | entry point `ster.viz_tools` | built |
| Talk to graph vocabulary and MCP endpoint | the plugin | the plugin | `compose.file_vocabulary`, `compose.mcp_endpoint` | `talk_to_graph.install_*` | built |
| `ServerApp` | `ster/server_app.py` | the server lifecycle | `compose.load_server_app` | `server_app.install` | built |
| the MCP's own query port | `mcp` | MCP tools | in-process and HTTP client | not yet | planned (phase 7) |

#### What is not clean yet

- The TUI still reads its ports from module-level install slots, but the root now fills them all with one
  `Ports` object (`ster/tui/ports.py`). The slots stay: they are the seam the tests already use, and merging their
  storage would rewrite those tests without changing a behaviour.
- The TUI no longer names a plugin module outside the plugin's own screens (`ster/tui/plugins/*_ui`): lint and the
  agent are ports (`ster/tui/lint.py`, `ster/tui/agent.py`), the query-trace panel is a TUI screen, and a contract holds
  each. Plugins are still found by name in the root, not by entry point; that is left for when a plugin ships apart.
- The TUI still reaches `store` through `entity_source`, and `sparql_query` through its query screen. Each is one
  import path and a small port; together with `config_modal`, `tui.detail` and `nav.logic` they hold most of what is
  left of the app's reach (about 200 modules, 140 at best).
- `graph-sources` is split from `graph-core` at the port: `ster/graph_source.py` imports no adapter (a contract) and
  `ster/sources.py` picks the source. `live_guard` still imports the endpoint module, and `Knowledge` is not yet the
  MCP's own port. The second is in the deferred phase 7.

## 4. Profiles: five compositions of the same bricks

```mermaid
flowchart LR
    subgraph W["1. Workstation"]
        W1["1a. TUI alone<br/>ster-tui + taxonomy-core<br/>+ taxonomy-store"]
        W2["1b. TUI with viz<br/>+ graph-api, graph-http, graph-core, graph-sources<br/>+ the viz tools you chose"]
        W3["1c. TUI with viz and agents<br/>+ mcp, agent-app"]
        W1 -- "adds" --> W2
        W2 -- "adds" --> W3
    end
    subgraph S["2. Server side"]
        S1["2a. query-graph<br/>graph-core + graph-sources + graph-api + mcp<br/>(+ graph-http if REST is wanted; no viz, no editor)"]
        S2["2b. API + viz<br/>graph-core + graph-sources + graph-api + graph-http<br/>+ the viz tools you chose<br/>(no mcp, no agent)"]
    end
```

| Profile | Bricks installed | Entry point (a composition root) | Reached by |
|---|---|---|---|
| 1a. TUI alone | `taxonomy-core`, `taxonomy-store`, `ster-tui`, editor extensions | `ster` | the person, in a terminal |
| 1b. TUI with viz | 1a + `graph-core`, `graph-sources`, `graph-api`, `graph-http`, `viz-kit`, **chosen** `viz-*` | `ster` (starts a local server on demand) | the person, plus a local browser |
| 1c. TUI with viz and agents | 1b + `mcp`, `agent-app` | `ster` | the person, a local browser, a local agent |
| 2a. query-graph | `graph-core`, `graph-sources`, `graph-api`, `mcp` (+ `graph-http` when a REST client is needed) | `ster-query` | an agent in the cloud or on a server |
| 2b. API + viz | `graph-core`, `graph-sources`, `graph-api`, `graph-http`, `viz-kit`, **chosen** `viz-*` | `ster-query --no-mcp` | browsers |

The two entry points differ only in the **composition root** that picks the concrete classes. The bricks are
the same, so a view written once appears on the workstation and on the server.

## 5. Choosing the viz tools

A viz tool is a brick that plugs into the query side through one contract, owned by `graph-api`. In hexagonal terms
the contract has two roles that one plugin object fulfils: a **driven** role (the core asks "what view fits this
result?", through `descriptor` and `offer`) and a **driving** role (the tool's pages call the core, registered
through `mount` into the page host that `graph-http` implements):

```python
# sketch: owned by graph-api, implemented by each viz-* brick
class VizTool(Protocol):
    contract_version: int                         # 1; the kit refuses a tool built for another one
    descriptor: ViewDescriptor                    # name, label, description, parameters (JSON Schema), accepts

    # driven role: the core asks the catalog
    def offer(self, profile: ResultProfile) -> ViewOffer | None:
        """A label and a link if a result with this profile can be shown this way; None, with the reason, otherwise."""

    # driving role: the tool's pages call the core
    def mount(self, host: PageHost) -> None:
        """Register this tool's page routes and its static assets under /views/<name>/."""

    def samples(self) -> ToolSamples:
        """A result it can show, one it cannot, one with hostile text: what the conformance suite runs on."""
```

- **Installed is not enabled.** Installing `viz-map` makes it discoverable (a Python entry point in the group
  `ster.viz_tools`); a setting such as `viz.enabled = ["graph", "map"]` turns on the tools you want. The server
  can therefore carry every tool in its image and expose only some.
- **A new tool is one brick.** `viz-charts` implements `VizTool`, depends on `viz-kit` only, and appears in the
  offers and in the pages with no change in `graph-api`, the TUI or MCP. That is the test of the design.
- **`ResultProfile` is the one place that decides what kind of data a result is**, and it belongs to the core
  (`graph-api`), not to any tool: which columns are measures, categories, dates, coordinates or IRIs, whether the
  result is an aggregate, whether it is graph-shaped. It is a pure function of the result. Each tool's `offer` only
  decides from the profile whether its view fits (the map wants coordinates, the timeline wants dates, charts want a
  measure with a category or a date). Today the same classification is spread over `view_links`, `geo_results`,
  `time_results`, the TUI and the JavaScript of `viz.js`.
- **No tool installed means no links**, and nothing breaks: `run_query` returns the data.
- Links are built from a configurable **public base URL**, never from `127.0.0.1`, so a remote agent or browser
  gets an address it can reach.

### 5.1 `viz-charts`: moving what exists

A charting library is already in the code, inside `agent-app`: `viz.js` looks at a result table and picks a chart
(a key figure for one row, a line for a date and a measure, bars for a category and a measure, a doughnut for a few
positive parts, grouped or stacked bars for two categories, a scatter for several measures), then builds a
Chart.js configuration; `index.html` mounts it. It is pure logic with no DOM, tested under node, which makes it
the easiest viz tool to move. What changes:

- **It becomes a viz brick**, so any page that shows results (the agent page, the server views, the TUI's viewer)
  gets charts from one place instead of `agent-app` owning them. `agent-app` becomes a consumer, through the same
  views mechanism as the map.
- **Aggregates are its natural input.** A `GROUP BY` result (a category and a count or a sum, a date and a total)
  is what `ResultProfile` flags as an aggregate. The charts tool's `offer` returns a link and the recommended chart
  kind with its reason; `viz.js` stays the code that draws it.
- **Chart.js is vendored**, with its version pinned, not loaded from a CDN: a server behind a firewall, or offline,
  must still draw charts.
- **It hands geography and time to the other tools.** Today `viz.js` already says "no chart: the ster map is embedded"
  for latitude and longitude, and builds a time frieze for dates. In the target those are `viz-map` and
  `viz-timeline`; each tool's `offer` decides from the same `ResultProfile`, and charts keeps to what is charts.
- **One rule, one place.** The rules for "what kind of data is this" now exist in JavaScript (`profile`) and, for the
  map and the timeline, in Python (`geo_results`, `time_results`). Decided: one copy, the core's `ResultProfile`
  in Python; the tools decide from it and the page only draws (section 13).

## 6. The viz tool kit: adding, replacing and testing a tool

The point of the contract is that a viz tool can be added, replaced or tried without touching the API, MCP, the
TUI or the central test suite, and without anyone testing dependencies by hand. Two things make that true: the
platform **derives** everything it can from the tool's descriptor, and `viz-kit` ships a **conformance suite**
that any tool runs against itself.

```mermaid
flowchart LR
    subgraph author["What the author of a tool writes"]
        D["descriptor<br/>name, label, parameters"]
        O["offer(profile)"]
        M["mount(host)<br/>routes + assets"]
        SM["samples<br/>shows, does not show, hostile"]
    end
    EP["entry point<br/>ster.viz_tools"]
    REG["graph-api<br/>tool registry"]
    subgraph free["What the platform derives"]
        A1["API: /views/name routes,<br/>/api/capabilities"]
        A2["query service: links on results"]
        A3["MCP: show_view tool<br/>built from the descriptor"]
        A4["TUI: Open in label action"]
    end
    subgraph tests["What the test suite derives"]
        T1["conformance suite<br/>(from viz-kit.testing)"]
        T2["profile matrix entry"]
        T3["golden tools/list"]
    end
    D --> EP
    O --> EP
    M --> EP
    EP --> REG
    REG --> A1
    REG --> A2
    REG --> A3
    REG --> A4
    SM --> T1
    REG --> T2
    A3 --> T3
```

| The author writes | The platform derives, with no hand-wiring |
|---|---|
| A **descriptor** | its entry in `/api/capabilities`, its own `show_<view>` MCP tool, built from its parameters, the "Open in ..." action of the TUI, `ster views list` |
| `offer(profile)` | the links the query service returns, so graph query, MCP and the TUI all show the same offer |
| `mount(host)` | the routes of the API app, asset serving, the OpenAPI entries |
| **Samples** | its place in the conformance suite and in the test matrix |

A tool is declared with one entry point in the group `ster.viz_tools`. Installing it makes it appear everywhere in
the right-hand column; turning it on is a setting.

### 6.1 The conformance suite

`viz-kit` ships a test base class. A new tool's whole test file can be:

```python
from ster_viz_kit.testing import VizToolConformance

class TestCharts(VizToolConformance):
    tool = "charts"            # its entry-point name
```

| # | Check | What it proves |
|---|---|---|
| 1 | **Discovery** | the entry point loads; the descriptor is valid; the name is unique; the parameter schema is real JSON Schema; the contract version is supported |
| 2 | **Isolation** | importing the tool loads no TUI, MCP or editor model (a subprocess and `sys.modules`): the dependency test nobody does by hand |
| 3 | **`offer`** | the positive sample gets a link built from the public base URL (no `localhost` when one is set); the negative one gets `None` and a reason; it runs with the network blocked, so it is pure |
| 4 | **Mount** | routes stay under the tool's own prefix and collide with no other tool; every referenced asset exists; none points to an external CDN (an offline server must still work) |
| 5 | **Page smoke** | each page answers 200 against a fake API, in normal and embed mode; the fake API records every call, and the suite asserts the page used only the declared read contract |
| 6 | **Untrusted data** | the hostile sample (script tags, quotes in cell values) comes out escaped: results can come from a remote endpoint nobody controls |
| 7 | **Projections** | the MCP `show_<view>` tool built from the descriptor accepts the sample arguments; the TUI's list of available views includes the tool for the positive sample |
| 8 | **Clean install** | the tool plus the platform minimum, in a fresh environment, starts and answers one call (profile 2b) |

The platform provides the test furniture: a `FakeGraphApi`, a library of generic samples (geographic, temporal,
graph-shaped, plain table, empty, very large, hostile), a bare `PageHost`, and an optional headless-browser
fixture for a slow "the page draws something" check.

### 6.2 Replacing or trying a library

```mermaid
flowchart TB
    CFG["settings<br/>viz.enabled = map, map-next<br/>viz.default.map = map-next"]
    subgraph one["brick viz-map"]
        MAP["tool: map<br/>library A"]
    end
    subgraph two["brick viz-map-next"]
        MAPN["tool: map-next<br/>library B"]
    end
    REG["graph-api tool registry<br/>kind: map"]
    SAME["same samples, same conformance suite"]
    MAP --> REG
    MAPN --> REG
    CFG --> REG
    SAME -. "runs against both" .-> MAP
    SAME -. "runs against both" .-> MAPN
```

- **The library is a detail inside the brick.** Swapping a map or graph library changes one brick's assets. Its
  conformance suite and its own front-end tests decide whether it works; the API, MCP and TUI are untouched.
- **Side by side.** Two tools can coexist under different names, both enabled in a development profile, and be
  compared on the same samples in the same server. A setting picks the default for a kind; if two tools claim the
  same kind and no setting chooses, startup fails with a message that names both.
- **Dependencies belong to the brick.** Its extra declares the Python ones and its own lockfile pins the
  front-end ones. Checks 2, 4 and 8 replace testing dependencies by hand.
- **Contract version.** A tool declares the contract version it targets; the kit refuses a mismatch with a clear
  message, so a later change of contract does not break every tool at once.

### 6.3 The scaffold

`ster viz new <name>` would generate a brick with: the entry point, a descriptor, a page built from the `viz-kit`
shell, sample results, and a conformance test that **fails until `offer` is written**. A new tool starts
test-first, and the author sees what is missing from the failures.

### 6.4 How a new tool enters the test suite without editing it

- The central tests iterate over the installed entry points, so a new tool is picked up on its own. Because only
  *installed* tools are covered, CI installs all of them in the development environment, and also runs each tool
  alone in a minimal one.
- The golden `tools/list` and `initialize` outputs per profile are regenerated with an update flag; the diff shows
  exactly what the new tool added.
- A change in one tool's brick selects its conformance suite, its front-end tests and the profiles that contain it.

### 6.5 Limits

- **Conformance is not visual correctness.** It proves the tool plugs in, escapes data and stays isolated. Whether
  the map looks right needs the tool's own DOM assertions, or review. Pixel snapshots are best avoided (flaky).
- **Shared assets couple tools.** CSS and JavaScript in `viz-kit` are global to a page; each tool needs its own
  namespace, or two tools on one page will clash.
- **A tool that needs new data** either uses the existing read contract or owns an endpoint under
  `/views/<name>/api/...` built on the `GraphService` interface. It must not import `graph-core` internals; check 5
  catches the first case.

## 7. Workstation: how the TUI adapts to what is installed

```mermaid
flowchart LR
    subgraph P1["1a. TUI alone"]
        T1["TUI"]
        N1["ViewerServer = none<br/>capabilities: no views, no agent"]
        T1 --> N1
    end

    subgraph P2["1b. TUI with viz"]
        T2["TUI"]
        L2["local graph-http + graph-api<br/>+ chosen viz tools<br/>(started by the composition root)"]
        B2(["browser"])
        T2 -- "ViewerServer port:<br/>open this result in a view" --> L2
        B2 -- "pages + HTTP" --> L2
    end

    subgraph P3["1c. TUI with viz and agents"]
        T3["TUI"]
        L3["local graph-http + graph-api + mcp<br/>+ chosen viz tools"]
        A3["agent-app + local agent"]
        T3 -- "ViewerServer port" --> L3
        A3 -- "MCP + HTTP" --> L3
    end
```

- The TUI asks the existing `ViewerServer` port (widened to *open a result in a view* and *which views exist*).
  With no server installed the answer is "none", and the TUI **does not offer** view actions or "talk to graph"
  (the same `check_action` mechanism it already uses for the agent key). The editor never imports a viz brick.
- In 1b and 1c the composition root of `ster` starts one local server (`graph-http` over `graph-api`) that mounts the chosen viz
  tools and, in 1c, MCP. The TUI, the browser and the agent are three clients of it.
- The agentic variant needs nothing the server variant does not: the local agent talks MCP over a local
  transport, exactly as a remote agent talks it over HTTPS.

## 8. Server side

```mermaid
flowchart LR
    subgraph A["2a. query-graph: API + MCP"]
        AG(["agent: cloud or server side"])
        PX1["reverse proxy<br/>TLS"]
        Q["mcp + graph-api + graph-core<br/>read-only, token auth"]
        D1[("SPARQL endpoint<br/>or .ttl")]
        AG -- "MCP over HTTPS + token" --> PX1
        PX1 --> Q
        Q --> D1
    end

    subgraph B["2b. API + viz, no agent"]
        BR(["browser"])
        PX2["reverse proxy<br/>TLS"]
        V["graph-http + graph-api<br/>+ chosen viz tools<br/>graph-core"]
        D2[("SPARQL endpoint<br/>or .ttl")]
        BR -- "pages + HTTP" --> PX2
        PX2 --> V
        V --> D2
    end
```

What a server profile adds to what exists today:

- **Auth and TLS at the edge**: a bearer token on every MCP and API call (existing), TLS terminated by the proxy. In
  2b the viz pages use the same token as the API (decided); no separate viewer login.
- **Public base URL** in the configuration, used for every link a result carries.
- **No local assumptions**: no browser opened, no file path leaked in an answer, sources named in configuration.
- **Read-only by construction**: neither profile imports the editing routes or the editor model.
- **Stateless where possible**: traces go to a configurable sink, not a folder next to a file, so two instances can
  sit behind one address.

The same agent session in 2a, with and without a viz tool installed. `run_sparql` is the same in both; only the
second call depends on what is enabled:

```mermaid
sequenceDiagram
    autonumber
    participant Agent as Agent (cloud)
    participant MCP as mcp
    participant Svc as graph-api (GraphService)
    participant Src as GraphSource
    participant Tool as VizTool (map)

    Agent->>MCP: tools/call run_sparql (HTTPS, token)
    MCP->>Svc: run_query(sparql, window)
    Svc->>Svc: read-only guard, trace
    Svc->>Src: run(query, window)
    Src-->>Svc: rows (+ total if known)
    Svc-->>MCP: columns, rows, how to page
    MCP-->>Agent: data only
    alt the map tool is enabled
        Agent->>MCP: tools/call show_on_map (query)
        MCP->>Svc: show_view(map, query)
        Svc->>Svc: profile the result (ResultProfile)
        Svc->>Tool: offer(profile)
        Tool-->>Svc: link built from the public base URL
        MCP-->>Agent: link to the view
    else not installed or not enabled
        Note over Agent,MCP: show_on_map is not in tools/list,<br/>the agent cannot ask for it
    end
```

## 9. Extension points and capabilities

```mermaid
flowchart LR
    subgraph groups["Extension points: Python entry point groups"]
        G1["ster.viz_tools<br/>viz bricks"]
        G2["ster.mcp_tools<br/>groups of MCP tools"]
        G3["ster.sources<br/>kinds of graph source"]
        G4["ster.editor_extensions<br/>TUI extensions"]
    end
    ROOT["composition root<br/>discovers the entry points,<br/>hands the lists to the registries"]
    ROOT -- "discovers" --> G1
    ROOT -- "discovers" --> G2
    ROOT -- "discovers" --> G3
    ROOT -- "discovers" --> G4
    CFG["settings: what is enabled"]
    CAP["Capabilities<br/>installed AND enabled"]
    G1 --> CAP
    G2 --> CAP
    G3 --> CAP
    G4 --> CAP
    CFG --> CAP
    CAP --> U1["TUI shows only the actions that exist"]
    CAP --> U2["GET /api/capabilities tells<br/>browsers and agents what is on offer"]
```

Four extension points follow from the four requirements: new viz tools, new MCP tool groups, new kinds of source
(a second kind of endpoint, a database), new editor extensions. The same mechanism serves all four, so one
discipline (a contract owned by the consumer, discovery by entry point, enabled by settings) covers the lot.

## 10. The two layers to cut with most care

**`graph-api` and `graph-http`.** Today `ster/api.py` (about 1,800 lines) mixes read routes (`/api/sparql_query`,
`/api/vocabulary`, `/api/search`, `/api/classes`, ...), view helpers (`/api/graph`, `/api/node-detail`,
`/api/locate`, `/api/timeline`), editing routes (`/api/relation`, `/api/entity-label`, `/api/class-parent`, ...)
and page routes (`/viz`, `/map`, `/timeline`), and it holds the use cases and the web framework together. Target:
the **use cases** become `graph-api` (no web framework in it), with a versioned **read contract** that MCP, the viz
tools and clients use; the **HTTP routes, auth and OpenAPI** become the driving adapter `graph-http`, with its schema
kept under test; the **editing routes** go out (they belong to the editor); the **view helpers and page routes**
move into the matching viz brick, mounted through `VizTool.mount` into the page host that `graph-http` implements.

**How a viz tool changes the MCP content.** Today viz leaks into the "general" MCP in four places: the tool list (`open_view`
and `get_timeline` are always listed), the input schema of `run_sparql` (`view`, `open` and the timeline-only
parameters), its result (`view_url`, `view_hint`, `view_groupings`, `view_unavailable`, `opened`), and `CallContext`
(`api_post`, `open_browser`, `inline_views`). Decided:

- **`run_sparql` only queries.** It has no `view` or `open` argument and returns data, nothing about views. An agent
  that wants to see the result calls a view tool next: one more call, and the general schema no longer depends on
  what is installed.
- **One tool per view** (`show_on_map`, `show_timeline`, `show_graph`, ...). A tool exists if and only if its viz brick
  is enabled; the MCP views group builds each one from the viz tool's **descriptor** (name, description, parameters), so
  a new viz tool adds its MCP tool without any MCP code. Each takes the query to show, or the same arguments as the
  descriptor says.
- **`get_timeline` is a view**, like the map: it becomes `show_timeline` in the views group. The data stays reachable
  through `run_sparql`; the timeline only displays it.
- a view tool's result is one generic `links` field filled by the service from the viz tool's `offer`, the same shape
  for every view;
- the call context splits into caller facts (general) and a `ViewOpener` port (views group): a local transport opens
  a browser, a remote one returns the link;
- **MCP reaches the query service through a port it owns** (run a query, schema, vocabulary, views). In 2a the
  composition root implements it in-process over `graph-api`; an HTTP-client adapter implements it when MCP runs apart
  from the API. MCP imports neither `graph-api` nor `graph-core`;
- the viz bricks never import MCP and MCP never imports them.

Still open: whether `tools/list` should have a size limit. With one tool per view the list grows with every viz tool, so
the golden `tools/list` per profile (section 11) will show the count; until we have seen it for the real profiles,
nothing is enforced.

**When the MCP goes online (kept for later).** Two questions were set aside because the MCP only runs on a workstation
today; they become real when it is reachable by a cloud or server agent (profile 2a):

- *Session state.* The MCP keeps per-session memory in its process (what was already told, reminders). Behind several
  instances it needs sticky sessions or a small store behind a port. Not needed for a single instance.
- *Authorisation per group.* Everything is read-only today. A future edit group would need its own token scope, so an
  agent can be given query rights only: a scope per tool group (`query`, `schema`, `views`, `edit`), checked by the HTTP
  adapter before the handler runs.

**`mcp`.** `mcp_server.py` is already transport-free, the right base. Add a **tool registry** (a tool is a small
object: name, schema, handler; a group of tools is a module), keep tools grouped by concern (query, schema, views,
the last present only when a viz tool is enabled), and make **transports adapters** (stdio for a local client,
streamable HTTP for a remote one) over the same handlers, with auth and the public base URL in the HTTP one.

## 11. Test strategy

The structure gives one rule: **a profile is tested as itself, and a change selects the tests of the bricks it can
reach.**

```mermaid
flowchart TB
    U["Unit: pure functions<br/>shaping, windowing, guard, detectors<br/>no I/O"]
    C["Contract: one suite per port,<br/>run against every adapter<br/>GraphSource: file, endpoint (fake)<br/>VizTool: graph, map, timeline, charts, none"]
    K["Component: one profile, in process,<br/>real wiring, fakes at the edges"]
    W["Wire: JSON-RPC golden transcripts,<br/>OpenAPI snapshot, auth cases"]
    F["Front-end: JS unit + one smoke page<br/>per viz tool against an API fake"]
    I["Import tests: profile X imports nothing<br/>from the bricks it excludes"]
    E["Profile smoke: clean environment with<br/>only that profile's packages,<br/>start, one real call"]
    U --> C --> K --> W --> E
    K --> F --> E
    C --> I --> E
```

| Layer | Proves | Fakes | Runs |
|---|---|---|---|
| Unit | rules and shaping | none | every PR |
| Contract | every adapter honours its port: the **same** assertions for each `VizTool` (the conformance suite of section 6; a new tool must pass it to be accepted), each `GraphSource`, each MCP tool group | `FakeEndpoint` (exists), in-memory source | every PR |
| Import tests | a profile does not drag in what it excludes: importing the TUI in 1a loads no web framework; importing `ster-query` in 2a loads no viz, no TUI, no editor model | none (a subprocess and `sys.modules`) | every PR; cheap |
| Component | each profile behaves as a whole | fake endpoint, fake tools, fake agent client | PRs touching its bricks |
| Wire | the protocol and HTTP contract did not drift | transcripts, schema file | every PR |
| Front-end | a view draws what the API gives it | static API fake | when a viz brick changes |
| Profile smoke | 1a to 2b each install, start and answer, with only their packages | a clean virtual environment per profile | nightly and on release |

Selection by change: a change in `viz-map` runs the `viz-map` contract and front-end tests and the smokes of 1b, 1c
and 2b, and nothing of 1a or 2a. A change in `graph-core` runs all query-side tests and the smokes that contain it.
`scripts/import_footprint.py` (proposed in #383) tracks how far the structure has come: the largest group of
modules that import each other, and how many modules a test file reaches.

### 11.1 Running only what a change can affect

Running every test for a one-line change is a symptom of a tangle, not of a big suite: today the median test file
reaches 263 of 304 modules, so almost any change can break almost any test. The target makes the answer to "what can
this change break?" a computation, not a guess.

**Four rules make the selection sound**

1. **Tests belong to a brick.** `tests/<brick>/` holds that brick's unit, contract and component tests, each with
   its own small `conftest`. The shared root `conftest` that today loads about half of ster for every test goes.
2. **A test may import only its own brick, the bricks below it, and fakes.** An import contract on the tests says so,
   like the contracts on the code. This is what makes the next two rules true.
3. **A consumer is tested against a fake of its port, never the real adapter.** The TUI is tested with a fake view
   launcher, MCP with a fake query port, the API with a fake `GraphSource`, a viz tool with a fake host. A change
   inside an adapter cannot break a consumer's test, because that test never loads the adapter.
4. **Each adapter is tested once, against the port's contract suite**, shared by every adapter of that port. Real
   wiring is tested only in the component tests of a profile and in the profile smokes.

**What a change selects** (computed from the static import graph, which the import contracts keep honest):

| The change is in | Tests that run |
|---|---|
| the inside of a brick, its public surface unchanged | that brick's tests, and the contract suites of any port it implements |
| an **adapter** (`graph-sources`, a `viz-*`) | its own tests and its contract suite; the consumers' tests do not run |
| a **port** (an interface a consumer owns) | the contract suite, every adapter of it, and the tests of the consumers (they use fakes, so they are quick) |
| the public surface of a brick | the tests of every brick that depends on it, and so on down the chain |
| a viz tool | its conformance suite, its front-end tests, and the component tests of the profiles that contain it |
| a file outside Python (a JS or CSS asset, a `.feature`, a setting) | the brick that owns the path; a path no brick owns runs everything |
| the tests or the selector itself | everything |

Examples. A change in `viz-map`: its conformance and front-end tests, plus the component tests of 1b, 1c and 2b;
nothing of the TUI alone (1a), MCP or the query side (2a). A change in the SPARQL endpoint adapter: its tests and the
`GraphSource` contract suite; no API, MCP or viz test. A change in the `GraphSource` port: the contract suite, both
adapters, and the quick tests of `graph-api` against its fake.

**Why the import graph and not coverage tracing.** The earlier attempt with `pytest-testmon` missed failures that
came from a module-level constant, because tracing sees executed lines, not the data a module defines at import.
The import graph is static, over-approximates (so errs towards running too much), and can be checked: a script
replays the last commits and compares the selection with what a full run would have failed.

**Safety nets, so a missed dependency cannot hide**
- The full suite runs on the main branch after every merge, nightly, and on release; a failure there that the
  selection missed is a bug in the selector or in a contract, and gets a test.
- A file no brick owns, and any change to the selector, selects everything.
- The selector is a small script with its own tests; it extends `scripts/import_footprint.py`, which already builds
  the graph.
- The diff-based gates (patch coverage, behaviour coverage, mutation ratchet) are unchanged: they already look only
  at what the diff touched.

**What to expect, honestly.** The selection is only as narrow as the structure. While the 117-module import group
exists, a change inside it selects everything it can reach, which is most tests. Each cut in section 12 shrinks that
group, so the benefit grows step by step and is measured by the same script (largest cycle group, median reach of a
test). The first visible gain is on the edges that are already clean: viz tools, the adapters, the TUI alone.

Import contracts that make the picture executable (each lands with the last fix it depends on):

| Contract | Says |
|---|---|
| `graph-core`, `graph-sources`, `graph-api`, `mcp` import no `tui`, `nav`, `viz`, `plugins` | the query side stands alone (2a) |
| `mcp` imports no `graph-api`, `graph-core`, `graph-sources`; `graph-core` imports no `graph-sources` | the consumer depends on its own port, the port does not know its adapters |
| `graph-api` imports no `viz`; `viz-*` import only `viz-kit` and the API contract | any tool can be left out, none depends on another |
| `tui` and `nav` import no `viz`, `api`, `mcp`, `graph-core` | the editor stands alone (1a) |
| `taxonomy-core` imports no adapter, no file or graph I/O, not `taxonomy-store` | the model stays at the bottom and the editor core is testable in memory |
| `graph-api`, `graph-core`, `taxonomy-core` import no `fastapi`, `starlette` or other web framework; only `graph-http` does | no framework inside a core (hexagonal) |
| `graph-api` does not import `graph-http`; `graph-http` imports no `viz-*` | adapters point at the core, tools reach pages only through the page host |

## 12. From here to there

| Brick | Today's modules (indicative) |
|---|---|
| `graph-core` | `graph_source` (the port), `sparql_query/*`, `single_flight`, `query_shaping`, `agent_view`, `sparql_run`, `graph_origin` |
| `graph-sources` | `live_source`, `sparql_endpoint`, `endpoint_credentials`, `endpoint_cache`, `endpoint_probe`, the file source |
| `graph-api` | the use cases behind the read routes of `api.py`, `server_settings`, the `sparql_payload` use case now in `mcp_context`, `schema_check`, `live_schema`, `live_vocabulary`; new: `GraphService`, `ResultProfile`, the view registry |
| `graph-http` | the routes of `api.py` (read part), `api_server` (lifecycle), auth, the page host |
| `mcp` | `mcp_server`, `mcp_views`, the tool handlers now in `mcp_context` |
| `viz-kit` | `viz_shared`, shared `assets/*`, the shell of the page routes |
| `viz-graph` | `viz_vowl`, its assets |
| `viz-map` | `geo_map_html`, `geo_results`, `geo_shapes` |
| `viz-timeline` | `timeline_html`, `time_results`, `time_shapes` |
| `viz-charts` | `agent-app/agent_app/static/viz.js` (the chart chooser, no DOM, tested under node), the chart mounting in `index.html`, Chart.js (today loaded from a CDN, to be vendored); new: the Python `offer` |
| `ster-tui` + extensions | `tui`, `nav`, `git`, `plugins` (semanticlint, semanticdiff), `workspace`, `working_file`, the editor commands of `cli` |
| `taxonomy-core` | `model`, `operations`, `domain`, `core`, `validator`, `handles`; new: the `TaxonomyRepository` port |
| `taxonomy-store` | `store/` (`_load_save`, `_graph_io`, `_from_graph`, `_cache`, ...), today inside the core |
| `agent-app` | already a separate package |

The phases, checkpoints and suggested models for each are in [implementation-plan.md](implementation-plan.md); the order
below is the same cuts in short.

Order. Each step is small and measured; the first three give profile 2a its first visible result.

1. **`VizTool` contract in `graph-api`**, replacing the 4 imports of `view_links` / `time_shapes` in the MCP files.
   Query-graph then returns data with no viz installed.
1b. **`ResultProfile` in `graph-api`**: one pure classification of a result (measures, categories, dates,
   coordinates, aggregate), replacing the copies in `view_links`, `geo_results`, `time_results` and `viz.js`.
2. **Import tests for 2a** (`graph-api` and `mcp` load no viz, TUI or editor model): the guard that keeps step 1 true.
2b. **Tests by brick and the selector** (section 11.1): per-brick `conftest`, an import contract on the tests, and
   `import_footprint.py` extended to say which tests a change selects. Useful from the first cut, and measured by it.
3. **Split `api.py`**: read routes stay, editing routes go to the editor, view helpers and pages move behind
   `VizTool.mount` (removes the 8 + 5 edges between `api` and the viz).
3b. **`TaxonomyRepository` port**: `store` becomes the file adapter, so `taxonomy-core` has no I/O and the editor
   can be tested in memory.
4. **TUI to viz (11 imports)** through the widened `ViewerServer` port, with capabilities (1a loses its web stack).
5. **The conformance suite and the scaffold first** (`viz-kit.testing`, `ster viz new`), as tests with no tool behind
   them yet. Then **one viz brick at a time** moves behind the contract, starting with the smallest (timeline), then
   map, then graph, each one passing the suite before it is accepted; `viz-charts` is moved from `agent-app` (section 5.1).
6. **MCP tool registry and transports**; the HTTP transport carries auth and the public base URL.
7. **Packaging**: first extras and import contracts inside the one wheel (`ster[viz-map]`, `ster[mcp]`), then
   separate distributions once the contracts have held; then the profile smokes in CI.

## 13. Decisions

**Decided**

- **One image carries every viz tool; a setting turns them on.** Installed means discoverable, enabled means in the
  settings. The design goal is that adding or removing a tool touches one brick and one setting line, nothing else.
- **`viz-kit` is its own brick, separate from `graph-api`.** `graph-api` is for querying and is used without any viz;
  it holds no front-end assets. `viz-kit` depends on `graph-api`'s `VizTool` contract, never the reverse.

- **The "what kind of data is this" rule has one copy, in the core.** `ResultProfile` in `graph-api` (Python, a pure
  function of the result) classifies the data; each viz tool's `offer` decides from the profile whether its view
  fits; the JavaScript only draws. The chart chooser of `viz.js` is ported into `ResultProfile` and the charts
  `offer`, and its node tests become tests of those plus a drawing test. (Refines the earlier choice of "Python
  `offer`": the shared classification belongs to the core, not to each tool.)
- **Hexagonal split.** `graph-api` (application) and `graph-http` (driving adapter) are separate bricks; so are
  `taxonomy-core` and `taxonomy-store`. No framework or I/O library inside a core.

- **Schema and vocabulary: two adapters behind one port, as built.** The MCP tools ask `Knowledge`
  (`ster/knowledge.py`) and shape what it gives. Its file adapter answers from the editor's `Taxonomy`
  (`ster/mcp_context.py`); its live adapter answers from the RDF at an endpoint (`ster/live_vocabulary.py`,
  `live_schema.py`, `live_overview.py`, `live_search.py`, `live_entity.py`), and every answer says how complete it is
  (`mode`, `complete`, `not_read`). A third kind of graph is one class and one line in `knowledge_of`. What a server
  profile without the editor needs is a file adapter over the RDF graph instead of the `Taxonomy`; that is the same
  port with a third adapter, not a new question, and it waits for phase 7.

**Proposed, to confirm**

- **Packaging: one repository and one wheel with extras first** (`ster[viz-map,viz-graph,mcp]`), with the brick
  boundaries enforced by the import contracts of section 11 from the start, then separate distributions once the
  contracts have held. Reversible and cheap; splitting early costs release and version work before the boundaries are
  proven.

**Still open**

1. **Does a standalone query-graph read local files, or only endpoints?** With the adapters in `graph-sources`, an
   endpoint-only server can leave the file adapter (and `rdflib`) out; the question is whether that split is worth a
   second adapter package.
3. **Remote security:** a bearer token over HTTPS is assumed. Per-client tokens, rate limits, an allow-list of
   queries? Together with the per-group scopes and session state kept in section 10 under "When the MCP goes online".
4. **Traces on a server:** a configurable sink (file, stdout, a collector)? The workstation keeps its folder.
5. **A size limit on the MCP `tools/list`?** Not enforced until the real profiles have been measured.
