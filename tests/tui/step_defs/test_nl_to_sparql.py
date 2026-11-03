"""BDD step defs for generating a SPARQL query from a plain-language question.

Real pieces end to end — the query screen, the agent choice, recipe selection and running the agent — with the agent
itself a tiny Python program standing in for Claude/OpenCode. Only the network address of ster is a placeholder.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import sys
from pathlib import Path

import pytest
from agent_app import choice, oneshot
from pytest_bdd import given, parsers, scenarios, then, when
from textual.app import App
from textual.widgets import Input, Static, TextArea

from ster import mcp_context, plugins, server_settings, store
from ster.cli._app import file_vocabulary
from ster.plugins import talk_to_graph
from ster.tui.query_screen import QueryScreen

pytestmark = pytest.mark.tui  # noqa: V107

scenarios("../../features/sparql/nl_to_sparql.feature")

DEMO = Path(__file__).resolve().parents[2].parent / "ster" / "tui" / "demo.ttl"
QUERY = "SELECT ?s WHERE { ?s ?p ?o } LIMIT 3"


class _Host(App):
    def compose(self):  # type: ignore[no-untyped-def]
        return iter(())


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    monkeypatch.setattr(choice, "GLOBAL_FILE", tmp_path / "global-agent.json")
    monkeypatch.setattr("ster.nav.prefs._prefs_path", lambda: tmp_path / "prefs.json")
    recipes = tmp_path / "recipes"
    recipes.mkdir()
    return {"tmp": tmp_path, "recipes": recipes, "prompt_file": tmp_path / "prompt.txt"}


def _recipe(ctx: dict, name: str, script: str) -> None:
    """A recipe for an "agent": a Python program that gets the prompt on stdin."""
    body = {
        "label": name,
        "binary": sys.executable,
        "command": [sys.executable, "-c", script],
        "output": "text",
    }
    (ctx["recipes"] / f"{name}.json").write_text(json.dumps(body))


def _answers(ctx: dict, name: str, answer: str) -> None:
    script = (
        "import sys, pathlib\n"
        f"pathlib.Path({str(ctx['prompt_file'])!r}).write_text(sys.stdin.read())\n"
        f"print({answer!r})"
    )
    _recipe(ctx, name, script)


def _generator(ctx: dict):  # noqa: ANN202
    tax = store.load(DEMO)
    vocab = mcp_context.vocabulary(tax)

    def generate(question: str) -> oneshot.Generated:
        request = oneshot.Request(
            question,
            vocab,
            oneshot.Endpoint("http://127.0.0.1:1/mcp", "token"),
            ctx["tmp"],
            recipes_dir=ctx["recipes"],
        )
        return oneshot.generate(request, env={})

    return generate


# ── Given ──────────────────────────────────────────────────────────────────────


@given("the SPARQL page is open on a loaded ontology")  # noqa: V103
def _page(ctx: dict) -> None:
    ctx["taxonomy"] = store.load(DEMO)


@given("a usable agent that answers with a SPARQL query")  # noqa: V103
def _agent_ok(ctx: dict) -> None:
    _answers(ctx, "fake", f"```sparql\n{QUERY}\n```")


@given("a usable agent that answers with plain text only")  # noqa: V103
def _agent_prose(ctx: dict) -> None:
    _answers(ctx, "fake", "Sorry, I could not work that out.")


@given("no usable agent")  # noqa: V103
def _agent_none(ctx: dict) -> None:
    pass  # the recipes folder is empty


@given(parsers.parse('the config menu has "{recipe}" as the agent'))  # noqa: V103
def _global_choice(ctx: dict, recipe: str) -> None:
    for name in ("opencode", "claude-code"):
        _answers(ctx, name, f"SELECT '{name}'")
    talk_to_graph.set_agent_choice(recipe)


@given("the project has no agent of its own")  # noqa: V103
def _no_project_choice(ctx: dict) -> None:
    pass


@given(parsers.parse('the project chose "{recipe}" on the agent page'))  # noqa: V103
def _project_choice(ctx: dict, recipe: str) -> None:
    choice.write(ctx["tmp"] / ".ster" / "agent-app" / "agent.json", recipe)


@given("the MCP plugin is on")  # noqa: V103
def _plugin_on(ctx: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server_settings, "_TOKEN_FILE", ctx["tmp"] / "api_token")
    monkeypatch.setattr(server_settings, "_SERVER_CONFIG_FILE", ctx["tmp"] / "server_config.json")
    real_generate = oneshot.generate
    monkeypatch.setattr(  # the recipes folder and a bare environment belong to the test, as in _generator
        oneshot,
        "generate",
        lambda request: real_generate(
            dataclasses.replace(request, recipes_dir=ctx["recipes"]), env={}
        ),
    )
    plugins.set_enabled("mcp", True)


@given("the vocabulary source is the CLI's")  # noqa: V103
def _cli_vocabulary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(talk_to_graph, "_vocabulary", file_vocabulary)


@given("no vocabulary source is installed")  # noqa: V103
def _no_vocabulary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(talk_to_graph, "_vocabulary", None)


# ── When ───────────────────────────────────────────────────────────────────────


@when(parsers.parse('I ask "{question}"'))  # noqa: V103
def _ask(ctx: dict, question: str) -> None:
    async def scenario() -> None:
        app = _Host()
        async with app.run_test(size=(120, 40)) as pilot:
            screen = QueryScreen(ctx["taxonomy"])
            screen._generate = _generator(ctx)
            app.push_screen(screen)
            await pilot.pause()
            ctx["before"] = screen.query_one("#query-editor", TextArea).text
            await pilot.press("ctrl+n")
            screen.query_one("#query-ask", Input).value = question
            await pilot.press("enter")
            await pilot.app.workers.wait_for_complete()
            await pilot.pause()
            ctx["after"] = screen.query_one("#query-editor", TextArea).text
            ctx["status"] = str(screen.query_one("#query-status", Static).render())
            ctx["ran"] = screen._last_result is not None

    asyncio.run(scenario())


@when(parsers.parse('Talk to graph generates a query for "{question}"'))  # noqa: V103
def _generate(ctx: dict, question: str) -> None:
    ctx["result"] = talk_to_graph.generate_sparql(question, ctx["taxonomy"])


@when("the agent that would answer is looked up")  # noqa: V103
def _lookup(ctx: dict) -> None:
    ctx["result"] = _generator(ctx)("anything")


@when(parsers.parse('I pick "{recipe}" as the agent in the config menu'))  # noqa: V103
def _pick(ctx: dict, recipe: str) -> None:
    talk_to_graph.set_agent_choice(recipe)


# ── Then ───────────────────────────────────────────────────────────────────────


@then("the editor contains the agent's query")  # noqa: V103
def _has_query(ctx: dict) -> None:
    assert ctx["after"] == QUERY


@then("the query is the agent's")  # noqa: V103
def _query_is_agents(ctx: dict) -> None:
    assert ctx["result"].sparql == QUERY


@then("I am told no vocabulary source is installed")  # noqa: V103
def _told_no_vocabulary(ctx: dict) -> None:
    assert ctx["result"].error == talk_to_graph.NO_VOCABULARY


@then("the query has not been run")  # noqa: V103
def _not_run(ctx: dict) -> None:
    assert ctx["ran"] is False


@then("the prompt sent to the agent lists the ontology's prefixes and predicates")  # noqa: V103
def _prompt_has_vocabulary(ctx: dict) -> None:
    prompt = ctx["prompt_file"].read_text()
    vocab = mcp_context.vocabulary(ctx["taxonomy"])
    prefix = next(iter(vocab["namespaces"]))
    assert "Ontology vocabulary:" in prompt
    assert prefix in prompt
    assert "predicates" in prompt


@then("I am told no agent is set up")  # noqa: V103
def _told_no_agent(ctx: dict) -> None:
    assert "No agent" in ctx["status"]


@then("I am told the agent returned no query")  # noqa: V103
def _told_no_query(ctx: dict) -> None:
    assert "no SPARQL" in ctx["status"]


@then("the editor is unchanged")  # noqa: V103
def _unchanged(ctx: dict) -> None:
    assert ctx["after"] == ctx["before"]


@then(parsers.parse('it is "{recipe}"'))  # noqa: V103
def _is(ctx: dict, recipe: str) -> None:
    assert ctx["result"].agent + ".json" == recipe


@then(parsers.parse('the global agent file names "{recipe}"'))  # noqa: V103
def _global_names(ctx: dict, recipe: str) -> None:
    assert json.loads(choice.GLOBAL_FILE.read_text()) == {"agent": recipe}
