"""Asking for a SPARQL query in plain language on the query screen (ctrl+n)."""

from __future__ import annotations

import asyncio
import threading

import pytest
from agent_app.oneshot import Generated
from textual.app import App
from textual.widgets import Input, Static, TextArea

from ster.model import Label, RDFClass, Taxonomy
from ster.tui.query_screen import QueryScreen

pytestmark = pytest.mark.tui  # noqa: V107

BASE = "https://example.org/onto/"
GENERATED = "SELECT ?s WHERE { ?s ?p ?o } LIMIT 3"


def _tax() -> Taxonomy:
    t = Taxonomy()
    t.ontology_uri = BASE.rstrip("/")
    t.owl_classes[BASE + "Person"] = RDFClass(uri=BASE + "Person", labels=[Label("en", "Person")])
    return t


class _Host(App):
    def compose(self):  # type: ignore[no-untyped-def]
        return iter(())


def _run(scenario) -> None:  # noqa: ANN001
    asyncio.run(scenario())


async def _open(app: _Host, pilot, generate) -> QueryScreen:  # noqa: ANN001
    screen = QueryScreen(_tax())
    screen._generate = generate
    app.push_screen(screen)
    await pilot.pause()
    return screen


async def _ask(pilot, screen: QueryScreen, question: str) -> None:  # noqa: ANN001
    await pilot.press("ctrl+n")
    await pilot.pause()
    screen.query_one("#query-ask", Input).value = question
    await pilot.press("enter")
    await pilot.app.workers.wait_for_complete()
    await pilot.pause()


def _status(screen: QueryScreen) -> str:
    return str(screen.query_one("#query-status", Static).render())


def test_the_question_bar_is_hidden_until_ctrl_n() -> None:
    async def scenario() -> None:
        app = _Host()
        async with app.run_test() as pilot:
            screen = await _open(app, pilot, lambda q: Generated(sparql=GENERATED))
            bar = screen.query_one("#query-ask", Input)
            assert not bar.display
            await pilot.press("ctrl+n")
            await pilot.pause()
            assert bar.display and bar.has_focus

    _run(scenario)


def test_submit_fills_editor_and_does_not_run() -> None:
    async def scenario() -> None:
        app = _Host()
        asked: list[str] = []

        def generate(question: str) -> Generated:
            asked.append(question)
            return Generated(sparql=GENERATED, agent="Fake")

        async with app.run_test() as pilot:
            screen = await _open(app, pilot, generate)
            await _ask(pilot, screen, "list some things")
            assert asked == ["list some things"]
            assert screen.query_one("#query-editor", TextArea).text == GENERATED
            assert screen._last_result is None  # never run on its own
            assert "ctrl+r" in _status(screen)
            assert screen.query_one("#query-editor", TextArea).has_focus

    _run(scenario)


def test_failure_shows_warning_and_keeps_editor() -> None:
    async def scenario() -> None:
        app = _Host()
        async with app.run_test() as pilot:
            screen = await _open(app, pilot, lambda q: Generated(error="No agent is set up."))
            before = screen.query_one("#query-editor", TextArea).text
            await _ask(pilot, screen, "anything")
            assert screen.query_one("#query-editor", TextArea).text == before
            assert "No agent is set up." in _status(screen)

    _run(scenario)


def test_an_exception_in_the_agent_is_reported_not_raised() -> None:
    async def scenario() -> None:
        app = _Host()

        def boom(question: str) -> Generated:
            raise RuntimeError("kaboom")

        async with app.run_test() as pilot:
            screen = await _open(app, pilot, boom)
            await _ask(pilot, screen, "anything")
            assert "kaboom" in _status(screen)

    _run(scenario)


def test_ui_stays_responsive_while_agent_runs() -> None:
    async def scenario() -> None:
        app = _Host()
        release = threading.Event()
        started = threading.Event()

        def slow(question: str) -> Generated:
            started.set()
            release.wait(5)
            return Generated(sparql=GENERATED)

        async with app.run_test() as pilot:
            screen = await _open(app, pilot, slow)
            await pilot.press("ctrl+n")
            screen.query_one("#query-ask", Input).value = "slow one"
            await pilot.press("enter")
            for _ in range(50):
                if started.is_set():
                    break
                await pilot.pause(0.02)
            assert started.is_set()
            assert "Asking" in _status(screen)  # the screen answers while the agent works
            release.set()
            await pilot.app.workers.wait_for_complete()
            await pilot.pause()
            assert screen.query_one("#query-editor", TextArea).text == GENERATED

    _run(scenario)


def test_a_second_question_while_one_is_running_is_declined() -> None:
    async def scenario() -> None:
        app = _Host()
        release = threading.Event()
        calls: list[str] = []

        def slow(question: str) -> Generated:
            calls.append(question)
            release.wait(5)
            return Generated(sparql=GENERATED)

        async with app.run_test() as pilot:
            screen = await _open(app, pilot, slow)
            screen._begin_ask("first")
            await pilot.pause(0.1)
            screen._begin_ask("second")
            release.set()
            await pilot.app.workers.wait_for_complete()
            assert calls == ["first"]

    _run(scenario)


def test_empty_question_does_nothing() -> None:
    async def scenario() -> None:
        app = _Host()
        asked: list[str] = []
        async with app.run_test() as pilot:
            screen = await _open(app, pilot, lambda q: asked.append(q) or Generated(sparql="x"))
            await _ask(pilot, screen, "   ")
            assert asked == []

    _run(scenario)


def test_escape_closes_the_bar_before_the_screen() -> None:
    async def scenario() -> None:
        app = _Host()
        async with app.run_test() as pilot:
            screen = await _open(app, pilot, lambda q: Generated(sparql=GENERATED))
            await pilot.press("ctrl+n")
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause()
            assert app.screen is screen  # still on the query screen
            assert not screen.query_one("#query-ask", Input).display
            assert screen.query_one("#query-editor", TextArea).has_focus

    _run(scenario)


def test_the_default_generator_asks_the_adapter(monkeypatch: pytest.MonkeyPatch) -> None:
    from ster.plugins import talk_to_graph

    seen: list[tuple[str, object]] = []

    def fake(question: str, tax: Taxonomy) -> Generated:
        seen.append((question, tax))
        return Generated(sparql=GENERATED)

    monkeypatch.setattr(talk_to_graph, "generate_sparql", fake)
    screen = QueryScreen(_tax())
    assert screen._generate_query("hello").sparql == GENERATED
    assert seen[0][0] == "hello" and seen[0][1] is screen._tax
