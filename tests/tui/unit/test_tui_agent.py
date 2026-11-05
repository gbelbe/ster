"""The TUI asks a port for the user's agent; without one the option is off and a question is answered with why not."""

from __future__ import annotations

from pathlib import Path

from ster.model import Taxonomy
from ster.tui import agent


class _Present:
    def is_enabled(self) -> bool:
        return True


def test_without_an_agent_the_option_is_off_and_none_is_set_up(monkeypatch) -> None:
    monkeypatch.setattr(agent, "_installed", None)
    none = agent.current()

    assert none.is_enabled() is False
    assert none.agent_options() == []
    assert none.agent_choice() is None
    assert none.set_agent_choice("recipe") is None


def test_without_an_agent_a_question_is_answered_with_why_not(monkeypatch) -> None:
    monkeypatch.setattr(agent, "_installed", None)

    generated = agent.current().generate_sparql("what is a tent?", Taxonomy())

    assert generated.error == agent.NOT_INSTALLED


def test_without_an_agent_the_page_has_no_address_and_says_why(monkeypatch) -> None:
    monkeypatch.setattr(agent, "_installed", None)

    assert agent.current().page_url(Path("a.ttl"), "http://127.0.0.1", 8000) == (
        None,
        agent.NOT_INSTALLED,
    )


def test_an_installed_agent_is_the_one_asked(monkeypatch) -> None:
    monkeypatch.setattr(agent, "_installed", None)  # put back after the test
    present = _Present()
    agent.install(present)

    assert agent.current() is present


def test_installing_none_goes_back_to_no_agent(monkeypatch) -> None:
    monkeypatch.setattr(agent, "_installed", _Present())
    agent.install(None)

    assert agent.current().is_enabled() is False
