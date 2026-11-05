"""The talk-to-graph plugin as the TUI's :class:`~ster.tui.agent.Agent`: each call goes to the plugin's own function."""

from __future__ import annotations

from pathlib import Path

from ster.model import Taxonomy

from .. import talk_to_graph as plugin


class TalkToGraph:
    """The installed agent: what the plugin answers, behind the port."""

    def is_enabled(self) -> bool:
        return plugin.is_enabled()

    def generate_sparql(self, question: str, taxonomy: Taxonomy):  # type: ignore[no-untyped-def]  # agent_app's Generated, imported when asked
        return plugin.generate_sparql(question, taxonomy)

    def page_url(
        self, taxonomy_file: Path | None, ster_url: str, ster_port: int
    ) -> tuple[str | None, str | None]:
        return plugin.page_url(taxonomy_file, ster_url, ster_port)

    def agent_options(self) -> list[tuple[str, str]]:
        return plugin.agent_options()

    def agent_choice(self) -> str | None:
        return plugin.agent_choice()

    def set_agent_choice(self, recipe: str | None) -> None:
        plugin.set_agent_choice(recipe)
