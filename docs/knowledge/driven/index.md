# Driven

Adapters the application asks for things. The file store, git, the local server, SPARQL endpoints, the viz tools and the plugins.

May import the layers after it: application, domain. `architecture.yaml` lists the breaches that remain; `docs/architecture/overview.md` is generated from it.

- [analysis_cache](analysis-cache-py.md): MD5-based disk cache for taxonomy analysis results.
- [api_server](api-server-py.md): Server lifecycle for the ster ontology API.
- [browser](browser-py.md): Open a URL in the system browser: the one place ster touches ``webbrowser``.
- [clipboard](clipboard-py.md): Best-effort read/write of the local OS clipboard, complementing Textual's OSC 52.
- [endpoint_cache](endpoint-cache-py.md): The saved copy of an endpoint's graph: what was fetched, when, and how it compares with the endpoint now.
- [endpoint_credentials](endpoint-credentials-py.md): The login and password kept for a SPARQL endpoint, and the Basic header made from them.
- [endpoint_probe](endpoint-probe-py.md): What an endpoint holds and what reading it would cost, asked before reading it.
- [entity_source](entity-source-py.md): One entity's own RDF, serialised as Turtle — what the source pane reads from.
- [host_link](host-link-py.md): The desktop window as a ``LinkOpener``: a link is handed to it and becomes a tab.
- [git](git.md): Git integration for ster — version-control for the taxonomy workspace.
- [live_breaker](live-breaker-py.md): Leaving a live endpoint alone while it times out, so ster does not add to the load that is sinking it.
- [live_engine_errors](live-engine-errors-py.md): Telling an agent that an endpoint's own engine is failing, so it does not read that as a mistake in its SPARQL.
- [live_entity](live-entity-py.md): One entity at an endpoint: its own triples first, the declared names as a fallback, the cause when neither.
- [live_facts](live-facts-py.md): What a live endpoint declared for itself, as plain values: the names it gave and what it could not be asked.
- [live_guard](live-guard-py.md): What an endpoint adds to the handling of a failed query: the same for every kind of call made to it.
- [live_overview](live-overview-py.md): The overview of a live session: what its endpoint declares, and no claim about what was not measured.
- [live_schema](live-schema-py.md): The part of an endpoint a live session reads: its schema, asked for term by term, light questions first.
- [live_search](live-search-py.md): Finding a name at an endpoint: the declared names first, then the instances, each bounded and told apart.
- [live_source](live-source-py.md): A source that asks the SPARQL endpoint for each query instead of holding a copy of its graph.
- [live_vocabulary](live-vocabulary-py.md): What a live endpoint holds, learnt by asking for names, never for counts.
- [live_watch](live-watch-py.md): Waiting for a long query without guessing: a healthy endpoint is given time, a saturated one is not waited on.
- [plugins](plugins.md): In-tree, opt-in feature plugins for ster.
- [query_trace](query-trace.md): Portable query execution tracing and PROV-O materialisation.
- [server_settings](server-settings-py.md): Where the ster server's settings live: its address, the graph-viewer thresholds and the API token.
- [sparql_endpoint](sparql-endpoint-py.md): Reading an ontology from a SPARQL endpoint (GraphDB, Fuseki, …), read-only.
- [sparql_presets](sparql-presets-py.md): Built-in preset SPARQL queries and editor keyword list.
- [sparql_query](sparql-query.md): Public surface of ster.sparql_query, now split across submodules.
- [sparql_run](sparql-run-py.md): The trace of one raw SPARQL run: its steps, in order, and how it ends.
- [sparql_runner](sparql-runner-py.md): The SPARQL engine as the TUI's :class:`~ster.tui.sparql.SparqlRunner`: a query run on a graph, normalised.
- [store](store.md): Public surface of ster.store, now split across submodules.
- [taxonomy_treemap](taxonomy-treemap-py.md): Payload builder for the treemap taxonomy view.
- [view_catalog](view-catalog-py.md): ster's own :class:`~ster.core.ports.ViewCatalog`: the map, the timeline and the graph, over the modules that draw them.
- [viewer_server](viewer-server-py.md): The uvicorn-backed :class:`~ster.core.ports.ViewerServer`: ster's own local server.
- [viz_charts](viz-charts.md): The charts viz tool: which chart fits a result, and the page that draws it.
- [viz_graph](viz-graph.md): The graph viz tool: draws the triples of a CONSTRUCT or DESCRIBE result as nodes and edges.
- [viz_map](viz-map.md): The map viz tool: placing the entities of a result on the earth, the page that draws them, and the rules behind both.
- [viz](viz-py.md): Graph visualization helpers — label formatting and node detail builders.
- [vendored](vendored.md): The third-party browser libraries the graph, timeline and map pages need, shipped as files so a first run downloads nothing.
- [viz_shared](viz-shared-py.md): Primitives every visualisation needs — graph, map, timeline.
- [viz_timeline](viz-timeline.md): The timeline viz tool: dating the entities of a result, the page that draws them, and the rules behind both.
- [viz_vowl](viz-vowl.md): Public surface of ster.viz_vowl, now split across submodules.
