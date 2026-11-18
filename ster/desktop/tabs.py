"""The tabs of the desktop window: which pages are open and which one is showing.

Pure state, no window and no browser, so every rule below is a plain test. The first tab holds ster itself and
cannot be closed; each view ster opens (the graph, the map, the timeline, the agent page) gets a tab after it.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

HOME_LABEL = "ster"


@dataclass(frozen=True)
class Tab:
    """One page of the window."""

    id: int
    label: str
    url: str
    closable: bool


def _label_of(url: str, label: str) -> str:
    """The name to show: the one given, else the address the page is served from."""
    return label or urlsplit(url).netloc or url


class Tabs:
    """The open tabs, in order, and the one showing."""

    def __init__(self, home_url: str) -> None:
        self._tabs = [Tab(0, HOME_LABEL, home_url, closable=False)]
        self._active = 0
        self._next_id = 1

    @property
    def tabs(self) -> tuple[Tab, ...]:
        return tuple(self._tabs)

    @property
    def active(self) -> Tab:
        return next(tab for tab in self._tabs if tab.id == self._active)

    def open(self, url: str, label: str = "") -> Tab:
        """Show *url* in a tab: the one already holding it (and keeping its name), else a new one.

        *label* only names a new tab.
        """
        tab = self._tab_for(url) or self._add(url, label)
        self._active = tab.id
        return tab

    def activate(self, tab_id: int) -> bool:
        """Show the tab *tab_id*; False when there is no such tab."""
        if self._find(tab_id) is None:
            return False
        self._active = tab_id
        return True

    def close(self, tab_id: int) -> bool:
        """Close the tab *tab_id*; False when it is unknown or cannot be closed.

        Closing the tab that is showing brings back the one to its left.
        """
        tab = self._find(tab_id)
        if tab is None or not tab.closable:
            return False
        index = self._tabs.index(tab)
        del self._tabs[index]
        if self._active == tab_id:
            self._active = self._tabs[index - 1].id
        return True

    def _tab_for(self, url: str) -> Tab | None:
        return next((tab for tab in self._tabs if tab.url == url), None)

    def _add(self, url: str, label: str) -> Tab:
        tab = Tab(self._next_id, _label_of(url, label), url, closable=True)
        self._next_id += 1
        self._tabs.append(tab)
        return tab

    def _find(self, tab_id: int) -> Tab | None:
        return next((tab for tab in self._tabs if tab.id == tab_id), None)
