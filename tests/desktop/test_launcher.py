"""``ster.desktop.launcher``: what it starts, in what order, and that a window that fails still stops everything."""

from __future__ import annotations

import signal
from pathlib import Path

import pytest

from ster.desktop import launcher, serve, tui_process
from ster.desktop.serve import RunningShell
from ster.desktop.tui_process import RunningTui

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests


PROGRAM = launcher.Program("the-tui", ("serve", "--flag"), "LINKS", "VIEWER_PORT")


@pytest.fixture
def log(monkeypatch):
    events: list = []
    monkeypatch.setattr(tui_process, "free_ports", lambda count: [5555, 6666][:count])
    monkeypatch.setattr(
        serve,
        "start",
        lambda home: (
            events.append(("shell", home))
            or RunningShell(
                "http://page/", "http://page/open", lambda: events.append("shell stopped")
            )
        ),
    )
    monkeypatch.setattr(
        tui_process,
        "start",
        lambda serve_command, command, folder, port, environment: (
            events.append(("tui", serve_command, command, folder, port, environment))
            or RunningTui("http://tui", lambda: events.append("tui stopped"))
        ),
    )
    return events


class Window:
    def __init__(self, events: list, fails: bool = False) -> None:
        self._events, self._fails = events, fails

    def show(self, url: str, title: str) -> None:
        self._events.append(("window", url, title))
        if self._fails:
            raise RuntimeError("no display")


def test_the_page_holds_the_tui_the_tui_posts_to_the_page_and_the_window_shows_the_page(
    log,
) -> None:
    launcher.run(PROGRAM, Path("notes"), Window(log))

    assert log[:3] == [
        ("shell", "http://127.0.0.1:5555"),
        (
            "tui",
            ("serve", "--flag"),
            "the-tui",
            Path("notes"),
            5555,
            {"LINKS": "http://page/open", "VIEWER_PORT": "6666"},
        ),
        ("window", "http://page/", "ster"),
    ]


def test_closing_the_window_stops_the_tui_then_the_page(log) -> None:
    launcher.run(PROGRAM, Path("notes"), Window(log))

    assert log[3:] == ["tui stopped", "shell stopped"]


def test_a_window_that_fails_still_stops_both(log) -> None:
    with pytest.raises(RuntimeError, match="no display"):
        launcher.run(PROGRAM, Path("notes"), Window(log, fails=True))

    assert log[-2:] == ["tui stopped", "shell stopped"]


def test_a_tui_that_does_not_start_stops_the_page(log, monkeypatch) -> None:
    def refuse(*args):
        raise tui_process.TuiDidNotStart("nope")

    monkeypatch.setattr(tui_process, "start", refuse)

    with pytest.raises(tui_process.TuiDidNotStart):
        launcher.run(PROGRAM, Path("notes"), Window(log))

    assert log == [("shell", "http://127.0.0.1:5555"), "shell stopped"]


def test_a_terminate_signal_becomes_an_exit(log) -> None:
    previous = signal.getsignal(signal.SIGTERM)
    try:
        launcher.run(PROGRAM, Path("notes"), Window(log))
        handler = signal.getsignal(signal.SIGTERM)
    finally:
        signal.signal(signal.SIGTERM, previous)

    with pytest.raises(SystemExit) as exit_:
        handler(signal.SIGTERM, None)
    assert exit_.value.code == 0


def test_without_a_window_the_address_is_said_and_then_it_waits() -> None:
    said: list[str] = []
    waited: list[int] = []

    launcher.AddressOnly(said.append, lambda: waited.append(1)).show("http://page/", "ster")

    assert said == ["ster is served at http://page/"]
    assert waited == [1]


def test_forever_blocks_on_an_event_nothing_sets(monkeypatch) -> None:
    waits: list[str] = []

    class Event:
        def wait(self) -> str:
            waits.append("waited")
            return "released"

    monkeypatch.setattr(launcher.threading, "Event", Event)

    assert launcher.forever() == "released"
    assert waits == ["waited"]
