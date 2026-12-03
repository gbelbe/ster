"""File ▸ Open endpoint…: the running session switches to an endpoint, read-only, and can switch back to a file."""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

import pytest
from textual.widgets import Input

from ster import graph_origin, store
from ster.model import Taxonomy
from ster.tui import endpoints
from ster.tui.app import OntologyApp
from ster.tui.endpoint_modal import EndpointModal
from ster.tui.endpoints import EndpointChoice, EndpointRefused
from ster.tui.open_choice import OpenChoice
from ster.tui.open_files_modal import OpenFilesModal

from .test_tui_data import DEMO

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

URL = "https://a.example/sparql"
OTHER = "https://b.example/sparql"
ENDPOINT_TTL = """\
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix ex: <https://remote.example/> .
ex:scheme a skos:ConceptScheme ; skos:prefLabel "Remote"@en .
ex:remote a skos:Concept ; skos:inScheme ex:scheme ; skos:prefLabel "Remote concept"@en .
"""
REMOTE = "https://remote.example/remote"


class _Endpoints:
    """An endpoint adapter that records what was asked and answers with a small model, or fails."""

    def __init__(
        self, taxonomy: Taxonomy, recent: tuple[str, ...] = (), *, refuse: str | None = None
    ) -> None:
        self._taxonomy = taxonomy
        self._recent = list(recent)
        self._refuse = refuse
        self.sessions: list[EndpointChoice] = []
        self.events: list[str] = []
        self.fail: Exception | None = None

    def recent(self) -> list[str]:
        return self._recent

    def refusal(self, choice: EndpointChoice) -> str | None:
        return None  # the form lets everything through; session() may still refuse

    def session(self, choice: EndpointChoice):  # type: ignore[no-untyped-def]
        self.sessions.append(choice)
        if self._refuse:
            raise EndpointRefused(self._refuse)
        return self._load, choice.url

    def _load(self, progress):  # type: ignore[no-untyped-def]
        self.events.append("load")
        if self.fail is not None:
            raise self.fail
        return self._taxonomy, None


@pytest.fixture
def remote(tmp_path: Path) -> Taxonomy:
    source = tmp_path / "remote.ttl"
    source.write_text(ENDPOINT_TTL, encoding="utf-8")
    return store.load(source)


@pytest.fixture
def adapter(remote: Taxonomy):  # type: ignore[no-untyped-def]
    fake = _Endpoints(remote, recent=(URL, OTHER))
    endpoints.install(fake)  # type: ignore[arg-type]
    yield fake
    endpoints.install(None)
    graph_origin.set_origin(None)


@pytest.fixture
def opened(tmp_path: Path) -> Path:
    path = tmp_path / "gear.ttl"
    shutil.copy(DEMO, path)
    return path


def _run(scenario) -> None:  # type: ignore[no-untyped-def]
    asyncio.run(scenario())


def _told(app: OntologyApp) -> list[str]:
    return [note.message for note in app._notifications]


async def _ask(app: OntologyApp, pilot, settle, url: str = URL, graph: str = "") -> None:  # type: ignore[no-untyped-def]
    """Open the form and submit *url* (and *graph*)."""
    app.action_open_endpoint()
    assert await settle(pilot, lambda: _form_is_up(app))
    app.screen.query_one("#endpoint-url", Input).value = url
    app.screen.query_one("#endpoint-graph", Input).value = graph
    await pilot.press("enter")


def _form_is_up(app: OntologyApp) -> bool:
    """The form is the screen and its fields are mounted (the screen is active before its children are)."""
    return isinstance(app.screen, EndpointModal) and bool(app.screen.query("#endpoint-header"))


def _on_the_endpoint(app: OntologyApp) -> bool:
    return app._loader is not None and REMOTE in app.tax.concepts


# ── the form ─────────────────────────────────────────────────────────────────


def test_the_action_opens_the_form_with_the_recent_endpoints(opened: Path, adapter, settle) -> None:
    async def scenario() -> None:
        app = OntologyApp(store.load(opened), source="gear.ttl", path=opened)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app.action_open_endpoint()
            assert await settle(pilot, lambda: _form_is_up(app))
            recent = app.screen.query_one("#endpoint-recent")
            assert [
                str(recent.get_option_at_index(i).prompt) for i in range(recent.option_count)
            ] == [URL, OTHER]

    _run(scenario)


def test_cancelling_the_form_changes_nothing_and_asks_nothing(
    opened: Path, adapter, settle
) -> None:
    async def scenario() -> None:
        taxonomy = store.load(opened)
        app = OntologyApp(taxonomy, source="gear.ttl", path=opened)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app.action_open_endpoint()
            assert await settle(pilot, lambda: _form_is_up(app))
            await pilot.press("escape")
            await pilot.pause()
            assert not isinstance(app.screen, EndpointModal)
            assert (app.tax, app._path, app._loader) == (taxonomy, opened, None)
            assert adapter.sessions == []

    _run(scenario)


# ── opening ──────────────────────────────────────────────────────────────────


def test_a_reachable_endpoint_replaces_the_open_file_with_a_read_only_session(
    opened: Path, adapter, remote, settle
) -> None:
    async def scenario() -> None:
        app = OntologyApp(store.load(opened), source="gear.ttl", path=opened)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await _ask(app, pilot, settle, URL, "https://a.example/g1")
            assert await settle(pilot, lambda: _on_the_endpoint(app))
            assert app.tax is remote
            assert (app._path, app._context_files, app._service) == (None, None, None)
            assert app._unlocked_files == []
            assert app.source == URL
            assert adapter.sessions == [EndpointChoice(URL, "https://a.example/g1", "")]
            assert any(f"Opened {URL}" in told for told in _told(app))

    _run(scenario)


def test_the_pending_edit_is_saved_before_the_endpoint_is_read(
    opened: Path, adapter, settle
) -> None:
    async def scenario() -> None:
        app = OntologyApp(store.load(opened), source="gear.ttl", path=opened)
        original = app._flush_save
        app._flush_save = lambda: (adapter.events.append("flush"), original())[1]  # type: ignore[method-assign]
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await _ask(app, pilot, settle)
            assert await settle(pilot, lambda: _on_the_endpoint(app))
            assert adapter.events.index("flush") < adapter.events.index("load")

    _run(scenario)


def test_an_endpoint_that_cannot_be_read_says_why_and_keeps_the_open_file(
    opened: Path, adapter, settle
) -> None:
    async def scenario() -> None:
        taxonomy = store.load(opened)
        adapter.fail = RuntimeError("boom")
        app = OntologyApp(taxonomy, source="gear.ttl", path=opened)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await _ask(app, pilot, settle)
            assert await settle(pilot, lambda: any("Could not open" in t for t in _told(app)))
            assert f"Could not open {URL}: boom" in _told(app)
            assert (app.tax, app._path, app._loader, app.source) == (
                taxonomy,
                opened,
                None,
                "gear.ttl",
            )

    _run(scenario)


def test_a_choice_refused_when_the_session_is_asked_for_is_told_as_it_is_worded(
    opened: Path, remote, settle
) -> None:
    async def scenario() -> None:
        endpoints.install(_Endpoints(remote, refuse="The endpoint URL is not valid."))  # type: ignore[arg-type]
        try:
            taxonomy = store.load(opened)
            app = OntologyApp(taxonomy, source="gear.ttl", path=opened)
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                await _ask(app, pilot, settle)
                assert await settle(pilot, lambda: "The endpoint URL is not valid." in _told(app))
                assert (app.tax, app._path, app._loader) == (taxonomy, opened, None)
        finally:
            endpoints.install(None)

    _run(scenario)


def test_opening_another_endpoint_replaces_the_one_read(opened: Path, adapter, settle) -> None:
    async def scenario() -> None:
        app = OntologyApp(store.load(opened), source="gear.ttl", path=opened)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await _ask(app, pilot, settle, URL)
            assert await settle(pilot, lambda: _on_the_endpoint(app))
            first = app._loader
            await _ask(app, pilot, settle, OTHER)
            assert await settle(pilot, lambda: app.source == OTHER)
            assert app._loader is not first
            assert [c.url for c in adapter.sessions] == [URL, OTHER]

    _run(scenario)


# ── back to a file ───────────────────────────────────────────────────────────


def test_open_file_works_again_from_an_endpoint_session(
    opened: Path, adapter, settle, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(
        opened.parent
    )  # the chooser starts in the working folder: not the whole checkout

    async def scenario() -> None:
        app = OntologyApp(store.load(opened), source="gear.ttl", path=opened)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await _ask(app, pilot, settle)
            assert await settle(pilot, lambda: _on_the_endpoint(app))
            app.action_open_files()
            assert await settle(
                pilot,
                lambda: (
                    isinstance(app.screen, OpenFilesModal) and bool(app.screen.query("#of-tree"))
                ),
            )
            assert not any("no file to open" in t for t in _told(app))

    _run(scenario)


def test_a_file_chosen_from_an_endpoint_session_leaves_the_endpoint_behind(
    opened: Path, adapter, settle
) -> None:
    async def scenario() -> None:
        app = OntologyApp(store.load(opened), source="gear.ttl", path=opened)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await _ask(app, pilot, settle)
            assert await settle(pilot, lambda: _on_the_endpoint(app))
            app._on_files_chosen(OpenChoice(opened))
            assert await settle(pilot, lambda: app._path == opened and app._loader is None)
            assert REMOTE not in app.tax.concepts
            assert graph_origin.current() is None
            assert app._service is not None

    _run(scenario)
