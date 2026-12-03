<!-- Generated from architecture.yaml and the code's imports by scripts/render_architecture.py; edit architecture.yaml, not this file. -->

# Architecture

Root package `ster`. Imports point inward: a layer may import only the layers in the tiers after its own, never a sibling in its tier. The table below says which.

## Layers, as declared

```mermaid
flowchart TB
    composition --> driving & driven --> application --> domain
```

| Layer | Purpose | Modules | May import |
|---|---|---|---|
| **composition** | The composition root. `compose.wire()` names the concrete adapters and installs them behind the ports. | `ster.compose`, `ster.compose_query`, `ster.compose_tools`, `ster.desktop_app`, `ster.__main__` | `driving`, `driven`, `application`, `domain` |
| **driving** | Front-ends. The command line, the terminal editor, the HTTP API and the MCP server turn a person's or an agent's request into calls on the application. | `ster.cli`, `ster.tui`, `ster.nav`, `ster.api`, `ster.graph_http`, `ster.mcp_server`, `ster.mcp_context`, `ster.mcp_tools`, `ster.mcp_views`, `ster.mcp_viz`, `ster.display`, `ster.help`, `ster.wizard`, `ster.init_ci`, `ster.desktop` | `application`, `domain` |
| **driven** | Adapters the application asks for things. The file store, git, the local server, SPARQL endpoints, the viz tools and the plugins. | `ster.store`, `ster.git`, `ster.viewer_server`, `ster.view_catalog`, `ster.sparql_runner`, `ster.endpoint_sessions`, `ster.sparql_endpoint`, `ster.sparql_query`, `ster.sparql_run`, `ster.sparql_presets`, `ster.query_trace`, `ster.live_breaker`, `ster.live_engine_errors`, `ster.live_entity`, `ster.live_facts`, `ster.live_guard`, `ster.live_overview`, `ster.live_schema`, `ster.live_search`, `ster.live_source`, `ster.live_vocabulary`, `ster.live_watch`, `ster.endpoint_cache`, `ster.endpoint_credentials`, `ster.endpoint_probe`, `ster.entity_source`, `ster.analysis_cache`, `ster.server_settings`, `ster.api_server`, `ster.viz_charts`, `ster.viz_graph`, `ster.viz_map`, `ster.viz_timeline`, `ster.viz_vowl`, `ster.viz`, `ster.viz_shared`, `ster.taxonomy_treemap`, `ster.plugins`, `ster.clipboard`, `ster.browser`, `ster.host_link` | `application`, `domain` |
| **application** | Use cases and the ports they own. The command pipeline in `core`, the read side (`knowledge`, `graph_api`), the viz-tool contract and registry. | `ster.core`, `ster.link_opener`, `ster.edit_target`, `ster.session_files`, `ster.session`, `ster.graph_api`, `ster.graph_source`, `ster.knowledge`, `ster.graph_overview`, `ster.query_shaping`, `ster.result_profile`, `ster.agent_view`, `ster.entity_view`, `ster.search_result`, `ster.type_vocabulary`, `ster.schema_check`, `ster.query_fault`, `ster.diagnosis`, `ster.provenance`, `ster.sources`, `ster.serve_target`, `ster.server_app`, `ster.view_links`, `ster.view_names`, `ster.view_payload`, `ster.viz_tool`, `ster.viz_registry`, `ster.viz_offers`, `ster.viz_kit`, `ster.viz_discovery`, `ster.warmup`, `ster.project`, `ster.working_file`, `ster.graph_layout`, `ster.graph_origin`, `ster.sparql_types`, `ster.single_flight`, `ster.endpoint_history`, `ster.endpoint_advice` | `domain` |
| **domain** | Pure rules and values. The taxonomy model, the ontology operations, validation and analysis. No I/O, no framework. | `ster.model`, `ster.domain`, `ster.operations`, `ster.exceptions`, `ster.handles`, `ster.workspace`, `ster.workspace_ops`, `ster.validator`, `ster.annotation_properties`, `ster.metadata_coverage`, `ster.owl_analysis`, `ster.taxonomy_analysis`, `ster.analysis_base`, `ster.source_lines`, `ster.builtin_uri`, `ster.generated_prefixes` | nothing |

Shared by every layer, outside the layering: `ster.paths`, `ster.rdf_files`, `ster.file_stamps`, `ster.lsp_setup`, `ster.editor_launch`, `ster.lint_lines`, `ster.ask`, `ster.dependencies`, `ster.branding`, `ster._version`.

## Imports between layers, as they are in the code

A dashed arrow is an import that breaks the rule.

```mermaid
flowchart TB
    application -->|35| domain
    application -.->|28 against the rule| driven
    application -.->|3 against the rule| driving
    composition -->|5| application
    composition -->|19| driven
    composition -->|17| driving
    domain -.->|1 against the rule| application
    driven -->|54| application
    driven -->|35| domain
    driven -.->|2 against the rule| driving
    driving -->|104| application
    driving -.->|1 against the rule| composition
    driving -->|98| domain
    driving -.->|90 against the rule| driven
```

## Imports that break the rule

- `ster.api` (driving) imports `ster.api_server` (driven)
- `ster.api` (driving) imports `ster.plugins.query_trace` (driven)
- `ster.api` (driving) imports `ster.query_trace` (driven)
- `ster.api` (driving) imports `ster.query_trace.answers` (driven)
- `ster.api` (driving) imports `ster.server_settings` (driven)
- `ster.api` (driving) imports `ster.store` (driven)
- `ster.api` (driving) imports `ster.store.repository` (driven)
- `ster.api` (driving) imports `ster.viz_vowl` (driven)
- `ster.cli` (driving) imports `ster.store` (driven)
- `ster.cli.__main__` (driving) imports `ster.compose` (composition)
- `ster.cli._agent` (driving) imports `ster.api_server` (driven)
- `ster.cli._agent` (driving) imports `ster.plugins.talk_to_graph` (driven)
- `ster.cli._cache_cmd` (driving) imports `ster.store._cache` (driven)
- `ster.cli._commands_edit` (driving) imports `ster.store` (driven)
- `ster.cli._endpoint` (driving) imports `ster.endpoint_credentials` (driven)
- `ster.cli._endpoint` (driving) imports `ster.endpoint_probe` (driven)
- `ster.cli._endpoint` (driving) imports `ster.sparql_endpoint` (driven)
- `ster.cli._endpoint_plan` (driving) imports `ster.endpoint_cache` (driven)
- `ster.cli._endpoint_plan` (driving) imports `ster.endpoint_probe` (driven)
- `ster.cli._endpoint_plan` (driving) imports `ster.sparql_endpoint` (driven)
- `ster.cli._export` (driving) imports `ster.viz_vowl` (driven)
- `ster.cli._history` (driving) imports `ster.plugins` (driven)
- `ster.cli._history` (driving) imports `ster.plugins.semanticdiff.history` (driven)
- `ster.cli._login` (driving) imports `ster.endpoint_credentials` (driven)
- `ster.cli._mcp_option` (driving) imports `ster.plugins` (driven)
- `ster.cli._publish` (driving) imports `ster.api_server` (driven)
- `ster.cli._publish` (driving) imports `ster.clipboard` (driven)
- `ster.cli._publish` (driving) imports `ster.server_settings` (driven)
- `ster.cli._publish` (driving) imports `ster.store` (driven)
- `ster.cli._publish` (driving) imports `ster.viz_vowl` (driven)
- `ster.cli._publish` (driving) imports `ster.viz_vowl._claim` (driven)
- `ster.cli._query_launcher` (driving) imports `ster.plugins` (driven)
- `ster.cli._query_launcher` (driving) imports `ster.plugins.semanticdiff` (driven)
- `ster.cli._rdfxml` (driving) imports `ster.store` (driven)
- `ster.cli._serve` (driving) imports `ster.api_server` (driven)
- `ster.cli._serve` (driving) imports `ster.sparql_endpoint` (driven)
- `ster.cli._serve` (driving) imports `ster.viz_vowl` (driven)
- `ster.cli._serve` (driving) imports `ster.viz_vowl._claim` (driven)
- `ster.cli._taxonomy_io` (driving) imports `ster.store` (driven)
- `ster.cli._viewer` (driving) imports `ster.git.manager` (driven)
- `ster.cli._viewer` (driving) imports `ster.plugins.semanticlint` (driven)
- `ster.cli._viewer` (driving) imports `ster.plugins.semanticlint.commit_check` (driven)
- `ster.cli._viewer` (driving) imports `ster.plugins.semanticlint.config` (driven)
- `ster.cli._viewer` (driving) imports `ster.plugins.semanticlint.lint_cache` (driven)
- `ster.cli._viewer` (driving) imports `ster.plugins.semanticlint.runner` (driven)
- `ster.cli._viewer` (driving) imports `ster.store` (driven)
- `ster.cli._workspace_ui` (driving) imports `ster.plugins` (driven)
- `ster.cli._workspace_ui` (driving) imports `ster.plugins.semanticdiff` (driven)
- `ster.cli._workspace_ui` (driving) imports `ster.plugins.talk_to_graph` (driven)
- `ster.cli._workspace_ui` (driving) imports `ster.store.repository` (driven)
- `ster.graph_api.places` (application) imports `ster.store` (driven)
- `ster.graph_overview` (application) imports `ster.sparql_query` (driven)
- `ster.graph_overview` (application) imports `ster.store` (driven)
- `ster.graph_source` (application) imports `ster.sparql_query` (driven)
- `ster.knowledge` (application) imports `ster.live_entity` (driven)
- `ster.knowledge` (application) imports `ster.live_overview` (driven)
- `ster.knowledge` (application) imports `ster.live_search` (driven)
- `ster.knowledge` (application) imports `ster.live_vocabulary` (driven)
- `ster.knowledge` (application) imports `ster.mcp_context` (driving)
- `ster.knowledge` (application) imports `ster.sparql_endpoint` (driven)
- `ster.mcp_context` (driving) imports `ster.api_server` (driven)
- `ster.mcp_context` (driving) imports `ster.live_vocabulary` (driven)
- `ster.mcp_context` (driving) imports `ster.query_trace` (driven)
- `ster.mcp_context` (driving) imports `ster.query_trace.answers` (driven)
- `ster.mcp_context` (driving) imports `ster.query_trace.jsonl` (driven)
- `ster.mcp_context` (driving) imports `ster.query_trace.layout` (driven)
- `ster.mcp_context` (driving) imports `ster.query_trace.materialize` (driven)
- `ster.mcp_context` (driving) imports `ster.query_trace.validation` (driven)
- `ster.mcp_context` (driving) imports `ster.sparql_query` (driven)
- `ster.mcp_context` (driving) imports `ster.sparql_run` (driven)
- `ster.mcp_context` (driving) imports `ster.store` (driven)
- `ster.mcp_context` (driving) imports `ster.viz_timeline.time_shapes` (driven)
- `ster.mcp_server` (driving) imports `ster.query_trace` (driven)
- `ster.mcp_server` (driving) imports `ster.query_trace.agent` (driven)
- `ster.mcp_server` (driving) imports `ster.sparql_run` (driven)
- `ster.nav.logic._global_` (driving) imports `ster.server_settings` (driven)
- `ster.plugins.semanticlint.service` (driven) imports `ster.tui.lint` (driving)
- `ster.plugins.state` (driven) imports `ster.nav.prefs` (driving)
- `ster.query_fault` (application) imports `ster.sparql_query` (driven)
- `ster.schema_check` (application) imports `ster.live_facts` (driven)
- `ster.serve_target` (application) imports `ster.api_server` (driven)
- `ster.serve_target` (application) imports `ster.endpoint_probe` (driven)
- `ster.serve_target` (application) imports `ster.live_source` (driven)
- `ster.serve_target` (application) imports `ster.sparql_endpoint` (driven)
- `ster.serve_target` (application) imports `ster.store` (driven)
- `ster.serve_target` (application) imports `ster.viz_vowl` (driven)
- `ster.sources` (application) imports `ster.live_source` (driven)
- `ster.tui._launch` (driving) imports `ster.sparql_endpoint` (driven)
- `ster.tui.app._actions` (driving) imports `ster.clipboard` (driven)
- `ster.tui.app._config` (driving) imports `ster.plugins` (driven)
- `ster.tui.app._copy_on_select` (driving) imports `ster.clipboard` (driven)
- `ster.tui.app._helpers` (driving) imports `ster.server_settings` (driven)
- `ster.tui.app._source` (driving) imports `ster.entity_source` (driven)
- `ster.tui.config_modal` (driving) imports `ster.plugins` (driven)
- `ster.tui.config_modal` (driving) imports `ster.server_settings` (driven)
- `ster.tui.config_modal._general_mixin` (driving) imports `ster.server_settings` (driven)
- `ster.tui.config_modal._graphviz_mixin` (driving) imports `ster.server_settings` (driven)
- `ster.tui.config_modal._plugins_mixin` (driving) imports `ster.plugins` (driven)
- `ster.tui.config_modal._semanticlint_mixin` (driving) imports `ster.plugins` (driven)
- `ster.tui.config_modal._state_mixin` (driving) imports `ster.plugins` (driven)
- `ster.tui.plugins.query_trace_ui` (driving) imports `ster.plugins.query_trace` (driven)
- `ster.tui.plugins.query_trace_ui` (driving) imports `ster.query_trace` (driven)
- `ster.tui.plugins.query_trace_ui.panel` (driving) imports `ster.plugins.query_trace.sessions` (driven)
- `ster.tui.plugins.query_trace_ui.panel` (driving) imports `ster.query_trace.jsonl` (driven)
- `ster.tui.plugins.query_trace_ui.panel` (driving) imports `ster.query_trace.materialize` (driven)
- `ster.tui.plugins.query_trace_ui.panel` (driving) imports `ster.query_trace.retention` (driven)
- `ster.tui.plugins.semanticlint_ui.problems_modal` (driving) imports `ster.plugins.semanticlint.fixes` (driven)
- `ster.tui.query` (driving) imports `ster.sparql_presets` (driven)
- `ster.tui.query_screen` (driving) imports `ster.sparql_presets` (driven)
- `ster.tui.source_view` (driving) imports `ster.entity_source` (driven)
- `ster.tui.sparql_highlight` (driving) imports `ster.sparql_presets` (driven)
- `ster.tui.viewer_server` (driving) imports `ster.server_settings` (driven)
- `ster.view_links` (application) imports `ster.api_server` (driven)
- `ster.view_links` (application) imports `ster.sparql_query` (driven)
- `ster.view_links` (application) imports `ster.store` (driven)
- `ster.view_links` (application) imports `ster.viz_map.geo_results` (driven)
- `ster.view_links` (application) imports `ster.viz_shared` (driven)
- `ster.view_links` (application) imports `ster.viz_timeline.time_shapes` (driven)
- `ster.view_payload` (application) imports `ster.mcp_context` (driving)
- `ster.viz_discovery` (application) imports `ster.server_settings` (driven)
- `ster.viz_offers` (application) imports `ster.server_settings` (driven)
- `ster.warmup` (application) imports `ster.mcp_context` (driving)
- `ster.warmup` (application) imports `ster.sparql_query._sandbox` (driven)
- `ster.warmup` (application) imports `ster.store` (driven)
- `ster.workspace` (domain) imports `ster.core.ports` (application)
