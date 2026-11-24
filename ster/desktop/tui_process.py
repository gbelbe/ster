"""Starts the terminal UI as a child process and waits until it answers: the desktop's process supervisor."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from .serve import HOST, SCHEME

CREATE_NO_WINDOW = 0x08000000  # Windows: start the child without opening a console window for it
READY_TIMEOUT_SECONDS = 15.0
POLL_SECONDS = 0.2
ANSWER_TIMEOUT_SECONDS = 1.0


class TuiDidNotStart(RuntimeError):
    """The terminal UI process exited, or never answered."""


@dataclass(frozen=True)
class RunningTui:
    """The terminal UI being served: where it answers, and how to end it."""

    url: str
    stop: Callable[[], None]


def free_ports(count: int) -> list[int]:
    """*count* different ports nothing is listening on, found by asking the system for them all at once.

    The probes stay open until every port is known, so the system cannot hand the same one out twice.
    """
    probes = [socket.socket() for _ in range(count)]
    try:
        for probe in probes:
            probe.bind((HOST, 0))
        return [int(probe.getsockname()[1]) for probe in probes]
    finally:
        for probe in probes:
            probe.close()


def _answers(url: str) -> bool:
    try:
        urllib.request.urlopen(url, timeout=ANSWER_TIMEOUT_SECONDS).close()  # noqa: S310  # the loopback address built above
    except OSError:
        return False
    return True


def _wait_until_ready(child: subprocess.Popen[bytes], url: str) -> None:
    deadline = time.monotonic() + READY_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if child.poll() is not None:
            raise TuiDidNotStart(f"the terminal UI exited with code {child.returncode}")
        if _answers(url):
            return
        time.sleep(POLL_SECONDS)
    raise TuiDidNotStart(f"the terminal UI did not answer at {url}")


def address_of(port: int) -> str:
    """Where the terminal UI answers once it is served on *port*."""
    return f"{SCHEME}://{HOST}:{port}"


def _no_console_window() -> int:
    """The process-creation flags that keep the child from opening a console window (only Windows has one)."""
    return CREATE_NO_WINDOW if sys.platform == "win32" else 0


def start(
    serve_command: Sequence[str],
    command: str,
    folder: Path,
    port: int,
    environment: Mapping[str, str],
) -> RunningTui:
    """Serve *command* (a terminal program) in *folder* on *port*, with *environment* added to its own.

    The server is a child process started with *serve_command* and then the folder, the port and *command*.
    """
    url = address_of(port)
    child = subprocess.Popen(  # noqa: S603  # our own interpreter and module
        [*serve_command, str(folder), str(port), command],
        env={**os.environ, **environment},
        creationflags=_no_console_window(),
    )

    def stop() -> None:
        child.terminate()
        child.wait()

    try:
        _wait_until_ready(child, url)
    except TuiDidNotStart:
        stop()
        raise
    return RunningTui(url=url, stop=stop)
