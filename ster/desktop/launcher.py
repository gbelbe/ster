"""The desktop app's use case: serve the terminal UI, put it and its views in tabs, and show the window."""

from __future__ import annotations

import signal
import threading
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from . import serve, tui_process

TITLE = "ster"


@dataclass(frozen=True)
class Program:
    """How the app starts parts of itself as child processes, which only the composition root can know.

    *tui_command* runs the terminal UI; *serve_command* is the start of the command that serves it to a page
    (the folder, the port and *tui_command* follow); *link_variable* names the environment variable that
    tells the terminal UI where to post the links it opens, and *server_port_variable* the one that gives its
    own viewer server a port of its own, so it never joins another ster's server on this machine.
    """

    tui_command: str
    serve_command: tuple[str, ...]
    link_variable: str
    server_port_variable: str


class Window(Protocol):
    """Somewhere to show the app's page; ``show`` returns when the person is done with it."""

    def show(self, url: str, title: str) -> None: ...


class AddressOnly:
    """No window: say where the app's page is, and keep serving until interrupted (a browser, a test)."""

    def __init__(self, say: Callable[[str], None], wait: Callable[[], object]) -> None:
        self._say = say
        self._wait = wait

    def show(self, url: str, title: str) -> None:
        self._say(f"{title} is served at {url}")
        self._wait()


def forever() -> object:
    """Block until the process is interrupted."""
    return threading.Event().wait()


def _end_on_terminate(signum: int, frame: object) -> None:
    """Turn a terminate signal into an exit, so the ``with`` below still stops the child processes."""
    raise SystemExit(0)


def run(program: Program, folder: Path, window: Window) -> None:
    """Serve the terminal UI in *folder* with views as tabs, show *window*, and stop everything when it closes."""
    signal.signal(signal.SIGTERM, _end_on_terminate)
    with ExitStack() as running:
        port, viewer_port = tui_process.free_ports(2)
        shell = serve.start(tui_process.address_of(port))
        running.callback(shell.stop)
        tui = tui_process.start(
            program.serve_command,
            program.tui_command,
            folder,
            port,
            {program.link_variable: shell.open_url, program.server_port_variable: str(viewer_port)},
        )
        running.callback(tui.stop)
        window.show(shell.page_url, TITLE)
