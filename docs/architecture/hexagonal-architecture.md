# Hexagonal architecture in ster, as built

Status: **description of `main`**, written 2026-11-06 and checked against the code on 2026-11-09. It says what the code does today and which rule keeps it that
way. Where something is only planned, it says so. The layers and the imports between them are drawn from the code in [overview.md](overview.md), which is
generated from [`architecture.yaml`](../../architecture.yaml) and cannot go stale. The reasons and the order of the work
are in [target-architecture.md](target-architecture.md) (where the code is going) and
[implementation-plan.md](implementation-plan.md) (the phases). The vocabulary is explained, with ster
examples, in the guides under [guides/](guides/).

## 1. The idea in one page

ster has one **application core**, the model of a taxonomy or ontology and the operations that change and check it.
Several **front-ends** drive that core (the command line, the terminal editor, the HTTP API, the MCP server for
agents). The core in turn needs things from outside (files, RDF graphs, git history, a local viewer server, a SPARQL
endpoint). It states what it needs as **ports**, which are small interfaces it owns, and never names the thing that
answers. A **composition root** is the one place that chooses the answering **adapters** and hands them over.

```mermaid
flowchart LR
    subgraph driving["Driving adapters: ask ster to do something"]
        CLI["ster.cli<br/>Typer commands"]
        TUI["ster.tui + ster.nav<br/>Textual editor"]
        HTTP["ster.api + ster.graph_http<br/>FastAPI routes, pages"]
        MCP["ster.mcp_server<br/>JSON-RPC tools for agents"]
    end

    subgraph core["Application core: knows no adapter"]
        SVC["ster.core<br/>TaxonomyService, commands"]
        DOM["ster.domain, ster.model<br/>operations, validation"]
        KNOW["ster.knowledge, ster.graph_source,<br/>ster.graph_api<br/>read use cases"]
    end

    subgraph ports["Ports: interfaces the core and the front-ends own"]
        P1["TaxonomyRepository, TaxonomyGraphs,<br/>FileActivity, ViewerServer,<br/>ViewCatalog, EditorLauncher"]
        P2["Knowledge, GraphSource,<br/>ViewOpener, ServeTarget"]
        P3["VizTool, PageHost, DataAccess"]
    end

    subgraph driven["Driven adapters: answer what the core asks"]
        STORE["ster.store<br/>files, RDF graph I/O"]
        GIT["ster.git<br/>history, commit checks"]
        VIEWER["ster.viewer_server<br/>local web server"]
        ENDP["ster.sparql_endpoint,<br/>ster.live_*<br/>remote SPARQL"]
        VIZ["ster.viz_graph, viz_map,<br/>viz_timeline, viz_charts"]
        PLUG["ster.plugins<br/>lint, diff, talk to graph"]
    end

    ROOT(["ster.compose<br/>composition root"])

    CLI --> SVC
    TUI --> SVC
    HTTP --> KNOW
    MCP --> KNOW
    SVC --> DOM
    SVC --> P1
    KNOW --> P2
    HTTP --> P3
    P1 -.implemented by.-> STORE & GIT & VIEWER
    P2 -.implemented by.-> ENDP
    P3 -.implemented by.-> VIZ
    ROOT -. chooses and installs .-> driven
    ROOT -. hands to .-> driving
```

The rule that makes it hexagonal is one direction of dependency: **adapters import the core, the core imports no
adapter**. Everything below is a consequence of that rule or a check that holds it.

## 2. The vocabulary, mapped onto ster

| Hexagonal term | In ster |
|---|---|
| Application core | `ster.model`, `ster.domain` (SKOS, OWL, ontology and cross-layer operations; `ster.operations` is a thin re-export), `ster.validator`, `ster.core` (`TaxonomyService`, the commands in `core/commands/`) |
| Driving (primary) port | The use cases the front-ends call: the commands and `TaxonomyService`, `ster.graph_api.GraphService`, the `Knowledge` readers |
| Driven (secondary) port | A `Protocol` the core or a front-end owns and an adapter implements: [section 4](#4-the-ports) |
| Driving adapter | `ster.cli`, `ster.tui` with `ster.nav`, `ster.api` with `ster.graph_http`, `ster.mcp_server`; also the separate `agent-app` package, a client of ster over MCP and HTTP |
| Driven adapter | `ster.store`, `ster.git`, `ster.viewer_server`, `ster.view_catalog`, `ster.sparql_runner`, `ster.sparql_endpoint` with the `ster.live_*` modules, the viz tools, the plugins |
| Composition root | `ster/compose.py`: `wire()` builds every adapter and installs it; `main()` wires, then runs the command line (the `ster` script) |
| Null object | The default of each TUI slot when nothing is installed: it refuses or answers "nothing", so a missing adapter degrades instead of crashing |

## 3. The core

The core is the part that must run with nothing around it: no file, no terminal, no web server, no network.

- **`ster.model`** is the in-memory `Taxonomy`.
- **`ster.domain`** holds the operations by layer (`skos`, `owl`, `onto`, `cross`), split so a SKOS operation cannot
  reach into OWL. `ster.operations` re-exports them for the older importers.
- **`ster.core`** is the service. A command (`core/commands/{skos,owl,onto,cross}.py`) is a unit of change;
  `TaxonomyService` runs it and reads and writes taxonomies only through the ports in `ster/core/ports.py`. The
  `Workspace` takes its repository instead of importing the file adapter.
- **The read side** serves questions about a graph: `ster.knowledge.Knowledge` answers overview, vocabulary,
  search and entity in one voice for a graph held in a file and for a graph that stays at an endpoint
  (`LocalKnowledge`, `LiveKnowledge`, picked by `knowledge_of`); `ster.graph_source.GraphSource` runs a read-only
  query and returns one window of rows (`LocalSource`, a live source). `ster.graph_api.GraphService` offers these as
  plain-data use cases with no web framework in sight.

What keeps it clean, enforced by import contracts ([section 8](#8-what-holds-the-boundaries)): the editor core imports
no store and no adapter, `ster.core` is front-end agnostic, `domain` does not depend on the core, and the domain's leaf
layers are independent of one another.

## 4. The ports

A port belongs to the side that needs it. That is the dependency inversion: the consumer writes the interface, the
provider conforms.

**Owned by the editor core (`ster/core/ports.py`)**

| Port | What the core or front-end asks | Adapter that answers |
|---|---|---|
| `TaxonomyRepository` (with `Persistence`) | Load a taxonomy, with context files merged read-only; save it atomically. The core never names a file, a format or a cache | `ster.store.repository.FileRepository`; `InMemoryRepository` in tests |
| `TaxonomyGraphs` | The RDF graphs a front-end shows or queries, built from the taxonomy in memory | `ster.store.graphs.StoreGraphs` |
| `FileActivity` | How much a file has been edited, from its history | `ster.git.activity.GitActivity` |
| `Validator` | The consistency issues of a taxonomy (read-only) | `ster.core.validation.SkosValidatorAdapter`, over `ster.validator.SkosValidator` |
| `ViewerServer` | The local server that serves the graph, map and timeline pages beside a front-end: address, start, hold or release the port, open a page, push the model | `ster.viewer_server.ApiServerViewer` |
| `ViewCatalog` | Which views a front-end may offer, what each can draw, where it opens | `ster.view_catalog.ApiViews`; a null `NoViews` |
| `EditorLauncher` | How the command line opens the editor, the endpoint browser and the history screen | `ster.tui.launcher.TuiEditor`, which imports Textual only when a method runs |

**Owned by the terminal UI (`ster/tui/`)**. The TUI collects every driven port into one record, `ster.tui.ports.Ports`,
and `install(Ports | None)` fills every slot (`None` empties them all, so a test starts from nothing and a root cannot
forget one). Besides the core ports above it adds:

| Port | Adapter |
|---|---|
| `Lint` (and its config, report, fixes, shapes) | `ster.plugins.semanticlint.service.SemanticLint` |
| `Agent` | `ster.plugins.talk_to_graph.service.TalkToGraph` |
| `SparqlRunner` | `ster.sparql_runner.GraphQueryRunner` |
| `LintScreens`, `TraceScreens` | the plugins' own Textual screens (`ster.tui.plugins.*_ui`) |

**Owned by the query side (MCP and API)**

| Port | Purpose | Adapters |
|---|---|---|
| `Knowledge` | What an agent is told about a graph; every answer says how complete it is (`mode`, `complete`, `not_read`) | `LocalKnowledge`, `LiveKnowledge` |
| `GraphSource` | Run a read-only query, return one window | `LocalSource`, the endpoint source |
| `ViewOpener` | The MCP tools open or link a view without knowing how | `HttpViewOpener` (a client of the HTTP API, not a second implementation), the default of the MCP context |
| `ServeTarget` | What `ster serve` serves: a file, or an endpoint kept live | `FileTarget`, `EndpointTarget` |
| `ServerApp` | The web app, behind a seam so the server's lifecycle (`ster.api_server`) imports none of it | installed by the root with `install_server_app` |
| `QueryTraceRecorder` | Record the queries of a session | `ster.query_trace`, a portable library that imports nothing of ster |
| `CommitCheck` | Check a commit before it is made | `ster.git.manager` |

**Owned by the visualisations (`ster/viz_tool.py`)**

| Port | Role |
|---|---|
| `VizTool` | A tool declares a descriptor, says whether it can draw a result (`offer`, pure), and mounts its pages (`mount`) |
| `PageHost` | What a tool is given to mount pages, assets and data routes on, so it never imports the web framework |
| `DataAccess` | What a tool may read (the session's graph), never change |

## 5. The adapters

### Driving

| Adapter | Package | Enters the core through |
|---|---|---|
| Command line | `ster.cli` (Typer) | commands and `TaxonomyService`; opens the editor through `EditorLauncher`. It also names adapters itself, in about 43 imports (the store, the plugins, the endpoint and viz modules): see section 11 |
| Terminal editor | `ster.tui`, `ster.nav` (Textual) | the TUI's installed ports, never an adapter import |
| HTTP API and pages | `ster.api`, `ster.graph_http` (FastAPI) | `GraphService`, the viz registry, `ServeTarget` |
| MCP server | `ster.mcp_server`, `ster.mcp_context`, `ster.mcp_tools`, `ster.mcp_views` (JSON-RPC over `POST /mcp`) | `Knowledge`, `GraphSource`, `ViewOpener` |
| Agent app | `agent-app/` (own package) | MCP and HTTP, as any remote client would |

The command line and the terminal editor are **peers**: neither imports the other (`ster.cli` and `ster.tui` each
have a contract against the other). They meet only at the root and at the `EditorLauncher` port.

### Driven

| Adapter | Package | Answers |
|---|---|---|
| Files and RDF I/O | `ster.store` | `TaxonomyRepository`, `TaxonomyGraphs` |
| History | `ster.git` | `FileActivity`, `CommitCheck` |
| Local web server | `ster.viewer_server`, `ster.api_server` | `ViewerServer` |
| Remote SPARQL | `ster.sparql_endpoint`, `ster.live_source`, `ster.live_*`, `ster.live_breaker` | `GraphSource`, `Knowledge` for a graph that stays at an endpoint |
| Visualisations | `ster.viz_graph`, `ster.viz_map`, `ster.viz_timeline`, `ster.viz_charts` | `VizTool` |
| Plugins | `ster.plugins.semanticlint`, `semanticdiff`, `talk_to_graph`, `query_trace` | `Lint`, `Agent`, trace screens |

## 6. The composition root

`ster.compose.wire()` is the module that names the concrete adapters for the editor and the command line (the web app has a second wiring point, see [section 11](#11-where-it-is-not-yet-clean)):

```python
install_ports(
    Ports(
        repository=FileRepository(),
        graphs=StoreGraphs(),
        view_catalog=ApiViews(server),
        viewer_server=server,
        file_activity=GitActivity(),
        lint=SemanticLint(),
        agent=TalkToGraph(),
        sparql=GraphQueryRunner(),
        lint_screens=SemanticLintScreens(),
        trace_screens=QueryTraceScreens(),
    )
)
install_editor(TuiEditor())
if web_app:
    install_server_app(load_server_app)  # the web app is imported only when a server starts
```

Three habits keep the root honest:

- **Heavy things load late.** `TuiEditor` imports Textual when a method runs; `load_server_app` imports FastAPI when a
  server starts. Importing `ster.compose` does not pull in the whole program.
- **A program builds its own root.** One that wants only the command line, or only the editor, wires its own
  `Ports`. A test installs fakes the same way, or `None` to start from empty.
- **A slot is read, not imported.** Code inside the TUI asks `ster.tui.graphs`, `ster.tui.repository` and the others
  for the installed adapter; the module of each slot holds the null object used before anything is installed.

The visualisations are discovered at the root, not by the core. The wheel declares them as entry points of the group
`ster.viz_tools` (`charts`, `timeline`, `map`, `graph`); `ster/viz_discovery.py` loads the installed ones, and
`ster.viz_registry` receives them with the `viz.enabled` setting and the per-kind defaults. **Installed** is not
**enabled**: a tool disabled alone answers 404 on `/views/<tool>/` and the rest keep working, and `/api/capabilities`
lists what is on.

## 7. How a request travels

Two examples, one on each side of the core.

**Editing: the user renames a concept in the terminal editor.** The TUI calls a command on `TaxonomyService`. The
service changes the `Taxonomy` through `ster.domain`, then asks `TaxonomyRepository.save` to write it. It does not
know that the repository is `FileRepository`. The TUI then asks the `ViewerServer` slot to push the new model to open
pages, which it does not know is a FastAPI server. `ViewCatalog` tells it which views can draw the selection.

**Asking: an agent calls `run_sparql` over MCP.** `mcp_server` receives the JSON-RPC call and shapes nothing about the
graph itself. It asks `knowledge_of(taxonomy)` for the session's `Knowledge` and `source_of(taxonomy)` for its
`GraphSource`. For a file they are the local classes; for `ster serve --endpoint` they are the live ones, which add a
timeout, a circuit breaker and a cap on what is read. The tool code branches on neither. A result is returned as data;
if a view is wanted the `show_<view>` tools, built from the registered tools' descriptors, return a link through
`ViewOpener`. The visualisations import no query or MCP module, and the MCP layer imports no view adapter.

## 8. What holds the boundaries

A boundary no check holds erodes. ster holds each in several ways.

**Import contracts (`[tool.importlinter]` in `pyproject.toml`; 39 contracts, run by `lint-imports`).** They are the
rules above, written down. Grouped by what they protect:

| Rule | Examples of the contracts |
|---|---|
| The core knows no adapter | "core is front-end agnostic"; "the editor core imports no store and no adapter"; "domain does not depend on the core"; "domain leaf layers are independent" |
| Front-ends are peers | "the command line imports no TUI module"; "the TUI imports no command-line module"; "nav imports no TUI module"; "the TUI app imports no entry point" |
| The TUI reaches adapters only through its ports | "the TUI and nav import no viz module"; "...no store"; "...no git module"; "...no SPARQL engine module"; "the TUI does not import the web server"; "the TUI names no plugin screen module outside the plugin screens" |
| The query side stands without the editor and the viz | "the query side and MCP import no TUI"; "the MCP layer imports no view or viz adapter"; "the visualisations import no query or MCP module"; "graph-core imports no graph-sources module" |
| A web framework stays at the edge | "fastapi only via ster.api and ster.graph_http"; "graph-api imports no web framework and no adapter"; "graph-http imports no TUI, no CLI and no plugin" |
| Plugins stay plugins | "git and store import no plugin"; "the plugins import no query module"; "the plugins import no web server"; "semanticlint only via the semanticlint plugin" |
| Viz tools use only the contract | "viz-charts imports only the viz contract and the result profile"; the same for viz-graph; "the result profile and the viz contract import no adapter" |
| The tests follow the bricks | "a brick's tests import no other brick's tests"; "no brick's tests import the root conftest"; "a brick's tests load no adapter" |

**Tests of the seams.**
- A clean-process test proves that importing the editor loads no viz module and no web stack.
- `tests/layout/` guards the layout (for example that `tests/tangled` does not return) and pins that
  `ster.query_trace` stays standalone, because an import-linter "forbidden ster" contract once passed a bad import
  without a word.
- Every viz tool is run against one conformance suite (`ster.viz_kit.testing.VizToolConformance`), fed by the results the tool declares in `samples()`.
- Tests are grouped in bricks (`tests/taxonomy_core`, `taxonomy_store`, `viz`, `query`, `endpoint`, `git`, `live`,
  `layout`, `nav`, `plugins`, `tui_widgets`, `server`, and the heavier `tui`, `cli`, `api`, `mcp`, `editor`), each
  loading only the adapters it needs.
- A nightly conformance job runs the endpoint port against Oxigraph; other stores are decided later.

**The ratchet on the breaches (`scripts/check_architecture_ratchet.py`, CI job `architecture-ratchet`).** The known breaches in
`architecture.yaml` may only shrink. A pull request that edits a module owning some of them must remove at least one of
its lines from the list, or carry a `Tidy-Exempt:` trailer; nothing else makes the list shorter.

**The footprint measure.** `scripts/import_footprint.py` reports the largest import cycle, how many modules a test
reaches, and which tests a change can affect. CI prints it on every pull request. The numbers are in
[baseline.md](baseline.md).

## 9. Deployments the shape allows

Because the root is the only place that names adapters, the same core is composed into different programs.

| Profile | What runs | State |
|---|---|---|
| 1a. Editor alone | model, core, store, TUI; no web stack | built; a clean-process test holds that the editor loads no viz module and no web stack |
| 1b. Editor with views | the above plus the viewer server and the viz tools it opens | built |
| 1c. Editor with views and agents | plus the MCP endpoint and the agent app | built |
| 2a. Query service | API and MCP over a SPARQL endpoint, no editor, no file | the pieces are separate (`ster serve --endpoint` serves the API and `POST /mcp`), but it is reached through the `ster` CLI and the full install; a dedicated root, `ster-query`, is **planned** ([ster-query-plan.md](ster-query-plan.md)) |
| 2b. API with views, no agent | API and viz tools for browsers | possible with the registry; not packaged on its own |

## 10. Adding to it

**A new driven dependency** (say a different store for taxonomies):
1. Write the port in the consumer's module, as a `Protocol`, in the vocabulary of the consumer, not of the provider.
2. Give the slot a null object, so an empty root degrades.
3. Write the adapter beside the thing it wraps; it imports the port, the port never imports it.
4. Install it in `ster.compose.wire()`. Nothing else changes.
5. Add an import contract if a boundary could now be crossed by accident, and a conformance test that any adapter of
   the port must pass.

**A new viz tool.** Write a class with a `descriptor`, `offer` and `mount`, built only on `ster/viz_tool.py` and
`ster.result_profile`; declare it under `ster.viz_tools` in the package's entry points. The capabilities list, the
`show_<view>` MCP tool and the editor's action come from the descriptor, so nothing is wired by hand. Run the
conformance suite on it.

**A new kind of graph for the agents.** One class that answers `Knowledge` and one line in `knowledge_of`; no tool
changes.

**Splitting an oversized module.** A flat file that outgrows one concern becomes a package whose `__init__.py` keeps the
public surface, so no caller changes (`ster.operations` re-exports `ster.domain` for that reason). Packages split this
way: `domain/`, `cli/`, `nav/logic/`, `viz_vowl/`, `tui/app/`, `store/`, `sparql_query/`, `tui/config_modal/`,
`git/manager/`. Private helpers move with the submodule that uses them; helpers shared by several go in a common one
(`domain/cross.py`). A moved function counts as new code for the complexity ratchet, so bring it under the limit before
or while it moves.

## 11. Where it is not yet clean

Stated plainly, so the picture is not rosier than the code.

- **The layering rule has 128 known breaches.** [overview.md](overview.md) lists them and `architecture.yaml` baselines
  them; the list may only shrink. The rule is the hexagon's: driving and driven adapters import the application and the
  domain, never each other. By source: `ster.cli` 43 and `ster.tui` 26 name adapters directly; `mcp_context` 12 and
  `api` 9 do too; the application layer imports adapters 28 times (`knowledge` and `serve_target` import the live
  endpoint modules, `view_links` the viz modules, `warmup` and `graph_overview` the store and the query engine).
- **The command line is a second composition root.** `ster.cli` imports the store, the plugins, the endpoint modules and
  `viz_vowl` itself (for example `cli/_viewer.py` builds the semanticlint commit check), where this document says it
  enters through commands and the service. Moving that wiring into `ster.compose` would remove most of the 43.
- **The plugin catalog sits among the plugin implementations.** `ster.plugins.registry`, `state` and `dependency` are
  read by the TUI's configuration screens and by the CLI, which is a front-end reading a driven package. Nine of the
  23 imports the TUI, CLI and API make of `ster.plugins` are of the package itself (the catalog), not of a plugin.
- **The terminal editor is still one cycle.** The largest import cycle fell from 111 modules to 23, all inside
  `ster.tui.app`. The TUI still reaches `config_modal`, `tui.detail` and `nav.logic` directly, which puts a floor of
  roughly 140 modules under its tests.
- **The MCP's query port is not finished.** Most of it exists (`Knowledge`, `GraphSource`, `ViewOpener`), but a few
  tool branches still ask whether the graph is a live endpoint instead of asking the session. The design note is
  [mcp-query-port.md](mcp-query-port.md).
- **The web app wires a second time.** `ster.api` builds its own `TaxonomyService` with `FileRepository` and
  `SkosValidatorAdapter` instead of receiving them from the root, so "the root names every adapter" holds for the
  editor and the command line, not yet for the API.
- **Plugins are installed by name in the root**, not discovered by entry point; the viz tools already are.
- **`EditorLauncher` has no contract of its own** yet beyond the port.
- **`ster.api` still imports `viz_vowl`**, the editor's own graph page, plus the contract and the registry.
- **Test isolation improved less than coupling did.** The median test reach is 92 modules, from 264 at the start,
  but the heavy bricks still carry the whole fixture set.
- **`ster-query` does not exist yet** as a deployable.

## 12. Reading order

1. [overview.md](overview.md), for the layers and every import that breaks the rule (generated).
2. This file, for the shape.
3. [guides/hexagonal-architecture-explained-with-ster.pdf](guides/hexagonal-architecture-explained-with-ster.pdf), for
   the vocabulary with small examples.
4. [target-architecture.md](target-architecture.md), for the bricks and the deployment profiles.
5. [mcp-query-port.md](mcp-query-port.md) and [ster-query-plan.md](ster-query-plan.md), for the query service.
6. [baseline.md](baseline.md), for the numbers and how they moved.
