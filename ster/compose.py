"""The composition root of ``ster``: the one place that names a concrete adapter and hands it to a front-end.

The front-ends (the command line, the terminal UI) and the plugins ask for what they need through ports and
install slots, and never import the thing that answers. :func:`wire` chooses the answers; :func:`main` wires
and then runs the command line, so ``ster`` starts here. A program that wants only the command line, or only
the terminal UI, builds its own root and does not import this one.
"""

from __future__ import annotations

import os
from functools import partial
from pathlib import Path

import typer

from . import host_link, link_opener
from .browser import SystemBrowser
from .compose_tools import ProjectFiles
from .core.ports import ViewerServer
from .endpoint_sessions import SparqlEndpointSessions
from .git.activity import GitActivity
from .plugins import talk_to_graph
from .server_app import ServerApp
from .server_app import install as install_server_app
from .sparql_runner import GraphQueryRunner
from .store.graphs import StoreGraphs
from .store.repository import FileRepository
from .tui.launcher import TuiEditor
from .tui.ports import Ports
from .tui.ports import install as install_ports
from .view_catalog import ApiViews
from .viewer_server import ApiServerViewer


def file_vocabulary(taxonomy):  # type: ignore[no-untyped-def]
    """The file's real vocabulary for Talk to graph; the MCP layer is imported when a question is asked."""
    from . import mcp_context  # noqa: PLC0415

    return mcp_context.vocabulary(taxonomy)


def mcp_endpoint() -> tuple[str, str]:
    """ster's own MCP endpoint and its token, for the agent Talk to graph asks; the server is imported when asked."""
    from .api_server import load_server_config, load_token  # noqa: PLC0415

    url, port = load_server_config()
    return f"{url}:{port}/mcp", load_token()


def load_server_app() -> ServerApp:
    """The web app, imported when a server is started rather than when the CLI is."""
    from .api import SSEBroadcaster, create_app

    return ServerApp(create_app, SSEBroadcaster)


def wire(viewer: ViewerServer | None = None, *, web_app: bool = True) -> None:
    """Install the real adapters. *viewer* stands in for the local viewer server; *web_app* installs the web app."""
    from .cli._editor import install as install_editor
    from .cli._lint_gate import install as install_lint_gate
    from .plugins.talk_to_graph.service import TalkToGraph
    from .plugins.turtle_lsp.gate import TurtleLspGate
    from .plugins.turtle_lsp.service import TurtleLint
    from .tui.plugins.query_trace_ui import QueryTraceScreens
    from .tui.plugins.semanticlint_ui import SemanticLintScreens

    server = viewer if viewer is not None else ApiServerViewer()
    install_ports(
        Ports(
            repository=FileRepository(),
            graphs=StoreGraphs(),
            view_catalog=ApiViews(server),
            viewer_server=server,
            file_activity=GitActivity(),
            lint=TurtleLint(),
            agent=TalkToGraph(),
            sparql=GraphQueryRunner(),
            lint_screens=SemanticLintScreens(),
            trace_screens=QueryTraceScreens(),
            project_tools=ProjectFiles(),
            endpoints=SparqlEndpointSessions(),
        )
    )
    install_editor(TuiEditor())
    install_lint_gate(TurtleLspGate())
    link_opener.install(host_link.from_endpoint(os.environ.get(host_link.ENV)) or SystemBrowser())
    talk_to_graph.install_vocabulary(file_vocabulary)
    talk_to_graph.install_endpoint(mcp_endpoint)
    if web_app:
        install_server_app(load_server_app)


def register_desktop(app: typer.Typer) -> None:
    """Add ``ster desktop`` to the command line: the one place the command line learns of the desktop."""

    @app.command("desktop")  # noqa: V103  # Typer calls it
    def cmd_desktop(
        folder: Path = typer.Argument(
            Path("~"), help="The folder to start in (default: your home folder)."
        ),
        no_window: bool = typer.Option(
            False, "--no-window", help="Serve the page without opening a window."
        ),
    ) -> None:
        """Open ster in a window of its own, with graph, map, timeline and agent views as tabs."""
        from . import desktop_app  # noqa: PLC0415  # the desktop and its optional extra load only when asked for
        from .desktop import launcher  # noqa: PLC0415
        from .desktop.window import NativeWindow  # noqa: PLC0415

        window = (
            launcher.AddressOnly(partial(print, flush=True), launcher.forever)
            if no_window
            else NativeWindow()
        )
        desktop_app.run(folder.expanduser(), window)


def main() -> None:
    """Entry point of the ``ster`` command: wire the adapters, then run the command line."""
    from .cli import app
    from .cli import main as run

    wire()
    register_desktop(app)
    run()
