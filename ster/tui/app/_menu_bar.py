"""The menu bar's behaviour in the app: F10 and clicks open a menu, an entry runs its action."""

from __future__ import annotations

from textual.css.query import NoMatches

from ster.nav.actions import Menu

from ..menu_bar import MenuBar, MenuDrop
from ._state import _AppState

_MENU_COUNT = len(Menu)
_BAR_SELECTOR = "#menu-bar"
_DROP_SELECTOR = "#menu-drop"
_VEIL_CLASS = "menu-open"  # on the screen while a menu is open: the CSS dims the rest


class _MenuBarMixin(_AppState):
    """Mixin: opening, stepping through and choosing from the menu bar."""

    def action_menu_bar(self) -> None:  # noqa: V105  # Textual binds the action by name
        """F10 → open the first menu, or close the open one."""
        if self.query_one(_BAR_SELECTOR, MenuBar).opened is None:
            self.open_menu(0)
        else:
            self.query_one(_DROP_SELECTOR, MenuDrop).action_close()

    def action_menu(self, title: str) -> None:  # noqa: V105  # Textual binds the action by name
        """Alt+letter → open the menu titled *title*."""
        self.open_menu([menu.value for menu in Menu].index(title))

    def open_menu(self, index: int) -> None:
        self.screen.add_class(_VEIL_CLASS)
        bar = self.query_one(_BAR_SELECTOR, MenuBar)
        bar.opened = index
        bar.refresh()
        self.query_one(_DROP_SELECTOR, MenuDrop).open_menu(
            list(Menu)[index], bar.title_start(index), bar.region.bottom
        )

    def step_menu(self, step: int) -> None:
        """Left / Right inside an open menu → the neighbouring menu, wrapping round."""
        current = self.query_one(_BAR_SELECTOR, MenuBar).opened or 0
        self.open_menu((current + step) % _MENU_COUNT)

    def close_menu_bar(self) -> None:
        try:
            bar = self.query_one(_BAR_SELECTOR, MenuBar)
        except NoMatches:  # the screen is going away
            return
        bar.opened = None
        bar.refresh()
        self.screen.remove_class(_VEIL_CLASS)

    def on_menu_bar_picked(self, message: MenuBar.Picked) -> None:  # noqa: V105  # Textual routes the message by name
        self.open_menu(message.index)

    async def on_menu_drop_chosen(self, message: MenuDrop.Chosen) -> None:  # noqa: V105  # Textual routes the message by name
        """An entry was chosen → run the action its key would run."""
        self._focus_main_tree()
        await self.run_action(message.action)
