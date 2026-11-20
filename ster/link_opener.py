"""Where a link goes when ster opens one: a port, so a front-end never names a browser.

The terminal editor, the command line, the web layer and the viz tools all open links (the graph, the map,
the timeline, the agent page). They ask :func:`current` and call ``open``; which window shows the link is
decided once, by the composition root, with :func:`install`. Until something is installed ``open`` answers
False, which callers report as they do on a machine with no browser. Every entry point that shows a link
also needs the other installed ports, so it calls ``compose.wire()`` first.
"""

from __future__ import annotations

from typing import Protocol


class LinkOpener(Protocol):  # noqa: V102  # adapters implement it
    """Shows a URL to the person: in the system browser, or in a tab of a host window."""

    def open(self, url: str, label: str = "") -> bool:  # noqa: V105  # adapters implement it
        """Show *url*; *label* names it for a host that has tabs ("Map"), and a browser ignores it.

        False when there is nothing to show it in.
        """

    def opened(self, what: str, url: str) -> str:  # noqa: V105  # adapters implement it
        """What to tell the person once *what* ("Map") is showing: where, in this opener's own words."""

    def refused(self, what: str) -> str:  # noqa: V105  # adapters implement it
        """What to tell the person when *what* ("the map") could not be shown."""


class NothingToOpenWith:
    """What is installed before the composition root chooses: it opens nothing."""

    def open(self, url: str, label: str = "") -> bool:  # noqa: V105  # NOSONAR - the port's signature
        return False

    def opened(self, what: str, url: str) -> str:  # noqa: V105  # NOSONAR - the port's signature
        return f"{what} opened in your browser — {url}"

    def refused(self, what: str) -> str:  # noqa: V105  # NOSONAR - the port's signature
        return f"Couldn't open a browser for {what}."


_opener: LinkOpener = NothingToOpenWith()


def install(opener: LinkOpener) -> None:
    """Choose where links open."""
    global _opener  # noqa: PLW0603  # the port is installed once, at start-up
    _opener = opener


def current() -> LinkOpener:
    """The installed opener, which refuses every link until :func:`install` has run."""
    return _opener
