# Application

Use cases and the ports they own. The command pipeline in `core`, the read side (`knowledge`, `graph_api`), the viz-tool contract and registry.

May import the layers after it: domain. `architecture.yaml` lists the breaches that remain; `docs/architecture/overview.md` is generated from it.

- [agent_view](agent-view-py.md): What a model is given of a SPARQL answer and of the vocabulary: the policy, not the cutting.
- [core](core.md): Application core for ster — the shared command pipeline every front-end calls.
- [diagnosis](diagnosis-py.md): Why a loaded file produced no entities, and the declarations that would fix it.
- [endpoint_advice](endpoint-advice-py.md): What to tell the reader when an endpoint cannot be reached or answers badly: what happened, and what to check.
- [endpoint_history](endpoint-history-py.md): The list rules for the SPARQL endpoints that loaded properly: newest first, no repeats, ten at most.
- [entity_view](entity-view-py.md): An entity sheet as an agent reads it: the names written short, and a short name taken back as its address.
- [graph_api](graph-api.md): The application core of the query side: use cases over a graph, and no web framework.
- [graph_layout](graph-layout-py.md): Where the graph's nodes were left, remembered in the project.
- [graph_origin](graph-origin-py.md): Where the graph in this session came from: a file, or a SPARQL endpoint read at some moment.
- [graph_overview](graph-overview-py.md): The orientation answer for a graph, read from the same store SPARQL runs against.
- [graph_source](graph-source-py.md): Where the rows of a SPARQL answer come from, behind one small interface.
- [knowledge](knowledge-py.md): What an agent is told about a graph, whether the graph is held here or stays at an endpoint.
- [edit_target](edit-target-py.md): Which open file an edit belongs in: a pure decision from facts, answering with a file, a short list to choose from, or a refusal.
- [session_files](session-files-py.md): The files a session holds and what each may do (main, editable, read-only), changed by one pure value and remembered in the project.
- [session](session-py.md): What can be done to a session's files and in what order: lock, unlock and place a new entity, with the effects injected.
- [link_opener](link-opener-py.md): Where a link goes when ster opens one: a port, so a front-end never names a browser.
- [project](project-py.md): Project file management — .ster/project.json tied to the git root.
- [provenance](provenance-py.md): Which file a statement in the session graph came from.
- [query_fault](query-fault-py.md): Why a query gave no rows, and how that is told: one description for every kind of query, local or live.
- [query_shaping](query-shaping-py.md): The pure parts of making a SPARQL answer small: windows, prefixes, top-N.
- [result_profile](result-profile-py.md): What kind of data a query result holds: the one copy of those rules.
- [schema_check](schema-check-py.md): Names a query uses that the graph does not contain at all, and what was probably meant.
- [search_result](search-result-py.md): What a search gave back, in the one shape a file and an endpoint share.
- [serve_target](serve-target-py.md): What ``ster serve`` serves: a file, or a SPARQL endpoint kept live.
- [server_app](server-app-py.md): The web app the server runs, behind a seam: ``ster.api_server`` starts it and imports none of it.
- [single_flight](single-flight-py.md): Compute an expensive answer once, however many callers ask for it at the same time.
- [sources](sources-py.md): Which source a session's queries run on: the choice between the adapters of the :class:`~ster.graph_source.GraphSource` port.
- [sparql_types](sparql-types-py.md): Shared value types for the SPARQL query engine, kept outside the engine so a front-end can name them without loading it.
- [type_vocabulary](type-vocabulary-py.md): The vocabulary of one type: how it links to the others, what describes it, and what its instances carry.
- [view_links](view-links-py.md): Links to ster's own views for a SPARQL result, and why one may not exist.
- [view_names](view-names-py.md): The names of ster's own views, apart from the code that builds their links.
- [view_payload](view-payload-py.md): A SPARQL answer that also carries a link to one of ster's views, for the callers that ask for one.
- [viz_discovery](viz-discovery-py.md): The composition root of the viz tools: find the installed ones and apply the settings.
- [viz_kit](viz-kit.md): Kit for writing a viz tool: the conformance suite lives in :mod:`ster.viz_kit.testing`.
- [viz_offers](viz-offers-py.md): What the enabled viz tools offer for a query's result: the links an answer carries.
- [viz_registry](viz-registry-py.md): The registry of viz tools: holds the tools it is given and applies the settings.
- [viz_tool](viz-tool-py.md): The contract of a viz tool: what a tool declares, offers and mounts.
- [warmup](warmup-py.md): Load a graph's expensive answers in the background, and say so while that is still going on.
- [working_file](working-file-py.md): Opening a session's files in the only safe order, flushing the pending edit, loading, then applying.
