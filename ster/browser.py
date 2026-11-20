"""The system browser as a :class:`ster.link_opener.LinkOpener`.

The composition root installs it behind the port; no front-end imports this module.
"""

from __future__ import annotations

import webbrowser


class SystemBrowser:
    """Opens links in the machine's default browser."""

    def open(self, url: str, label: str = "") -> bool:  # NOSONAR - the port's signature
        """Open *url* in the system browser, which has no use for *label*; False when there is none to open."""
        return bool(webbrowser.open(url))

    def opened(self, what: str, url: str) -> str:  # NOSONAR - the port's signature
        """Say where *what* went, and the address, which the person can copy into another browser."""
        return f"{what} opened in your browser — {url}"

    def refused(self, what: str) -> str:
        return f"Couldn't open a browser for {what}."
