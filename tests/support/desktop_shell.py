"""Helpers for the tests that run the desktop window's server for real."""

from __future__ import annotations

import json
import urllib.request

HOME = "http://127.0.0.1:8000/"
MAP = "http://127.0.0.1:8765/views/map/"


def state_of(running) -> dict:
    """The window's tabs and the one showing, as the page would read them."""
    with urllib.request.urlopen(running.page_url + "tabs", timeout=3) as response:  # noqa: S310  # local test server
        return json.loads(response.read())


def tabs_of(running) -> list[tuple[str, str]]:
    """The (label, url) of each tab."""
    return [(tab["label"], tab["url"]) for tab in state_of(running)["tabs"]]
