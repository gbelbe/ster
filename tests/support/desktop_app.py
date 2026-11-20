"""Stand-ins for the window and the terminal UI process, so the desktop app's use case runs for real around them."""

from __future__ import annotations

import urllib.error
import urllib.request
from dataclasses import dataclass, field

from ster import host_link
from ster.desktop import tui_process
from ster.desktop.tui_process import RunningTui
from tests.support.desktop_shell import state_of

MAP_URL = "http://127.0.0.1:8765/views/map/"


@dataclass
class FakeTui:
    """Replaces the terminal UI child process: records how it was started and whether it was stopped."""

    started_in: list = field(default_factory=list)
    stopped: bool = False

    def start(self, serve_command, command, folder, port, environment) -> RunningTui:
        self.started_in.append(folder)
        self.open_url = environment["LINKS"]
        self.environment = dict(environment)
        self.port = port
        return RunningTui(url=tui_process.address_of(port), stop=self._stop)

    def _stop(self) -> None:
        self.stopped = True


class RecordingWindow:
    """A window that notes the page it was given, optionally lets ster open a view while it is up, and closes."""

    def __init__(self, tui: FakeTui, opening: str | None = None) -> None:
        self._tui = tui
        self._opening = opening
        self.page_url = ""
        self.title = ""
        self.tabs: list[str] = []

    def show(self, url: str, title: str) -> None:
        self.page_url, self.title = url, title
        if self._opening:
            host_link.from_endpoint(self._tui.open_url).open(MAP_URL, self._opening)
        self.tabs = [tab["label"] for tab in state_of(self)["tabs"]]


def answers(url: str) -> bool:
    try:
        urllib.request.urlopen(url, timeout=1).close()  # noqa: S310  # local test server
    except urllib.error.URLError:
        return False
    return True
