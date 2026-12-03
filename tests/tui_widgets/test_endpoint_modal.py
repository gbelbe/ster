"""The form behind File ▸ Open endpoint…, and the port the rest of the TUI reaches endpoints through."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from textual.app import App
from textual.widgets import Input, OptionList

from ster.tui import endpoints
from ster.tui.endpoint_modal import EndpointModal
from ster.tui.endpoints import EndpointChoice, EndpointRefused, NoEndpoints

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

URL = "https://a.example/sparql"
OTHER = "https://b.example/sparql"
WHY = "Type the address of an endpoint."


class _Host(App):
    def __init__(self) -> None:
        super().__init__()
        self.results: list[Any] = []

    def compose(self):  # type: ignore[no-untyped-def]
        return iter(())


def _refuse_empty(choice: EndpointChoice) -> str | None:
    return None if choice.url else WHY


def _run(scenario) -> None:  # type: ignore[no-untyped-def]
    asyncio.run(scenario())


def _open(app: _Host, recent: list[str] | None = None, refusal=_refuse_empty) -> EndpointModal:  # type: ignore[no-untyped-def]
    modal = EndpointModal(recent or [], refusal)
    app.push_screen(modal, app.results.append)
    return modal


async def _type(pilot, app: _Host, selector: str, text: str) -> None:  # type: ignore[no-untyped-def]
    app.screen.query_one(selector, Input).value = text
    await pilot.pause()


# ── what the form shows ──────────────────────────────────────────────────────


def test_the_address_field_has_the_focus_and_no_recent_list_when_there_are_none() -> None:
    async def scenario() -> None:
        app = _Host()
        async with app.run_test() as pilot:
            modal = _open(app)
            await pilot.pause()
            assert app.focused is modal.query_one("#endpoint-url", Input)
            assert not modal.query("#endpoint-recent")

    _run(scenario)


def test_the_recent_endpoints_are_listed_in_the_order_given() -> None:
    async def scenario() -> None:
        app = _Host()
        async with app.run_test() as pilot:
            modal = _open(app, [URL, OTHER])
            await pilot.pause()
            recent = modal.query_one("#endpoint-recent", OptionList)
            assert [
                str(recent.get_option_at_index(i).prompt) for i in range(recent.option_count)
            ] == [
                URL,
                OTHER,
            ]

    _run(scenario)


def test_choosing_a_recent_endpoint_fills_the_address_and_does_not_submit() -> None:
    async def scenario() -> None:
        app = _Host()
        async with app.run_test() as pilot:
            modal = _open(app, [URL, OTHER])
            await pilot.pause()
            modal.query_one("#endpoint-recent", OptionList).action_cursor_down()
            modal.query_one("#endpoint-recent", OptionList).action_select()
            await pilot.pause()
            assert modal.query_one("#endpoint-url", Input).value == OTHER
            assert app.focused is modal.query_one("#endpoint-url", Input)
            assert app.results == []  # still open: the person may add a graph

    _run(scenario)


# ── what comes back ──────────────────────────────────────────────────────────


def test_enter_hands_back_the_address_the_graph_and_the_header_without_surrounding_spaces() -> None:
    async def scenario() -> None:
        app = _Host()
        async with app.run_test() as pilot:
            modal = _open(app)
            await pilot.pause()
            await _type(pilot, app, "#endpoint-url", f"  {URL} ")
            await _type(pilot, app, "#endpoint-graph", " https://a.example/g1 ")
            await _type(pilot, app, "#endpoint-header", " Authorization: Bearer x ")
            modal.query_one("#endpoint-url", Input).focus()
            await pilot.press("enter")
            await pilot.pause()
            assert app.results == [
                EndpointChoice(URL, "https://a.example/g1", "Authorization: Bearer x")
            ]

    _run(scenario)


def test_the_graph_and_the_header_are_optional() -> None:
    async def scenario() -> None:
        app = _Host()
        async with app.run_test() as pilot:
            _open(app)
            await pilot.pause()
            await _type(pilot, app, "#endpoint-url", URL)
            await pilot.press("enter")
            await pilot.pause()
            assert app.results == [EndpointChoice(URL, "", "")]

    _run(scenario)


@pytest.mark.parametrize("field", ["#endpoint-graph", "#endpoint-header"])
def test_enter_in_any_field_submits(field: str) -> None:
    async def scenario() -> None:
        app = _Host()
        async with app.run_test() as pilot:
            modal = _open(app)
            await pilot.pause()
            await _type(pilot, app, "#endpoint-url", URL)
            modal.query_one(field, Input).focus()
            await pilot.press("enter")
            await pilot.pause()
            assert app.results == [EndpointChoice(URL, "", "")]

    _run(scenario)


def test_escape_hands_back_nothing() -> None:
    async def scenario() -> None:
        app = _Host()
        async with app.run_test() as pilot:
            _open(app)
            await pilot.pause()
            await _type(pilot, app, "#endpoint-url", URL)
            await pilot.press("escape")
            await pilot.pause()
            assert app.results == [None]

    _run(scenario)


# ── refusing, in the form ────────────────────────────────────────────────────


def test_a_refused_choice_keeps_the_form_open_and_says_why() -> None:
    async def scenario() -> None:
        app = _Host()
        async with app.run_test() as pilot:
            modal = _open(app)
            await pilot.pause()
            await pilot.press("enter")  # nothing typed
            await pilot.pause()
            assert app.results == []
            assert app.screen is modal
            assert str(modal.query_one("#endpoint-error").render()) == WHY

    _run(scenario)


def test_the_refusal_is_asked_about_the_choice_as_typed() -> None:
    async def scenario() -> None:
        asked: list[EndpointChoice] = []

        def refusal(choice: EndpointChoice) -> str | None:
            asked.append(choice)
            return None

        app = _Host()
        async with app.run_test() as pilot:
            _open(app, refusal=refusal)
            await pilot.pause()
            await _type(pilot, app, "#endpoint-url", URL)
            await _type(pilot, app, "#endpoint-header", "H: v")
            await pilot.press("enter")
            await pilot.pause()
            assert asked == [EndpointChoice(URL, "", "H: v")]

    _run(scenario)


def test_the_message_goes_away_once_the_choice_is_accepted() -> None:
    async def scenario() -> None:
        app = _Host()
        async with app.run_test() as pilot:
            modal = _open(app)
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            assert str(modal.query_one("#endpoint-error").render()) == WHY
            await _type(pilot, app, "#endpoint-url", URL)
            await pilot.press("enter")
            await pilot.pause()
            assert app.results == [EndpointChoice(URL, "", "")]

    _run(scenario)


# ── the port ─────────────────────────────────────────────────────────────────


def test_with_no_adapter_installed_nothing_is_recent_and_every_choice_is_refused() -> None:
    endpoints.install(None)
    none = endpoints.current()
    assert isinstance(none, NoEndpoints)
    assert none.recent() == []
    assert none.refusal(EndpointChoice(URL)) == endpoints.NOT_INSTALLED
    with pytest.raises(EndpointRefused, match="no endpoint adapter"):
        none.session(EndpointChoice(URL))


def test_an_installed_adapter_is_the_one_that_answers_and_none_goes_back_to_no_adapter() -> None:
    class Fake:
        def recent(self) -> list[str]:
            return [URL]

        def refusal(self, choice: EndpointChoice) -> str | None:
            return None

        def session(self, choice: EndpointChoice):  # type: ignore[no-untyped-def]
            raise AssertionError("not asked")

    fake = Fake()
    endpoints.install(fake)  # type: ignore[arg-type]
    try:
        assert endpoints.current() is fake
    finally:
        endpoints.install(None)
    assert isinstance(endpoints.current(), NoEndpoints)


def test_a_choice_is_the_address_and_an_optional_graph_and_header() -> None:
    choice = EndpointChoice(URL)
    assert (choice.url, choice.graph, choice.header) == (URL, "", "")
    assert EndpointChoice(URL, "g", "h") != choice
