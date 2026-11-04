"""The "talk to graph" half of the MCP plugin: a local page where the user's own agent answers about this graph.

The page is its own package (``agent_app``, shipped in the same wheel) and runs in its own process. This adapter is
all ster knows of it: whether the option is on, whether an agent could answer, and how to open the page for a file.
It imports nothing of the page's web server, so a menu redraw stays cheap.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ster import plugins as _plugins

if TYPE_CHECKING:
    from agent_app.oneshot import Generated

    from ster.model import Taxonomy

PLUGIN_ID = "mcp"  # one switch: the page lives on the traces the MCP plugin records


def is_enabled() -> bool:
    """True when the MCP plugin is on in the config's Plugins tab (it records the traces and offers the page)."""
    return _plugins.is_enabled(PLUGIN_ID)


def agent_ready() -> bool:
    """True when the option is on *and* an agent or a tool-capable model server is usable right now."""
    if not is_enabled():
        return False
    from agent_app.launcher import has_usable_agent  # noqa: PLC0415

    return has_usable_agent()


def page_url(
    taxonomy_file: Path | None, ster_url: str, ster_port: int
) -> tuple[str | None, str | None]:
    """``(address, None)`` of the page for the ster on *ster_port*, started if needed; or ``(None, why)``.

    One page per open graph: it follows whatever that ster serves. The project folder of *taxonomy_file* (see
    ``ster.project.session_home``: the current folder when the session has no file, as with a SPARQL endpoint) is
    where its history and the traces live.
    """
    from agent_app.launcher import ensure_running  # noqa: PLC0415

    from ster.project import session_home  # noqa: PLC0415

    launch = ensure_running(session_home(taxonomy_file), ster_url.split("://", 1)[-1], ster_port)
    return launch.url, launch.error


def agent_options() -> list[tuple[str, str]]:
    """``(label, recipe file)`` of every agent set up on this machine, for the config menu's selector."""
    from agent_app import launcher, runner  # noqa: PLC0415

    return [(a.label, a.source) for a in runner.load_recipes(launcher.RECIPES) if a.available()]


def agent_choice() -> str | None:
    """The recipe file the user picked as their default agent, None for "automatic" (the first one set up)."""
    from agent_app import choice  # noqa: PLC0415

    return choice.global_choice()


def set_agent_choice(recipe: str | None) -> None:
    """Make *recipe* the user's default agent everywhere (this menu and the agent page); None means automatic."""
    from agent_app import choice  # noqa: PLC0415

    choice.set_global(recipe or None)


NO_VOCABULARY = "no vocabulary source is installed: the composition root installs one."

NO_ENDPOINT = "no MCP endpoint is installed: the composition root installs one."

_vocabulary: Callable[[Taxonomy], dict[str, Any]] | None = None
_endpoint: Callable[[], tuple[str, str]] | None = None


def install_vocabulary(source: Callable[[Taxonomy], dict[str, Any]] | None) -> None:
    """Choose where the file's vocabulary comes from: the plugin owns the question, the CLI answers it."""
    global _vocabulary  # noqa: PLW0603  # installed once, at start-up
    _vocabulary = source


def install_endpoint(source: Callable[[], tuple[str, str]] | None) -> None:
    """Choose where ster's MCP endpoint comes from, as its URL and token: the plugin asks, the root answers.

    The plugin never imports the web server, so a front-end that offers it does not load the server with it.
    """
    global _endpoint  # noqa: PLW0603  # installed once, at start-up
    _endpoint = source


def generate_sparql(question: str, taxonomy: Taxonomy) -> Generated:
    """Ask the user's agent to turn *question* into a SPARQL query over *taxonomy*; the query, or why there is none.

    Blocking (the agent takes seconds): call it off the UI thread. The agent is shown the file's vocabulary and
    reaches ster's MCP endpoint, so ster's server must be up.
    """
    from agent_app import oneshot  # noqa: PLC0415

    from ster.project import session_home  # noqa: PLC0415

    if not is_enabled():
        return oneshot.Generated(error="Turn on the MCP plugin (config → Plugins) to ask an agent.")
    if _vocabulary is None:
        return oneshot.Generated(error=NO_VOCABULARY)
    if _endpoint is None:
        return oneshot.Generated(error=NO_ENDPOINT)
    return oneshot.generate(
        oneshot.Request(
            question,
            _vocabulary(taxonomy),
            oneshot.Endpoint(*_endpoint()),
            session_home(taxonomy.file_path),
        )
    )


__all__ = [
    "PLUGIN_ID",
    "agent_choice",
    "agent_options",
    "agent_ready",
    "generate_sparql",
    "install_endpoint",
    "install_vocabulary",
    "is_enabled",
    "page_url",
    "set_agent_choice",
]
