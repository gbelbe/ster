"""BDD step definitions for tests/features/tui/agent_port.feature."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from agent_app.oneshot import Generated
from pytest_bdd import given, parsers, scenarios, then, when

from ster import store
from ster.model import Taxonomy
from ster.plugins import talk_to_graph as plugin
from ster.plugins.talk_to_graph.service import TalkToGraph
from ster.tui import agent, query
from ster.tui.app import OntologyApp
from ster.tui.config_modal._agent_choice import AUTOMATIC, AgentChoice
from ster.tui.query_screen import QueryScreen
from tests.support.link_opener_stub import use_opener

scenarios("../../features/tui/agent_port.feature")

QUESTION = "what is a tent?"
WARNING = "warning"


class _Agent:
    """An installed agent that answers what a scenario tells it to."""

    def __init__(
        self,
        *,
        page: str | None = None,
        why: str | None = None,
        sparql: str = "",
        label: str = "",
        chosen: str | None = None,
    ) -> None:
        self._page, self._why, self._sparql = page, why, sparql
        self._label, self._chosen = label, chosen
        self.saved: list[str | None] = []

    def is_enabled(self) -> bool:
        return True

    def generate_sparql(self, question: str, taxonomy: Taxonomy) -> Generated:
        return Generated(sparql=self._sparql)

    def page_url(self, taxonomy_file, ster_url, ster_port):  # noqa: V105  # it keeps the port's signature
        return self._page, self._why

    def agent_options(self) -> list[tuple[str, str]]:
        return [(self._label, self._chosen or "")] if self._label else []

    def agent_choice(self) -> str | None:
        return self._chosen

    def set_agent_choice(self, recipe: str | None) -> None:
        self.saved.append(recipe)


@pytest.fixture
def ctx(monkeypatch) -> dict:
    monkeypatch.setattr(agent, "_installed", None)  # put back after the scenario
    return {}


@pytest.fixture
def app(tmp_path: Path, monkeypatch, ctx: dict):
    src = tmp_path / "o.ttl"
    src.write_text("@prefix : <https://example.org/o#> .\n", encoding="utf-8")
    opened = OntologyApp(store.load(src), source="o.ttl", path=src)
    monkeypatch.setattr(query, "wait_for_server", lambda _s: True)
    use_opener(monkeypatch, lambda _u: not ctx.get("no_browser", False))
    monkeypatch.setattr("ster.api_server.load_server_config", lambda: ("http://127.0.0.1", 8765))
    return opened


@given("no browser can be opened")  # noqa: V103  # pytest-bdd step, collected by decorator
def given_no_browser(ctx: dict) -> None:
    ctx["no_browser"] = True


@given("no agent is installed")  # noqa: V103  # pytest-bdd step, collected by decorator
def given_none(ctx: dict) -> None:
    agent.install(None)


@given(parsers.parse('an installed agent that names the page "{address}"'))  # noqa: V103  # pytest-bdd step
def given_page(ctx: dict, address: str) -> None:
    agent.install(_Agent(page=address))


@given(parsers.parse('an installed agent that cannot start the page because "{why}"'))  # noqa: V103  # pytest-bdd step
def given_no_page(ctx: dict, why: str) -> None:
    agent.install(_Agent(why=why))


@given(parsers.parse('an installed agent that answers every question with "{sparql}"'))  # noqa: V103  # pytest-bdd step
def given_answers(ctx: dict, sparql: str) -> None:
    agent.install(_Agent(sparql=sparql))


@given(parsers.parse('an installed agent that knows "{label}" and has "{recipe}" chosen'))  # noqa: V103  # pytest-bdd step
def given_knows(ctx: dict, label: str, recipe: str) -> None:
    ctx["agent"] = _Agent(label=label, chosen=recipe)
    agent.install(ctx["agent"])


@given("the talk-to-graph plugin as the installed agent")  # noqa: V103  # pytest-bdd step, collected by decorator
def given_plugin(ctx: dict, monkeypatch) -> None:
    ctx["calls"] = calls = []
    monkeypatch.setattr(plugin, "is_enabled", lambda: calls.append("enabled") or True)
    monkeypatch.setattr(
        plugin, "generate_sparql", lambda q, tax: calls.append(("ask", q, tax)) or "answer"
    )
    monkeypatch.setattr(
        plugin,
        "page_url",
        lambda file, url, port: calls.append(("page", file, url, port)) or ("addr", None),
    )
    monkeypatch.setattr(
        plugin, "agent_options", lambda: calls.append("options") or [("Claude", "claude.yaml")]
    )
    monkeypatch.setattr(plugin, "agent_choice", lambda: calls.append("choice") or "claude.yaml")
    monkeypatch.setattr(plugin, "set_agent_choice", lambda recipe: calls.append(("set", recipe)))
    agent.install(TalkToGraph())


@when("a question is asked")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_asked(ctx: dict) -> None:
    ctx["answer"] = agent.current().generate_sparql(QUESTION, Taxonomy())


@when("the agent key opens the page")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_key(ctx: dict, app) -> None:
    ctx["outcome"] = app._open_agent_page()


@when("a question is asked in the query screen")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_asked_in_screen(ctx: dict) -> None:
    ctx["generated"] = QueryScreen(Taxonomy())._generate_query(QUESTION)


@when("the config menu draws its agent choice")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_draws(ctx: dict) -> None:
    ctx["widgets"] = list(AgentChoice().compose())


@then("the option is off and no agent is set up")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_off(ctx: dict) -> None:
    none = agent.current()
    assert none.is_enabled() is False
    assert none.agent_options() == []
    assert none.agent_choice() is None
    assert none.set_agent_choice("x") is None


@then("the answer is an error saying no agent is installed")  # noqa: V103  # pytest-bdd step
def then_error(ctx: dict) -> None:
    assert ctx["answer"].error == agent.NOT_INSTALLED


@then("the agent page has no address and says why")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_no_address(ctx: dict) -> None:
    assert agent.current().page_url(Path("a.ttl"), "http://127.0.0.1", 1) == (
        None,
        agent.NOT_INSTALLED,
    )


@then(parsers.parse('the editor says the agent page was opened at "{address}"'))  # noqa: V103  # pytest-bdd step
def then_opened(ctx: dict, address: str) -> None:
    assert ctx["outcome"] == (f"Agent page opened in your browser — {address}", None)


@then(parsers.parse('the editor warns "{why}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def then_warns(ctx: dict, why: str) -> None:
    assert ctx["outcome"] == (why, WARNING)


@then(parsers.parse('the query screen is given "{sparql}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def then_given(ctx: dict, sparql: str) -> None:
    assert ctx["generated"].sparql == sparql


@then(parsers.parse('the choice lists "{label}" for "{recipe}" after the automatic one'))  # noqa: V103  # pytest-bdd step
def then_lists(ctx: dict, label: str, recipe: str) -> None:
    options = ctx["widgets"][-1]._options
    assert [value for _name, value in options if value is not None][:2] == [AUTOMATIC, recipe]
    assert any(name == label for name, _value in options)


@then(parsers.parse('choosing "{recipe}" again saves it in the installed agent'))  # noqa: V103  # pytest-bdd step
def then_saves(ctx: dict, recipe: str) -> None:
    stopped: list[bool] = []
    AgentChoice().on_select_changed(
        SimpleNamespace(stop=lambda: stopped.append(True), value=recipe)
    )
    assert stopped == [True]
    assert ctx["agent"].saved == [recipe]


@then("every call of the port goes to the plugin with its arguments")  # noqa: V103  # pytest-bdd step
def then_plugin(ctx: dict) -> None:
    port = agent.current()
    taxonomy = Taxonomy()
    assert port.is_enabled() is True
    assert port.generate_sparql(QUESTION, taxonomy) == "answer"
    assert port.page_url(Path("a.ttl"), "http://h", 9) == ("addr", None)
    assert port.agent_options() == [("Claude", "claude.yaml")]
    assert port.agent_choice() == "claude.yaml"
    port.set_agent_choice("claude.yaml")
    assert ctx["calls"] == [
        "enabled",
        ("ask", QUESTION, taxonomy),
        ("page", Path("a.ttl"), "http://h", 9),
        "options",
        "choice",
        ("set", "claude.yaml"),
    ]
