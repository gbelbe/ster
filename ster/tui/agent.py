"""The user's agent the TUI asks questions of, behind one port.

The TUI depends on :class:`Agent` only; it names no plugin module. The composition root installs the real one with
:func:`install` (the talk-to-graph plugin's, ``ster.plugins.talk_to_graph.service``); until then :func:`current` answers
that the option is off and no agent is set up.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from ..model import Taxonomy

if TYPE_CHECKING:
    from agent_app.oneshot import Generated

NOT_INSTALLED = "no agent is installed: the composition root installs one."


class Agent(Protocol):  # noqa: V102  # the talk-to-graph plugin implements it
    """The agent that turns a question into a query, and the page where it answers."""

    def is_enabled(self) -> bool: ...  # noqa: V105  # the talk-to-graph plugin implements it

    def generate_sparql(self, question: str, taxonomy: Taxonomy) -> Generated: ...  # noqa: V105  # implemented by the plugin

    def page_url(
        self, taxonomy_file: Path | None, ster_url: str, ster_port: int
    ) -> tuple[str | None, str | None]: ...  # noqa: V105  # implemented by the plugin

    def agent_options(self) -> list[tuple[str, str]]: ...  # noqa: V105  # the talk-to-graph plugin implements it

    def agent_choice(self) -> str | None: ...  # noqa: V105  # the talk-to-graph plugin implements it

    def set_agent_choice(self, recipe: str | None) -> None: ...  # noqa: V105  # the talk-to-graph plugin implements it


class NoAgent:
    """No agent: the option is off, none is set up, and a question or a page is answered with why not."""

    def is_enabled(self) -> bool:
        return False

    def generate_sparql(self, _question: str, _taxonomy: Taxonomy) -> Generated:
        from agent_app.oneshot import Generated  # noqa: PLC0415

        return Generated(error=NOT_INSTALLED)

    def page_url(
        self, _taxonomy_file: Path | None, _ster_url: str, _ster_port: int
    ) -> tuple[str | None, str | None]:
        return None, NOT_INSTALLED

    def agent_options(self) -> list[tuple[str, str]]:
        return []

    def agent_choice(self) -> str | None:
        return None

    def set_agent_choice(self, _recipe: str | None) -> None:
        return None


_installed: Agent | None = None


def install(agent: Agent | None) -> None:
    """Make *agent* the one the TUI asks; None goes back to no agent."""
    global _installed  # noqa: PLW0603
    _installed = agent


def current() -> Agent:
    """The installed agent, or one that is not set up."""
    return _installed if _installed is not None else NoAgent()
