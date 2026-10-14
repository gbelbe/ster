"""The agent selector on the config menu's MCP tab: which local agent answers, everywhere ster asks one.

One user-wide choice (the file the agent page also reads), so the SPARQL page's "ask in plain language" and the agent
page use the same agent. "Automatic" means the first agent set up on this machine.
"""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.widgets import Select, Static

AUTOMATIC = ""  # the Select value for "no pick": the first agent set up


class AgentChoice(Vertical):
    """A labelled drop-down that saves the user's default agent as soon as it changes."""

    DEFAULT_CSS = "AgentChoice { height: auto; margin: 0 0 1 0; } AgentChoice Select { width: 40; }"  # noqa: V107

    def compose(self) -> ComposeResult:
        from ster.plugins import talk_to_graph  # noqa: PLC0415

        options = [("Automatic (first agent set up)", AUTOMATIC)]
        options += [(label, recipe) for label, recipe in talk_to_graph.agent_options()]
        current = talk_to_graph.agent_choice() or AUTOMATIC
        if current not in {value for _label, value in options}:
            options.append((f"{current} (not set up)", current))  # keep showing what is saved
        yield Static("Agent that answers questions", classes="cfg-label")
        yield Select(options, value=current, allow_blank=False, id="cfg-agent")

    def on_select_changed(self, event: Select.Changed) -> None:  # noqa: V105
        event.stop()  # the modal's own handler saves display/theme; this one is not theirs
        from ster.plugins import talk_to_graph  # noqa: PLC0415

        talk_to_graph.set_agent_choice(str(event.value) or None)
