# Composition

The composition root. `compose.wire()` names the concrete adapters and installs them behind the ports.

May import the layers after it: driving, driven, application, domain. `architecture.yaml` lists the breaches that remain; `docs/architecture/overview.md` is generated from it.

- [compose](compose-py.md): The composition root of ``ster``: the one place that names a concrete adapter and hands it to a front-end.
- [compose_query](compose-query-py.md): The composition root of ster-query: an MCP server and an API over one SPARQL endpoint, configured by flags or the environment.
- [compose_tools](compose-tools-py.md): The housekeeping the menus offer on the open file, built from the command line's own code.
- [desktop_app](desktop-app-py.md): The desktop app as one program: the window, and the terminal UI and page server it starts as children of itself.
- [__main__](main-py.md): Entry point of `python -m ster`: it calls `compose.main`, which wires the application and starts the command line.
