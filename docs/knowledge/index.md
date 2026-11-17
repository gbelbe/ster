# ster

The architecture of ster, one page per top-level module or package, grouped by the hexagonal layer `architecture.yaml` puts it in.

- [Composition](composition/index.md): The composition root. `compose.wire()` names the concrete adapters and installs them behind the ports.
- [Driving](driving/index.md): Front-ends. The command line, the terminal editor, the HTTP API and the MCP server turn a person's or an agent's request into calls on the application.
- [Driven](driven/index.md): Adapters the application asks for things. The file store, git, the local server, SPARQL endpoints, the viz tools and the plugins.
- [Application](application/index.md): Use cases and the ports they own. The command pipeline in `core`, the read side (`knowledge`, `graph_api`), the viz-tool contract and registry.
- [Domain](domain/index.md): Pure rules and values. The taxonomy model, the ontology operations, validation and analysis. No I/O, no framework.
- [Shared](shared/index.md): Used by every layer, belongs to none: file locations, the one prompt, optional-package guards.
- [Resources](resources/index.md): Data and static files shipped inside the package: front-end assets, CI templates and sample taxonomies.
