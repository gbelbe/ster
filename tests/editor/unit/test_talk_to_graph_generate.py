"""The talk-to-graph adapter's query generation and agent choice: what ster calls, with the agent app faked."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from agent_app import choice, oneshot

from ster import plugins, server_settings
from ster.plugins import talk_to_graph


@pytest.fixture(autouse=True)  # noqa: V103
def _isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("ster.nav.prefs._prefs_path", lambda: tmp_path / "prefs.json")
    monkeypatch.setattr(choice, "GLOBAL_FILE", tmp_path / "agent.json")
    monkeypatch.setattr(server_settings, "_TOKEN_FILE", tmp_path / "api_token")
    monkeypatch.setattr(server_settings, "_SERVER_CONFIG_FILE", tmp_path / "server_config.json")


def test_agent_choice_roundtrip() -> None:
    assert talk_to_graph.agent_choice() is None
    talk_to_graph.set_agent_choice("opencode.json")
    assert talk_to_graph.agent_choice() == "opencode.json"
    talk_to_graph.set_agent_choice(None)
    assert talk_to_graph.agent_choice() is None


def test_empty_choice_means_automatic() -> None:
    talk_to_graph.set_agent_choice("opencode.json")
    talk_to_graph.set_agent_choice("")
    assert talk_to_graph.agent_choice() is None


def test_agent_options_lists_only_agents_set_up(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from agent_app import launcher

    recipes = tmp_path / "recipes"
    recipes.mkdir()
    for name, binary in (("here", "python3"), ("gone", "no-such-program-xyz")):
        (recipes / f"{name}.json").write_text(
            json.dumps({"label": name.title(), "binary": binary, "command": [binary]})
        )
    monkeypatch.setattr(launcher, "RECIPES", recipes)
    assert talk_to_graph.agent_options() == [("Here", "here.json")]


def test_generate_sparql_passes_vocabulary_and_endpoint_to_oneshot(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plugins.set_enabled("mcp", True)
    seen: dict = {}

    def fake_generate(request, **kw):  # noqa: ANN001, ANN003
        seen.update(
            question=request.question,
            vocabulary=request.vocabulary,
            url=request.ster.url,
            token=request.ster.token,
            project=request.project,
        )
        return oneshot.Generated(sparql="SELECT 1", agent="fake")

    monkeypatch.setattr(oneshot, "generate", fake_generate)
    monkeypatch.setattr(talk_to_graph, "_vocabulary", lambda tax: {"predicates": ["ex:p"]})
    monkeypatch.setattr(talk_to_graph, "_endpoint", lambda: ("http://127.0.0.1:9999/mcp", "tok"))
    tax = SimpleNamespace(file_path=tmp_path / "o.ttl")

    result = talk_to_graph.generate_sparql("what?", tax)  # type: ignore[arg-type]

    assert result.sparql == "SELECT 1"
    assert seen["question"] == "what?"
    assert seen["vocabulary"] == {"predicates": ["ex:p"]}
    assert seen["url"] == "http://127.0.0.1:9999/mcp"
    assert seen["token"] == "tok"
    assert seen["project"] == tmp_path.resolve() or seen["project"] == tmp_path


def test_generate_sparql_refuses_when_the_mcp_plugin_is_off() -> None:
    plugins.set_enabled("mcp", False)
    tax = SimpleNamespace(file_path=None)
    result = talk_to_graph.generate_sparql("what?", tax)  # type: ignore[arg-type]
    assert result.sparql is None
    assert "MCP plugin" in (result.error or "")


def test_install_vocabulary_chooses_where_the_vocabulary_comes_from(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(talk_to_graph, "_vocabulary", None)  # restored after the test

    def source(_taxonomy):  # noqa: ANN001, ANN202
        return {}

    talk_to_graph.install_vocabulary(source)

    assert talk_to_graph._vocabulary is source  # noqa: SLF001


def test_generate_sparql_refuses_when_no_vocabulary_source_is_installed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plugins.set_enabled("mcp", True)
    monkeypatch.setattr(talk_to_graph, "_vocabulary", None)
    tax = SimpleNamespace(file_path=None)

    result = talk_to_graph.generate_sparql("what?", tax)  # type: ignore[arg-type]

    assert result.sparql is None
    assert result.error == talk_to_graph.NO_VOCABULARY


def test_install_endpoint_chooses_where_the_mcp_endpoint_comes_from(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(talk_to_graph, "_endpoint", None)  # restored after the test

    def source():  # noqa: ANN202
        return ("http://x/mcp", "t")

    talk_to_graph.install_endpoint(source)

    assert talk_to_graph._endpoint is source  # noqa: SLF001


def test_generate_sparql_refuses_when_no_endpoint_is_installed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plugins.set_enabled("mcp", True)
    monkeypatch.setattr(talk_to_graph, "_vocabulary", lambda _tax: {})
    monkeypatch.setattr(talk_to_graph, "_endpoint", None)
    tax = SimpleNamespace(file_path=None)

    result = talk_to_graph.generate_sparql("what?", tax)  # type: ignore[arg-type]

    assert result.sparql is None
    assert result.error == talk_to_graph.NO_ENDPOINT
