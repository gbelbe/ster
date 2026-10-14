"""Asking for a SPARQL query in plain language, on the query screen.

ctrl+n opens a one-line bar; Enter sends the question to the user's chosen agent (see ``talk_to_graph``) on a worker
thread, and the query that comes back is put in the editor. It is never run: the user reads it, then presses ctrl+r.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.binding import Binding
from textual.screen import Screen
from textual.widgets import Input, Static, TextArea

if TYPE_CHECKING:
    from agent_app.oneshot import Generated

    from ster.model import Taxonomy

ASK_ID = "query-ask"
_ASK = f"#{ASK_ID}"
_STATUS = "#query-status"


class AskBar(Input):
    """The question line. Escape closes it and returns to the editor, ahead of the screen's own Escape."""

    DEFAULT_CSS = "AskBar { display: none; margin: 0 0 1 0; border: round $accent; }"  # noqa: V107
    BINDINGS = [Binding("escape", "close_bar", "Close", show=False)]

    def action_close_bar(self) -> None:  # noqa: V105
        self.display = False
        self.screen.query_one("#query-editor", TextArea).focus()


class AskScreen(Screen[None]):
    """A screen with an editor that can be filled from a plain-language question."""

    BINDINGS = [Binding("ctrl+n", "ask", "Ask")]
    _tax: Taxonomy  # set by the screen that builds on this one
    _generate: Callable[[str], Generated] | None = None  # tests put a fake here
    _asking = False

    @property
    def _editor(self) -> TextArea:
        raise NotImplementedError

    def compose_ask_bar(self) -> ComposeResult:
        yield AskBar(
            placeholder="Ask in plain language — ⏎ asks your agent · esc cancels", id=ASK_ID
        )

    def action_ask(self) -> None:  # noqa: V105
        bar = self.query_one(_ASK, AskBar)
        bar.display = True
        bar.focus()

    def _generate_query(self, question: str) -> Generated:
        """Ask the agent; blocking, so only ever called from the worker thread (or a test)."""
        from ster.plugins import talk_to_graph  # noqa: PLC0415

        return talk_to_graph.generate_sparql(question, self._tax)

    def on_input_submitted(self, event: Input.Submitted) -> None:  # noqa: V105
        if event.input.id != ASK_ID:
            return
        event.stop()
        if question := event.value.strip():
            self._begin_ask(question)

    def _begin_ask(self, question: str) -> None:
        if self._asking:
            self.notify("Still waiting for the agent — one moment.")
            return
        self._asking = True
        self.query_one(_STATUS, Static).update("Asking your agent…")
        self.run_worker(
            lambda: self._ask_worker(question),
            thread=True,
            name="ster-ask-sparql",
            group="ask-sparql",
        )

    def _ask_worker(self, question: str) -> None:
        """Off the UI thread: the agent takes seconds. Whatever goes wrong is reported, never raised."""
        from agent_app.oneshot import Generated  # noqa: PLC0415

        try:
            result = (self._generate or self._generate_query)(question)
        except Exception as exc:  # noqa: BLE001  # a broken agent must not take the TUI down
            result = Generated(error=f"The agent failed: {exc}")
        self.app.call_from_thread(self._asked, result)

    def _asked(self, result: Generated) -> None:
        self._asking = False
        status = self.query_one(_STATUS, Static)
        if result.sparql is None:
            status.update(f"[red]{result.error}[/red]")
            self.notify(result.error or "No query.", severity="warning")
            return
        self._editor.text = result.sparql
        status.update(f"Query from {result.agent or 'your agent'} — review it, then ctrl+r to run")
        self.query_one(_ASK, AskBar).display = False
        self._editor.focus()
