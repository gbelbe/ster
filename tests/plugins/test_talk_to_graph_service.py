"""The talk-to-graph plugin, as the TUI's agent port: each call goes to the plugin's own function, with its arguments."""

from __future__ import annotations

from pathlib import Path

from ster.model import Taxonomy
from ster.plugins import talk_to_graph as plugin
from ster.plugins.talk_to_graph.service import TalkToGraph


def test_it_is_enabled_when_the_plugin_is(monkeypatch) -> None:
    monkeypatch.setattr(plugin, "is_enabled", lambda: True)

    assert TalkToGraph().is_enabled() is True


def test_it_is_not_enabled_when_the_plugin_is_not(monkeypatch) -> None:
    monkeypatch.setattr(plugin, "is_enabled", lambda: False)

    assert TalkToGraph().is_enabled() is False


def test_a_question_goes_to_the_plugin_with_the_taxonomy(monkeypatch) -> None:
    taxonomy = Taxonomy()
    monkeypatch.setattr(plugin, "generate_sparql", lambda question, tax: (question, tax))

    assert TalkToGraph().generate_sparql("q", taxonomy) == ("q", taxonomy)


def test_the_page_comes_from_the_plugin_for_the_file_and_the_port(monkeypatch) -> None:
    monkeypatch.setattr(plugin, "page_url", lambda file, url, port: (f"{file}|{url}|{port}", None))

    assert TalkToGraph().page_url(Path("a.ttl"), "http://h", 9) == ("a.ttl|http://h|9", None)


def test_the_options_and_the_choice_are_the_plugins(monkeypatch) -> None:
    monkeypatch.setattr(plugin, "agent_options", lambda: [("Claude", "claude.yaml")])
    monkeypatch.setattr(plugin, "agent_choice", lambda: "claude.yaml")

    assert TalkToGraph().agent_options() == [("Claude", "claude.yaml")]
    assert TalkToGraph().agent_choice() == "claude.yaml"


def test_choosing_an_agent_sets_it_in_the_plugin(monkeypatch) -> None:
    chosen: list = []
    monkeypatch.setattr(plugin, "set_agent_choice", chosen.append)

    TalkToGraph().set_agent_choice("claude.yaml")

    assert chosen == ["claude.yaml"]
