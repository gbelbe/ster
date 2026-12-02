"""A read-only window of steps: a title, a scrollable text, esc to close."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.widgets import Static

from .hint_bar import Hint
from .modal import ModalBase

_DISMISS = "dismiss"


class InstructionsModal(ModalBase[None]):
    """Shows *text* as it is: no markup is read, so a snippet of code can hold brackets."""

    DEFAULT_CSS = "#instructions-box { width: 80%; max-width: 100; max-height: 90%; }"  # noqa: V107  # Textual reads it

    BINDINGS = [Binding("escape", _DISMISS, "Close"), Binding("q", _DISMISS, "Close")]

    def __init__(self, title: str, text: str) -> None:
        super().__init__()
        self._title = title
        self._text = text

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="instructions-box", classes="modal-box"):
            yield Static(self._text, markup=False)

    def footer_hints(self) -> list[Hint]:
        return [Hint("↑↓", "scroll"), Hint("esc / q", "close", _DISMISS)]

    def on_mount(self) -> None:  # noqa: V105  # Textual calls it
        box = self.query_one("#instructions-box")
        box.border_title = self._title
        box.focus()
