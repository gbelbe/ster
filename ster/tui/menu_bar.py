"""The menu bar: a row of menu titles under the header, and the drop-down each one opens.

What the menus hold comes from ``ster.nav.actions``; this module only draws it. Choosing an
entry runs the same action its key runs, so a menu and a shortcut can never disagree.
"""

from __future__ import annotations

from rich.text import Text
from textual import events
from textual.message import Message
from textual.widget import Widget
from textual.widgets import OptionList
from textual.widgets.option_list import Option

from ster.nav.actions import Menu, key_label, menu_entries, unavailable_reason

from .context_menu import ContextMenu

_TITLE_GAP = 2  # blank columns between two titles
_KEY_COLUMN = 4  # blank columns between an entry's label and its key
_LEFT_MARGIN = 1
_REASON_INDENT = 2  # columns the reason is indented under its entry


class MenuBar(Widget):
    """The titles, one row high. A click on a title opens its menu."""

    DEFAULT_CSS = """  # noqa: V107  # Textual reads it
    MenuBar { height: 1; width: 100%; background: $surface; color: $foreground; }
    """

    class Picked(Message):
        """A title was clicked."""

        def __init__(self, index: int) -> None:
            self.index = index
            super().__init__()

    def __init__(self, id: str | None = None) -> None:  # noqa: A002
        super().__init__(id=id)
        self.opened: int | None = None

    def render(self) -> Text:
        line = Text(" " * _LEFT_MARGIN)
        for index, menu in enumerate(Menu):
            style = "reverse bold" if index == self.opened else "bold"
            line.append(f" {menu.value} ", style=style)
            line.append(" " * _TITLE_GAP)
        return line

    def title_at(self, x: int) -> int | None:
        """Which title covers column *x*, or ``None`` between titles."""
        start = _LEFT_MARGIN
        for index, menu in enumerate(Menu):
            width = len(menu.value) + 2
            if start <= x < start + width:
                return index
            start += width + _TITLE_GAP
        return None

    def title_start(self, index: int) -> int:
        """The column where title *index* begins."""
        return _LEFT_MARGIN + sum(len(m.value) + 2 + _TITLE_GAP for m in list(Menu)[:index])

    def on_click(self, event: events.Click) -> None:
        index = self.title_at(event.x)
        if index is not None:
            self.post_message(self.Picked(index))


class MenuDrop(ContextMenu):
    """The drop-down under one title: entries the app cannot run now are greyed."""

    class Chosen(Message):
        """An entry was chosen; ``action`` is the app action it runs."""

        def __init__(self, action: str) -> None:
            self.action = action
            super().__init__()

    BINDINGS = [
        *ContextMenu.BINDINGS,
        ("left", "neighbour(-1)", "Previous menu"),
        ("right", "neighbour(1)", "Next menu"),
    ]

    def open_menu(self, menu: Menu, column: int) -> None:
        """Fill the drop-down with *menu*'s entries and show it under its title."""
        specs = menu_entries(menu)
        width = max(len(spec.label) for spec in specs) + _KEY_COLUMN + 1
        for spec in specs:  # a reason under a greyed entry can be wider than any label
            if not self.app.check_action(spec.id, ()):
                width = max(width, len(unavailable_reason(spec.id)) + _REASON_INDENT)
        self.clear_options()
        self._items = [("", spec.id) for spec in specs]
        self.border_title = menu.value
        self.add_options([self._option(spec, width) for spec in specs])
        self.styles.offset = (column, 1)
        self.styles.width = width + 4
        self.add_class("open")
        self.highlighted = next((i for i, o in enumerate(self.options) if not o.disabled), None)
        self.focus()

    def _option(self, spec, width: int) -> Option:  # noqa: ANN001
        runnable = bool(self.app.check_action(spec.id, ()))
        key = key_label(spec.keys)
        label = f"{spec.label}{' ' * (width - len(spec.label) - len(key))}{key}"
        if runnable:
            return Option(label)
        return Option(
            Text.assemble(
                label, "\n", (f"{' ' * _REASON_INDENT}{unavailable_reason(spec.id)}", "dim italic")
            ),
            disabled=True,
        )

    def close(self) -> None:
        super().close()
        self.app.close_menu_bar()  # type: ignore[attr-defined]

    def action_neighbour(self, step: int) -> None:  # noqa: V105  # Textual binds the action by name
        self.close()
        self.app.step_menu(step)  # type: ignore[attr-defined]

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:  # noqa: V105  # Textual routes the event by name
        event.stop()
        event.prevent_default()  # not the context menu's own handler too
        action = self._items[event.option_index][1]
        self.close()
        self.post_message(self.Chosen(action))
