# Decoupling the adapters from the core (TUI, web, MCP)

Status: **proposal**, with a measured starting point. Nothing here changes behaviour yet.
Audience: ster maintainers. Builds on [core-service.md](core-service.md) (the ports-and-adapters
design) and [module-layout.md](module-layout.md) (the package splits and the import-linter contracts).

## 1. Why this document

Two costs have the same root cause.

- **Test time.** The Textual-pilot tests (`@pytest.mark.tui`) are about a third of the test run
  (measured on `main`: `test_tui_app.py` 165 s, `test_tui_config_modal.py` 106 s,
  `step_defs/test_tui_editing.py` 88 s of roughly 1,000 s of CPU in tests slower than 0.5 s). CI
  already has a path filter that skips them, but it fires on about 1 merge in 60, because the TUI can
  reach almost the whole package (257 of 294 modules, by static import, lazy imports included).
- **Change risk.** A change to the HTTP server, to a visualisation page or to a plugin can break a TUI
  screen, because the TUI imports them directly.

The aim is for the TUI, the web pages and the MCP server to be **adapters** that depend on the core
through a few narrow interfaces, never on each other. Then "run the TUI tests only when the TUI, or an
interface it uses, changes" becomes a sound rule instead of a guess.

## 2. Where we are (measured)

`core-service.md` describes the target: adapters call `ster.core`, which owns the mutation pipeline. The
core exists (`ster/core/{service,ports,adapters,validation,commands/*}`), and import-linter already forbids
`ster.core` from importing `ster.nav`, `ster.cli` and `ster.api`. What is missing is the other half: the
adapters still reach past the core, and past each other.

Distinct module-to-module imports between layers (static analysis of `ster/`, lazy imports included).
`other` groups the flat service modules that are not yet layered (`metadata_coverage`, `analysis_base`,
`viz_vowl`, `sparql_query`, `workspace`, ...):

```mermaid
flowchart LR
    subgraph Adapters
        TUI["tui + nav<br/>(113 modules)"]
        CLI["cli<br/>(28)"]
        WEB["web<br/>api, api_server"]
        MCP["mcp_*"]
    end
    PLUG["plugins<br/>(21)"]
    CORE["core<br/>service, ports, commands"]
    DOM["domain<br/>model, operations, domain/*"]
    INFRA["infra<br/>store, git"]
    OTHER["other flat services<br/>analysis, viz_vowl, sparql, ..."]

    TUI -- 9 --> CORE
    TUI -- 38 --> DOM
    TUI -- 43 --> PLUG
    TUI -- 10 --> WEB
    TUI -- 9 --> INFRA
    TUI -- 68 --> OTHER
    CLI -- 5 --> TUI
    CLI -- 15 --> PLUG
    WEB -- 3 --> MCP
    WEB -- 5 --> CORE
    PLUG -. "1" .-> TUI
    PLUG -. "1 + 1" .-> WEB
    INFRA -. "4" .-> PLUG
    OTHER -. "5" .-> WEB
    CORE --> DOM
```

What this says:

1. **The TUI goes around the core.** It has 9 edges into `ster.core` and 38 straight into `model` /
   `operations`, 9 into `store` / `git`, and 43 into plugins.
2. **The adapters know each other.** The TUI imports the HTTP server (10 modules, 15 import lines), the
   visualisation pages import it too (5 modules), a plugin imports the TUI's preferences, `git` imports
   the semanticlint plugin.
3. **No dependency runs from the core outward**: `ster.core` imports none of the adapters. That part is
   already right and is enforced.

## 3. Target

```mermaid
flowchart TB
    subgraph Adapters["Adapters (driving): translate a user gesture into a call"]
        TUI["Textual TUI"]
        CLI["CLI"]
        WEB["HTTP API + browser pages"]
        MCP["MCP server"]
    end

    subgraph App["Application core"]
        SVC["TaxonomyService<br/>commands, one pipeline"]
        PORTS["Ports (interfaces owned by the core)"]
    end

    subgraph Domain
        DOM["model, operations, domain/*"]
    end

    subgraph Infra["Adapters (driven): implement the ports"]
        STORE["store (Persistence)"]
        GIT["git (VersionControl)"]
        PLUGINS["plugins (Validator, Checks)"]
        SRV["viewer server (ViewerServer)"]
    end

    ROOT["Composition root<br/>cli/_viewer.py, cli/_serve.py"]

    TUI --> SVC
    CLI --> SVC
    WEB --> SVC
    MCP --> SVC
    SVC --> DOM
    SVC --> PORTS
    STORE -.implements.-> PORTS
    GIT -.implements.-> PORTS
    PLUGINS -.implements.-> PORTS
    SRV -.implements.-> PORTS
    ROOT -. "builds and injects" .-> TUI
    ROOT -. "builds and injects" .-> SRV
```

Rules, each one enforceable with an import-linter contract:

| # | Rule | Enforced by |
|---|------|-------------|
| R1 | `ster.core` and `ster.domain` import no adapter | exists for `nav`, `cli`, `api`; extend to `tui`, `api_server`, `mcp_*` |
| R2 | An adapter (`tui`/`nav`, `cli`, `api*`, `mcp_*`, `viz_vowl`) imports no other adapter | new, section 5 |
| R3 | `store`, `git` import no plugin; they take what they need as a port | new |
| R4 | Only the composition root names a concrete adapter and hands it to another | by R2 |
| R5 | The TUI reads and writes through `ster.core`, not through `operations` / `store` | new, last step |

### 3.1 The interfaces

The mutation ports already exist (`Persistence`, `VersionControl`, `EventSink`, `Validator` in
`ster/core/ports.py`). The audit adds two the TUI needs today and gets by importing a concrete module:

```mermaid
classDiagram
    class ViewerServer {
        <<Protocol>>
        +is_running() bool
        +is_serving() bool
        +address() tuple~str,int~
        +bound_port() int | None
        +start_background(taxonomy, ...)
        +push_taxonomy(taxonomy)
        +publish_working_file(taxonomy, path, context)
    }
    class ServerSettings {
        <<Protocol>>
        +configured_address() tuple~str,int~
        +graph_viz() dict
        +token() str
        +save_server(url, port)
        +save_graph_viz(values)
        +save_token(token)
    }
    class UvicornViewerServer
    class JsonFileSettings
    class FakeViewerServer
    class OntologyApp
    OntologyApp --> ViewerServer : injected
    OntologyApp --> ServerSettings : injected
    UvicornViewerServer ..|> ViewerServer
    FakeViewerServer ..|> ViewerServer
    JsonFileSettings ..|> ServerSettings
```

`ServerSettings` is plain file IO (`~/.config/ster/*.json`, the token), so it can move out of
`api_server.py` without touching uvicorn. `ViewerServer` is the lifecycle the TUI really uses.

## 4. Why inversion alone is not enough for the tests

If the TUI depends on the core only through interfaces, the sound CI rule is "run the TUI tests when
`ster/tui`, `ster/nav` or a port signature changes". That is only true if the TUI tests do not need the
real core. Today they do: they load real taxonomies (`DEMO`, `ZOO`) and exercise the real operations. A
change to `model` can and should break them.

So the test suite is split by what it proves:

| Tier | Proves | Uses | Runs |
|------|--------|------|------|
| Core / domain | behaviour of mutations, validation | no UI | every PR |
| **Contract** | the real adapter honours each port | the real implementation, port-level assertions | every PR |
| TUI (fast) | the screens react correctly to a given port answer | fakes of the ports | when `ster/tui`, `ster/nav`, `ster/core/ports.py` or `tests/tui` change |
| TUI end-to-end | the real core and the real TUI work together | real core, a handful of scenarios (about twenty) | every PR |
| Everything | nothing slipped through | all of it | push to `main` and the nightly run (already in `ci.yml`) |

The end-to-end tier and the nightly run are the safety net for the gap a faked port leaves: a behaviour
change behind an unchanged signature.

## 5. Step 1 in detail: remove the adapter-to-adapter imports

Goal: R2 and R3 hold, with no behaviour change. Each item is a mechanical move or an injected
argument, reviewable on its own.

### 5.1 `api_server` is two things

`ster/api_server.py` (542 lines) mixes settings and a server lifecycle. Used outside itself:

| Symbol | Used by (modules) | Belongs to |
|--------|------------------|------------|
| `load_server_config` | 13 (`cli/_agent`, `cli/_publish`, `mcp_context`, `plugins/talk_to_graph`, `tui/app/_actions`, `tui/app/_graph`, `tui/config_modal`, ...) | `ViewerServer` (it answers with the port actually bound, `_bg.port`, not the configured one) |
| `load_token` | 4 | `ServerSettings` |
| `load_graph_viz_config` | 4 (`api`, `tui/config_modal/_graphviz_mixin`, `viz_vowl/_detail`, `viz_vowl/_render`) | `ServerSettings` |
| `save_server_config`, `save_token`, `save_graph_viz_config` | 1 each (`tui/config_modal`) | `ServerSettings` |
| `configured_server` | 1 (`tui/app/_helpers`) | `ServerSettings` (the configured address) |
| `_TOKEN_FILE` (private) | 1 (`nav/logic/_global_.py:101`) | `ServerSettings`, as a function |
| `bound_port` | 1 (`tui/app/_helpers`) | `ViewerServer` |
| `is_running` | 5 (`cli/_publish`, `tui/query`, `view_links`, `viz_vowl/*`) | `ViewerServer` |
| `start_background` | 2 (`tui/app/_helpers`, `viz_vowl/_server`) | `ViewerServer` |
| `push_taxonomy` | 2 (`tui/app/_lifecycle`, `viz_vowl/_render`) | `ViewerServer` |
| `is_serving`, `publish_working_file`, `serve` | 1 each | `ViewerServer` |

PRs, in order:

1. **Move the settings out** (done in PR #371). New `ster/server_settings.py` with the settings and token
   functions (no uvicorn import); `api_server` re-exports the same names, so nothing else changes (the shim
   contract of `module-layout.md`). `load_server_config` and `bound_port` stay in `api_server`: they depend
   on the running server's state. The tests that redirected the config files now patch `server_settings`.
2. **Point the readers at the new module.** The 13 + 4 + 4 call sites import `server_settings`. Replace
   the private `_TOKEN_FILE` use with a function.
3. **Define `ViewerServer` in `ster/core/ports.py`**; implement it with the current `api_server`
   functions; pass it to `OntologyApp` and to `viz_vowl` from the composition root (`cli/_viewer.py`,
   `cli/_serve.py`) instead of importing the module. The 15 TUI import lines in 10 modules disappear.

### 5.2 The other edges

| Import | Where | Fix |
|--------|-------|-----|
| plugin to TUI | `plugins/state.py:12 -> nav.prefs` | move `prefs` to a neutral module; `nav.prefs` re-exports |
| plugin to web / MCP | `plugins/talk_to_graph:83-84 -> mcp_context, api_server` | take `ServerSettings` and the MCP context as arguments |
| `git` to a plugin | `git/manager/_commit.py:60-89 -> plugins.semanticlint.*` (7 lines) | `commit` takes a `Validator` / check callback; the composition root passes the semanticlint one. |
| pages to web server | `viz_vowl/_claim`, `_detail`, `_render`, `_server`, `view_links` (13 lines) | receive `ServerSettings` and `ViewerServer`; same injection as 5.1 |
| web to MCP | `api.py:1132-1755 -> mcp_context, mcp_server, mcp_views` | decide: keep as an explicit, declared edge, or move the MCP endpoints behind a router the composition root mounts |

### 5.3 Contracts to add, one per merged PR

```toml
[[tool.importlinter.contracts]]
name = "the TUI does not import the web server"
type = "forbidden"
source_modules = ["ster.tui", "ster.nav"]
forbidden_modules = ["ster.api_server", "ster.api"]

[[tool.importlinter.contracts]]
name = "git and store import no plugin"
type = "forbidden"
source_modules = ["ster.git", "ster.store"]
forbidden_modules = ["ster.plugins"]

[[tool.importlinter.contracts]]
name = "plugins do not import the adapters"
type = "forbidden"
source_modules = ["ster.plugins"]
forbidden_modules = ["ster.tui", "ster.nav", "ster.api_server", "ster.mcp_context"]
```

Each contract lands in the same PR as the last fix it depends on, so main is never red.

## 6. After step 1

2. Route the TUI's mutations through `ster.core` (R5): 38 direct edges into `operations` / `model` today.
3. Move the TUI tests to fakes file by file, starting with `test_tui_app.py` and
   `test_tui_config_modal.py`; add the contract tests and the end-to-end tier from section 4.
4. Only then change the `changes` job of `ci.yml` to the rule of section 4. The nightly run stays.

The same split applies to the browser pages (`viz_vowl`, `geo_map_html`, `timeline_html`, `ster/assets`):
12 of the last 80 merges touch web assets or the server, against 21 for the TUI.

## 7. Decisions and what they cost

| Decision | Because | Cost |
|----------|---------|------|
| Ports owned by the core, adapters depend inward | the core stays testable alone; adapters become replaceable | an indirection per port; composition root grows |
| Settings separated from the server lifecycle | the TUI needs both, but only the lifecycle needs uvicorn | one extra module |
| Keep an end-to-end tier and a nightly full run | a faked port cannot see a behaviour change behind the same signature | about twenty real TUI tests stay in every PR run |
| Enforce with import-linter, one contract per PR | what is not enforced erodes | each contract needs its exceptions listed and shrunk |
| No behaviour change in step 1 | keeps the PRs reviewable and the gates green | the visible gain (skipping TUI tests) arrives only at the end |

## 8. Notes on the existing documents

- `core-service.md` still says "proposed, not yet implemented" and speaks of curses and `viewer.py`,
  while `ster/core/` exists and the UI is Textual. It deserves a status update.
- Figures in section 2 are a static import count, not a runtime trace, and group everything outside
  `core`, `domain`, `store`, `git`, `plugins`, the adapters and `cli` as `other`. A runtime trace would
  show less coupling; it is the conservative number for deciding what a test can skip.
