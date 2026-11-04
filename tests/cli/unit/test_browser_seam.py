"""``ster.browser``: the one place ster opens a link, shared by the CLI, the TUI and the MCP layer."""

from __future__ import annotations

import webbrowser

import pytest

from ster import browser


@pytest.mark.parametrize("answer", [True, False])
def test_it_reports_what_the_system_browser_answered(monkeypatch, answer) -> None:
    opened: list[str] = []
    monkeypatch.setattr(webbrowser, "open", lambda url: opened.append(url) or answer)

    assert browser.open_in_browser("http://127.0.0.1:8765/") is answer
    assert opened == ["http://127.0.0.1:8765/"]


def test_a_browser_that_answers_nothing_counts_as_not_opened(monkeypatch) -> None:
    monkeypatch.setattr(webbrowser, "open", lambda _url: None)

    assert browser.open_in_browser("http://x") is False
