"""BDD step definitions for tests/features/tui/file_changed_elsewhere.feature."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import server_settings, store
from ster.core.commands.skos import SkosSetLabel
from ster.tui import viewer_server
from ster.tui.app import OntologyApp, _file_watch

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it

scenarios("../../features/tui/file_changed_elsewhere.feature")

HEAD = (
    "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n@prefix ex: <http://ex.org/> .\n"
    "ex:Scheme a skos:ConceptScheme ; skos:hasTopConcept ex:Dog .\n"
)
DOG = 'ex:Dog a skos:Concept ; skos:inScheme ex:Scheme ; skos:topConceptOf ex:Scheme ; skos:prefLabel "Dog"@en .\n'
ISSUE = {"severity": "error", "check_id": "invalid-iri", "message": "broken", "subject": "ex:Dog"}
EVERY_S = 0.05  # how often the app looks at its files in these scenarios


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    from ster.nav import prefs

    monkeypatch.setattr(prefs, "_prefs_path", lambda: tmp_path / "prefs.json")
    monkeypatch.setattr(prefs, "_lang_prefs_path", lambda: tmp_path / "lang.json")
    monkeypatch.setattr(prefs, "_configured_langs_path", lambda: tmp_path / "clangs.json")
    monkeypatch.setattr(server_settings, "_SERVER_CONFIG_FILE", tmp_path / "server_config.json")
    monkeypatch.setattr(server_settings, "_TOKEN_FILE", tmp_path / "api_token")
    monkeypatch.setattr(_file_watch, "_WATCH_EVERY_S", EVERY_S)
    # The check is stood in for: it finds one error per BROKEN in the file the app was last given.
    monkeypatch.setattr(OntologyApp, "_ontology_lint", lambda self: ({}, []))
    monkeypatch.setattr(
        OntologyApp,
        "_blocking_errors",
        lambda self: [dict(ISSUE)] * self._path.read_text(encoding="utf-8").count("BROKEN"),
    )
    return {"dir": tmp_path, "notes": []}


@given('an ontology file with the concept "Dog"')  # noqa: V103  # pytest-bdd step, collected by decorator
def the_file(ctx) -> None:
    ctx["path"] = ctx["dir"] / "onto.ttl"
    ctx["path"].write_text(HEAD + DOG, encoding="utf-8")


class _WebViews:
    """The server behind the graph, map and timeline pages, as far as the app knows it: it remembers each push."""

    def __init__(self) -> None:
        self.pushed: list[tuple[object, tuple[str, ...]]] = []

    def push_taxonomy(self, taxonomy, changed=()) -> None:
        self.pushed.append((taxonomy, tuple(changed)))


@given("the graph, map and timeline pages are open")  # noqa: V103  # pytest-bdd step, collected by decorator
def pages_open(ctx, request) -> None:
    ctx["views"] = _WebViews()
    viewer_server.install(ctx["views"])  # type: ignore[arg-type]  # a stand-in with the one call the app makes
    request.addfinalizer(lambda: viewer_server.install(None))


@given("ster is open on it")  # noqa: V103  # pytest-bdd step, collected by decorator
def open_on_it(ctx) -> None:
    ctx["app"] = OntologyApp(store.load(ctx["path"]), source="onto.ttl", path=ctx["path"])


def _session(ctx, settle, act: Callable, done: Callable) -> None:
    """Open ster, let *act* change things, wait until *done* is true of the app, keep what it showed."""
    app = ctx["app"]
    real_notify = app.notify
    app.notify = lambda message, **kw: (ctx["notes"].append(message), real_notify(message, **kw))[1]

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            assert await settle(pilot, lambda: app._stamps is not None)
            act(app)
            ctx["finished"] = await settle(pilot, lambda: done(app, ctx["notes"]))
            await asyncio.sleep(10 * EVERY_S)  # long enough for a wrong announcement to appear
            ctx["concepts"] = set(app.tax.concepts)

    asyncio.run(scenario())


def _announced(app, notes) -> bool:
    return any("Change on" in n for n in notes)


@when(parsers.parse('another program adds the concept "{name}" to the file'))  # noqa: V103  # pytest-bdd step, collected by decorator
def another_adds(ctx, settle, name: str) -> None:
    extra = f'ex:{name} a skos:Concept ; skos:inScheme ex:Scheme ; skos:prefLabel "{name}"@en .\n'
    _session(
        ctx,
        settle,
        lambda app: ctx["path"].write_text(HEAD + DOG + extra, encoding="utf-8"),
        _announced,
    )


@when("another program adds two broken links to the file")  # noqa: V103  # pytest-bdd step, collected by decorator
def another_breaks(ctx, settle) -> None:
    text = HEAD + DOG + "# BROKEN one\n# BROKEN two\n"
    _session(ctx, settle, lambda app: ctx["path"].write_text(text, encoding="utf-8"), _announced)


@when("another program saves the file with a syntax error")  # noqa: V103  # pytest-bdd step, collected by decorator
def another_breaks_syntax(ctx, settle) -> None:
    text = HEAD + DOG + 'ex:Cat a skos:Concept ; skos:prefLabel "Cat"@en\n'
    _session(ctx, settle, lambda app: ctx["path"].write_text(text, encoding="utf-8"), _announced)


@when('I change the label of "Dog" in ster')  # noqa: V103  # pytest-bdd step, collected by decorator
def own_edit(ctx, settle) -> None:
    def edit(app) -> None:
        app._apply_command(SkosSetLabel(ctx["path"], "http://ex.org/Dog", "en", "Hound"))

    _session(
        ctx, settle, edit, lambda app, notes: "Hound" in ctx["path"].read_text(encoding="utf-8")
    )


@then(parsers.parse('ster shows the concept "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def shows(ctx, name: str) -> None:
    assert f"http://ex.org/{name}" in ctx["concepts"]


@then(parsers.parse('ster says "{words}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def says(ctx, words: str) -> None:
    assert any(words in note for note in ctx["notes"]), ctx["notes"]


@then(parsers.parse('ster still shows the concept "{kept}" and not "{absent}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def still_shows(ctx, kept: str, absent: str) -> None:
    assert f"http://ex.org/{kept}" in ctx["concepts"]
    assert f"http://ex.org/{absent}" not in ctx["concepts"]


@then("ster says nothing about a change on the file")  # noqa: V103  # pytest-bdd step, collected by decorator
def says_nothing(ctx) -> None:
    assert not [n for n in ctx["notes"] if "Change on" in n], ctx["notes"]


@then(parsers.parse('the web views are given a model with the concept "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def views_have_model(ctx, name: str) -> None:
    ((model, _),) = ctx["views"].pushed
    assert f"http://ex.org/{name}" in model.concepts


@then(parsers.parse('the web views are told that "{file}" changed'))  # noqa: V103  # pytest-bdd step, collected by decorator
def views_told(ctx, file: str) -> None:
    assert [changed for _, changed in ctx["views"].pushed] == [(file,)]


@then("the web views are given nothing")  # noqa: V103  # pytest-bdd step, collected by decorator
def views_given_nothing(ctx) -> None:
    assert ctx["views"].pushed == []


@then("the web views are told of no changed file")  # noqa: V103  # pytest-bdd step, collected by decorator
def views_told_nothing(ctx) -> None:
    assert [changed for _, changed in ctx["views"].pushed if changed] == []
