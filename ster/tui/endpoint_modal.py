"""The form behind File ▸ Open endpoint…: the address, an optional graph and an optional header.

Nothing is sent from here. The form only asks whether the choice can be opened at all (a malformed address or
header is refused in the form, which stays open) and hands the choice back; the session reads the endpoint.
"""

from __future__ import annotations

from collections.abc import Callable

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.widgets import Input, OptionList, Static

from .endpoints import EndpointChoice
from .hint_bar import Hint
from .modal import ModalBase

_URL, _GRAPH, _HEADER = "#endpoint-url", "#endpoint-graph", "#endpoint-header"
_CANCEL = "cancel"


class EndpointModal(ModalBase[EndpointChoice | None]):  # noqa: V102  # the app pushes it
    """Ask for an endpoint; dismiss with the :class:`EndpointChoice`, or ``None`` when cancelled."""

    DEFAULT_CSS = """  # noqa: V107  # Textual reads it
    #endpoint-box { width: 80%; }
    #endpoint-error { color: $error; height: auto; }
    #endpoint-recent { height: auto; max-height: 6; margin-bottom: 1; }
    """

    BINDINGS = [Binding("escape", _CANCEL, "Cancel")]

    def __init__(self, recent: list[str], refusal: Callable[[EndpointChoice], str | None]) -> None:
        super().__init__()
        self._recent = recent
        self._refusal = refusal

    def compose(self) -> ComposeResult:
        with Vertical(id="endpoint-box", classes="modal-box"):
            yield Input(placeholder="https://example.org/sparql", id="endpoint-url")
            if self._recent:
                yield OptionList(*self._recent, id="endpoint-recent")
            yield Input(placeholder="Named graph (optional)", id="endpoint-graph")
            yield Input(
                placeholder="Header, e.g. Authorization: Bearer … (optional)", id="endpoint-header"
            )
            yield Static("", id="endpoint-error")

    def footer_hints(self) -> list[Hint]:
        return [Hint("⏎", "open", "open"), Hint("esc", _CANCEL, _CANCEL)]

    def on_mount(self) -> None:  # noqa: V105  # Textual calls it
        self.query_one("#endpoint-box").border_title = "Open a SPARQL endpoint (read-only)"  # noqa: V107  # Textual draws it
        self.query_one(_URL, Input).focus()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:  # noqa: V105  # Textual calls it
        """A recent endpoint fills the address; the graph and header may still be added before opening."""
        event.stop()
        url = self.query_one(_URL, Input)
        url.value = str(event.option.prompt)
        url.focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:  # noqa: V105  # Textual calls it
        event.stop()
        self.action_open()

    def _typed(self) -> EndpointChoice:
        return EndpointChoice(
            self.query_one(_URL, Input).value.strip(),
            self.query_one(_GRAPH, Input).value.strip(),
            self.query_one(_HEADER, Input).value.strip(),
        )

    def action_open(self) -> None:
        choice = self._typed()
        why = self._refusal(choice)
        self.query_one("#endpoint-error", Static).update(why or "")
        if why is None:
            self.dismiss(choice)

    def action_cancel(self) -> None:  # noqa: V105  # the escape binding calls it
        self.dismiss(None)
