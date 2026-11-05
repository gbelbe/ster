"""The composition root of ``ster``: the one place that names a concrete adapter and hands it to a front-end.

The front-ends (the command line, the terminal UI) and the plugins ask for what they need through ports and
install slots, and never import the thing that answers. :func:`wire` chooses the answers; :func:`main` wires
and then runs the command line, so ``ster`` starts here. A program that wants only the command line, or only
the terminal UI, builds its own root and does not import this one.
"""

from __future__ import annotations

from .core.ports import ViewerServer
from .git.activity import GitActivity
from .plugins import talk_to_graph
from .server_app import ServerApp
from .server_app import install as install_server_app
from .store.graphs import StoreGraphs
from .store.repository import FileRepository
from .tui.agent import install as install_agent
from .tui.file_activity import install as install_file_activity
from .tui.graphs import install as install_graphs
from .tui.launcher import TuiEditor
from .tui.lint import install as install_lint
from .tui.repository import install as install_repository
from .tui.view_catalog import install as install_view_catalog
from .tui.viewer_server import install as install_viewer_server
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
    from .plugins.semanticlint.service import SemanticLint
    from .plugins.talk_to_graph.service import TalkToGraph

    server = viewer if viewer is not None else ApiServerViewer()
    install_viewer_server(server)
    install_view_catalog(ApiViews(server))
    install_repository(FileRepository())
    install_graphs(StoreGraphs())
    install_file_activity(GitActivity())
    install_lint(SemanticLint())
    install_agent(TalkToGraph())
    install_editor(TuiEditor())
    talk_to_graph.install_vocabulary(file_vocabulary)
    talk_to_graph.install_endpoint(mcp_endpoint)
    if web_app:
        install_server_app(load_server_app)


def main() -> None:
    """Entry point of the ``ster`` command: wire the adapters, then run the command line."""
    from .cli import main as run

    wire()
    run()
