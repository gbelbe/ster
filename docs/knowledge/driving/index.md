# Driving

Front-ends. The command line, the terminal editor, the HTTP API and the MCP server turn a person's or an agent's request into calls on the application.

May import the layers after it: application, domain. `architecture.yaml` lists the breaches that remain; `docs/architecture/overview.md` is generated from it.

- [api](api-py.md): FastAPI application for the ster ontology REST API.
- [cli](cli.md): Typer CLI — load, operate, save pattern for every mutating command.
- [desktop](desktop.md): The desktop app: ster in a window of its own, with the views it opens as tabs.
- [display](display-py.md): Rich-based display layer — returns renderables, no direct console.print calls.
- [graph_http](graph-http.md): The HTTP adapter of the query side: the part that may import FastAPI.
- [help](help-py.md): Help text for ster — used by the TUI welcome screen and the README.
- [init_ci](init-ci-py.md): Scaffold a GitHub Actions CI workflow into a taxonomy / ontology project.
- [mcp_context](mcp-context-py.md): Read-only context assembly for the MCP server.
- [mcp_server](mcp-server-py.md): MCP (Model Context Protocol) wire layer for ster — read-only.
- [mcp_tools](mcp-tools-py.md): What the MCP server offers: the declaration of each tool, as the client reads it in ``tools/list``.
- [mcp_views](mcp-views-py.md): The MCP ``open_view`` tool: show a query's result in ster's graph, map or timeline.
- [mcp_viz](mcp-viz-py.md): The viz tools as an MCP client sees them: one ``show_<view>`` tool per enabled tool.
- [nav](nav.md): Shared taxonomy detail/flatten logic for the New-TUI.
- [tui](tui.md): ``ster.tui`` — the Textual ontology browser & editor (the "New-TUI").
- [wizard](wizard-py.md): Interactive first-time setup wizard for creating a new taxonomy.
