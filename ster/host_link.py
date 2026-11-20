"""The desktop window as a :class:`ster.link_opener.LinkOpener`: a link is handed to it and becomes a tab.

The terminal UI runs in a process of its own, started by the desktop launcher, so it cannot call the window. The
launcher gives it the address of a small local endpoint instead (the ``STER_OPEN_URL`` variable), and this adapter
posts each link there. The composition root installs it in place of the system browser when that address is set.
"""

from __future__ import annotations

import json
import urllib.request
from urllib.parse import urlsplit

ENV = "STER_OPEN_URL"
LOCAL_HOSTS = ("127.0.0.1", "localhost")  # NOSONAR - the only addresses a window listens on
TIMEOUT_S = 3


class HostLink:
    """Posts each link to the desktop window's endpoint."""

    def __init__(self, endpoint: str) -> None:
        self._endpoint = endpoint

    def open(self, url: str, label: str = "") -> bool:
        """Hand *url* to the window; False when it does not accept it or does not answer."""
        body = json.dumps({"url": url, "label": label}).encode()
        request = urllib.request.Request(  # noqa: S310  # NOSONAR - from_endpoint only builds this for a local http address
            self._endpoint,
            data=body,
            headers={"Content-Type": "application/json"},  # data makes it a POST
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_S):  # noqa: S310  # NOSONAR - the same local address
                return True
        except (
            OSError
        ):  # no answer (URLError) or a refusal (HTTPError): both mean the link was not shown
            return False

    def opened(self, what: str, url: str) -> str:  # NOSONAR - the port's signature
        """Say where *what* went: a tab of the window, whose address means nothing to the person."""
        return f"{what} opened in a tab"

    def refused(self, what: str) -> str:
        return f"Couldn't open {what} in a tab."


def from_endpoint(endpoint: str | None) -> HostLink | None:
    """The opener for *endpoint*; None when there is none or it is not a local http address."""
    if not endpoint:
        return None
    parts = urlsplit(endpoint)
    if (
        parts.scheme != "http" or parts.hostname not in LOCAL_HOSTS
    ):  # NOSONAR - loopback only; nothing leaves the machine
        return None
    return HostLink(endpoint)
