"""BDD step definitions for tests/features/tui/open_endpoint.feature."""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from textual.widgets import Input

from ster import endpoint_sessions, graph_origin, store
from ster import sparql_endpoint as ep
from ster.nav.actions import Menu, menu_entries
from ster.tui import endpoints
from ster.tui.app import OntologyApp
from ster.tui.endpoint_modal import EndpointModal
from ster.tui.endpoints import EndpointChoice
from ster.tui.open_files_modal import OpenFilesModal

from ..unit.test_tui_data import DEMO

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it

scenarios("../../features/tui/open_endpoint.feature")

REMOTE_TTL = """\
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix ex: <https://remote.example/> .
ex:scheme a skos:ConceptScheme ; skos:prefLabel "Remote"@en .
ex:remote a skos:Concept ; skos:inScheme ex:scheme ; skos:prefLabel "Remote concept"@en .
"""
REMOTE = "https://remote.example/remote"


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A file to open, the real endpoint adapter with its network loader replaced, and what was asked of it."""
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")
    path = tmp_path / "gear.ttl"
    shutil.copy(DEMO, path)
    remote = tmp_path / "remote.ttl"
    remote.write_text(REMOTE_TTL, encoding="utf-8")
    state: dict[str, Any] = {
        "path": path,
        "remote": store.load(remote),
        "answers": {},
        "sources": [],
        "loaded": [],
        "reading": None,
        "app": None,
        "told": [],
        "form": {},
    }

    def loader_for(source: ep.EndpointSource):  # type: ignore[no-untyped-def]
        state["sources"].append(source)

        def load(progress):  # type: ignore[no-untyped-def]
            state["loaded"].append(source.url)
            answer = state["answers"][source.url]
            if isinstance(answer, Exception):
                raise answer
            return answer, None

        return load

    monkeypatch.setattr(endpoint_sessions, "loader_for", loader_for)
    endpoints.install(endpoint_sessions.SparqlEndpointSessions())
    yield state
    endpoints.install(None)
    graph_origin.set_origin(None)


def _form_is_up(app: OntologyApp) -> bool:
    return isinstance(app.screen, EndpointModal) and bool(app.screen.query("#endpoint-header"))


def _drive(ctx: dict[str, Any], settle: Any, act: Any) -> None:
    """Run the app on the scenario's start (a file, or an endpoint), do *act* with it, and note what ster said."""

    async def scenario() -> None:
        reading = ctx["reading"]
        if reading is None:
            app = OntologyApp(store.load(ctx["path"]), source="gear.ttl", path=ctx["path"])
        else:
            app = OntologyApp(
                None,
                source=reading,
                progressive_startup=True,
                loader=lambda progress: (ctx["remote"], None),
            )
        ctx["app"] = app
        async with app.run_test(size=(120, 40)) as pilot:
            if reading is not None:
                assert await settle(pilot, lambda: app._loaded_successfully and not app._loading)
            await pilot.pause()
            ctx["before"] = {"tax": app.tax, "path": app._path}
            await act(app, pilot)
            ctx["told"] = [note.message for note in app._notifications]
            ctx["after"] = {
                "tax": app.tax,
                "path": app._path,
                "loader": app._loader,
                "service": app._service,
                "open_chooser": isinstance(app.screen, OpenFilesModal),
                "form_open": isinstance(app.screen, EndpointModal),
            }
            ctx["form"]["error"] = (
                str(app.screen.query_one("#endpoint-error").render())
                if isinstance(app.screen, EndpointModal)
                else ""
            )

    asyncio.run(scenario())


# ── Given ────────────────────────────────────────────────────────────────────


@given("ster has a file open")  # noqa: V103  # pytest-bdd step, collected by decorator
def file_open(ctx: dict[str, Any]) -> None:
    ctx["reading"] = None


@given(parsers.parse('ster is reading the endpoint "{url}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def reading_endpoint(ctx: dict[str, Any], url: str) -> None:
    ctx["reading"] = url


@given(parsers.parse('the endpoints used before are "{first}" and "{second}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def endpoints_used_before(ctx: dict[str, Any], first: str, second: str) -> None:
    ep.remember_endpoint(second)
    ep.remember_endpoint(first)  # the newest comes first


@given(parsers.parse('the endpoint "{url}" answers with one concept'))  # noqa: V103  # pytest-bdd step, collected by decorator
def endpoint_answers(ctx: dict[str, Any], url: str) -> None:
    ctx["answers"][url] = ctx["remote"]


@given(parsers.parse('the endpoint "{url}" cannot be reached'))  # noqa: V103  # pytest-bdd step, collected by decorator
def endpoint_down(ctx: dict[str, Any], url: str) -> None:
    ctx["answers"][url] = ep.EndpointUnreachable("the host did not answer")


# ── When ─────────────────────────────────────────────────────────────────────


@when(parsers.parse('"Open endpoint…" is chosen'))  # noqa: V103  # pytest-bdd step, collected by decorator
def choose_open_endpoint(ctx: dict[str, Any], settle: Any) -> None:
    async def act(app: OntologyApp, pilot: Any) -> None:
        await app.run_action("open_endpoint")
        assert await settle(pilot, lambda: _form_is_up(app))
        recent = app.screen.query("#endpoint-recent")
        ctx["form"]["recent"] = (
            [
                str(o.prompt)
                for o in (r.get_option_at_index(i) for r in recent for i in range(r.option_count))
            ]
            if recent
            else []
        )
        ctx["form"]["focused_url"] = app.focused is app.screen.query_one("#endpoint-url", Input)

    _drive(ctx, settle, act)


@when(parsers.parse('"Open file…" is chosen'))  # noqa: V103  # pytest-bdd step, collected by decorator
def choose_open_file(ctx: dict[str, Any], settle: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(
        ctx["path"].parent
    )  # the chooser starts in the working folder: not the whole checkout

    async def act(app: OntologyApp, pilot: Any) -> None:
        await app.run_action("open_files")
        assert await settle(
            pilot,
            lambda: isinstance(app.screen, OpenFilesModal) and bool(app.screen.query("#of-tree")),
        )

    _drive(ctx, settle, act)


@when("the endpoint form is cancelled")  # noqa: V103  # pytest-bdd step, collected by decorator
def cancel_form(ctx: dict[str, Any], settle: Any) -> None:
    async def act(app: OntologyApp, pilot: Any) -> None:
        await app.run_action("open_endpoint")
        assert await settle(pilot, lambda: _form_is_up(app))
        await pilot.press("escape")
        await pilot.pause()

    _drive(ctx, settle, act)


async def _submit(app: OntologyApp, pilot: Any, settle: Any, choice: EndpointChoice) -> None:
    await app.run_action("open_endpoint")
    assert await settle(pilot, lambda: _form_is_up(app))
    app.screen.query_one("#endpoint-url", Input).value = choice.url
    app.screen.query_one("#endpoint-graph", Input).value = choice.graph
    app.screen.query_one("#endpoint-header", Input).value = choice.header
    await pilot.press("enter")
    await pilot.pause()


def _open(ctx: dict[str, Any], settle: Any, choice: EndpointChoice) -> None:
    async def act(app: OntologyApp, pilot: Any) -> None:
        await _submit(app, pilot, settle, choice)
        if not isinstance(
            app.screen, EndpointModal
        ):  # the form let it through: wait for the outcome
            # The outcome is what the person is told, which comes when the read ends on its worker thread: the loader is
            # set earlier, and a check made right then found no notice yet whenever the machine was busy.
            await settle(
                pilot,
                lambda: any(
                    n.message.startswith(("Opened ", "Could not")) for n in app._notifications
                ),
            )

    _drive(ctx, settle, act)


@when(parsers.parse('an endpoint is opened at "{url}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def open_at(ctx: dict[str, Any], settle: Any, url: str) -> None:
    _open(ctx, settle, EndpointChoice(url))


@when(parsers.parse('an endpoint is opened at "{url}" for the graph "{graph}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def open_at_graph(ctx: dict[str, Any], settle: Any, url: str, graph: str) -> None:
    _open(ctx, settle, EndpointChoice(url, graph))


@when(parsers.parse('an endpoint is opened at "{url}" with the header "{header}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def open_at_header(ctx: dict[str, Any], settle: Any, url: str, header: str) -> None:
    _open(ctx, settle, EndpointChoice(url, header=header))


# ── Then ─────────────────────────────────────────────────────────────────────


@then(parsers.parse('the File menu lists "{second}" right after "{first}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def menu_lists(second: str, first: str) -> None:
    labels = [spec.label for spec in menu_entries(Menu.FILE)]
    assert labels.index(second) == labels.index(first) + 1


@then("ster asks for the address of an endpoint")  # noqa: V103  # pytest-bdd step, collected by decorator
def asks_for_address(ctx: dict[str, Any]) -> None:
    assert ctx["after"]["form_open"] is True
    assert ctx["form"]["focused_url"] is True


@then("the recent endpoints are listed")  # noqa: V103  # pytest-bdd step, collected by decorator
def recent_listed(ctx: dict[str, Any]) -> None:
    assert ctx["form"]["recent"] == ["https://a.example/sparql", "https://b.example/sparql"]


@then("ster shows the concept of the endpoint")  # noqa: V103  # pytest-bdd step, collected by decorator
def shows_concept(ctx: dict[str, Any]) -> None:
    assert ctx["after"]["tax"] is ctx["remote"]
    assert REMOTE in ctx["after"]["tax"].concepts


@then("ster no longer has a file open")  # noqa: V103  # pytest-bdd step, collected by decorator
def no_file(ctx: dict[str, Any]) -> None:
    assert ctx["after"]["path"] is None


@then("the session is read-only")  # noqa: V103  # pytest-bdd step, collected by decorator
def read_only(ctx: dict[str, Any]) -> None:
    assert ctx["after"]["service"] is None
    assert ctx["after"]["loader"] is not None


@then(parsers.parse('ster says "{text}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def says(ctx: dict[str, Any], text: str) -> None:
    assert any(text in note for note in ctx["told"]), ctx["told"]


@then(parsers.parse('the endpoint was asked for the graph "{graph}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def asked_for_graph(ctx: dict[str, Any], graph: str) -> None:
    assert [source.graph for source in ctx["sources"]] == [graph]


@then("the form says why, and stays open")  # noqa: V103  # pytest-bdd step, collected by decorator
def form_says_why(ctx: dict[str, Any]) -> None:
    assert ctx["after"]["form_open"] is True
    assert ctx["form"]["error"] != ""


@then("no request was made")  # noqa: V103  # pytest-bdd step, collected by decorator
def no_request(ctx: dict[str, Any]) -> None:
    assert ctx["sources"] == []
    assert ctx["loaded"] == []


@then("the file is still open")  # noqa: V103  # pytest-bdd step, collected by decorator
def file_still_open(ctx: dict[str, Any]) -> None:
    assert ctx["after"]["path"] == ctx["path"]
    assert ctx["after"]["tax"] is ctx["before"]["tax"]
    assert ctx["after"]["loader"] is None


@then("ster asks which file to open")  # noqa: V103  # pytest-bdd step, collected by decorator
def asks_which_file(ctx: dict[str, Any]) -> None:
    assert ctx["after"]["open_chooser"] is True
    assert not any("no file to open" in note for note in ctx["told"])
