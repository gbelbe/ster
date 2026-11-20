"""``ster.link_opener``: where a link opens, chosen once at start-up and shared by the CLI, the TUI and the MCP layer."""

from __future__ import annotations

import webbrowser

import pytest

from ster import link_opener
from ster.browser import SystemBrowser

URL = "http://127.0.0.1:8765/"


@pytest.fixture(autouse=True)  # noqa: V103  # pytest collects the fixture by decorator
def restore_opener():
    """Each test installs its own opener; the slot goes back to what it held."""
    before = link_opener.current()
    yield
    link_opener.install(before)


class Recorder:
    def __init__(self) -> None:
        self.opened: list[tuple[str, str]] = []

    def open(self, url: str, label: str = "") -> bool:
        self.opened.append((url, label))
        return True


def test_before_anything_is_installed_no_link_opens() -> None:
    link_opener.install(link_opener.NothingToOpenWith())

    assert link_opener.current().open(URL) is False


def test_the_installed_opener_is_the_one_asked() -> None:
    recorder = Recorder()

    link_opener.install(recorder)

    assert link_opener.current() is recorder
    assert link_opener.current().open(URL, "Map") is True
    assert recorder.opened == [(URL, "Map")]


@pytest.mark.parametrize("answer", [True, False])
def test_the_system_browser_reports_what_the_machine_answered(monkeypatch, answer) -> None:
    opened: list[str] = []
    monkeypatch.setattr(webbrowser, "open", lambda url: opened.append(url) or answer)

    assert SystemBrowser().open(URL, "Map") is answer
    assert opened == [URL]


def test_a_browser_that_answers_nothing_counts_as_not_opened(monkeypatch) -> None:
    monkeypatch.setattr(webbrowser, "open", lambda _url: None)

    assert SystemBrowser().open("http://x") is False


@pytest.mark.parametrize("opener", [SystemBrowser(), link_opener.NothingToOpenWith()])
def test_a_browser_says_where_the_view_went_and_its_address(opener) -> None:
    assert (
        opener.opened("Map", "http://127.0.0.1:1/map")
        == "Map opened in your browser — http://127.0.0.1:1/map"
    )


@pytest.mark.parametrize("opener", [SystemBrowser(), link_opener.NothingToOpenWith()])
def test_a_browser_that_could_not_open_says_so(opener) -> None:
    assert opener.refused("the timeline") == "Couldn't open a browser for the timeline."
