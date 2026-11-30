"""BDD step definitions for tests/features/tui/new_entity_placement.feature."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from textual.widgets import Button

from ster import store
from ster.core.commands import OwlCreateClass
from ster.tui.app import OntologyApp
from ster.tui.choice_modal import ChoiceModal

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

scenarios("../../features/tui/new_entity_placement.feature")

_ASKED, _FOLDER, _OTHER, _UNLOCKED = (
    "asked",
    "folder",
    "other",
    "unlocked",
)  # what a scenario records
NEW = "Nut"
OWL = """\
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix ex: <https://example.org/{ns}#> .
<https://example.org/{ns}#> a owl:Ontology .
ex:Existing a owl:Class ; rdfs:label "Existing"@en .
"""


@pytest.fixture
def ctx(tmp_path: Path) -> dict:
    return {_FOLDER: tmp_path, _UNLOCKED: []}


@given(  # noqa: V103  # pytest-bdd reads it
    parsers.parse(
        '"{main}" in the namespace "{main_ns}" and "{other}" in the namespace "{other_ns}", each holding one class'
    )
)
def given_files(ctx, main, main_ns, other, other_ns):
    for name, ns in ((main, main_ns), (other, other_ns)):
        (ctx[_FOLDER] / name).write_text(OWL.format(ns=ns), encoding="utf-8")
    ctx["main"], ctx[_OTHER] = ctx[_FOLDER] / main, ctx[_FOLDER] / other


@given(parsers.parse('"{name}" may be edited too'))  # noqa: V103  # pytest-bdd reads it
def given_unlocked(ctx, name):
    ctx[_UNLOCKED] = [ctx[_FOLDER] / name]


async def _settle(pilot, predicate, tries: int = 200) -> None:  # noqa: ANN001
    """Wait until *predicate* holds, and no longer than *tries* short pauses."""
    for _ in range(tries):
        if predicate():
            return
        await pilot.pause(0.05)


_DISMISS = "<dismiss>"  # stands for leaving the question with Escape


def _create(ctx, ns: str, chosen: str | None) -> None:
    """Create a class in *ns* in an app on the two files; answer the question with *chosen* when it is asked."""
    main, other, unlocked = ctx["main"], ctx[_OTHER], ctx[_UNLOCKED]
    app = OntologyApp(
        store.load(main, context=[other], unlock=unlocked),
        source=main.name,
        path=main,
        context=[other],
    )
    app._unlocked_files = unlocked
    uri = f"https://example.org/{ns}#{NEW}"

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app._apply_command(OwlCreateClass(main, uri, None, (("en", NEW),)), select=uri)
            if chosen is not None:  # a question is expected: wait for it, not for a number of turns
                await _settle(
                    pilot,
                    lambda: isinstance(app.screen, ChoiceModal) and bool(app.screen.query(Button)),
                )
            await pilot.pause()
            ctx[_ASKED] = isinstance(app.screen, ChoiceModal)
            if ctx[_ASKED] and chosen == _DISMISS:
                await pilot.press("escape")
                await pilot.pause()
            elif ctx[_ASKED] and chosen is not None:
                offered = [str(o.id) for o in app.screen.query(Button)]
                index = [ctx["main"].name, ctx[_OTHER].name].index(chosen)
                app.screen.query_one(f"#opt-{index}", Button).press()
                assert f"opt-{index}" in offered
                await pilot.pause()
            await app.workers.wait_for_complete()
            ctx["told"] = [note.message for note in app._notifications]

    asyncio.run(scenario())


@when(parsers.parse('a class is created in the namespace "{ns}"'))  # noqa: V103  # pytest-bdd reads it
def when_created(ctx, ns):
    _create(ctx, ns, None)


@when(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('a class is created in the namespace "{ns}" and the person chooses "{name}"')
)
def when_created_and_chosen(ctx, ns, name):
    _create(ctx, ns, name)


@when(  # noqa: V103  # pytest-bdd reads it
    parsers.parse(
        'a class is created in the namespace "{ns}" and the person dismisses the question'
    )
)
def when_created_and_dismissed(ctx, ns):
    _create(ctx, ns, _DISMISS)


@then(parsers.parse('the person is told "{name}" keeps it'))  # noqa: V103  # pytest-bdd reads it
def then_told(ctx, name):
    assert f"{name} keeps this new entity." in ctx["told"]


def _saved_in(ctx) -> dict[str, bool]:
    return {
        path.name: NEW in path.read_text(encoding="utf-8") for path in (ctx["main"], ctx[_OTHER])
    }


@then(parsers.parse('it is saved in "{yes}" and not in "{no}"'))  # noqa: V103  # pytest-bdd reads it
def then_saved(ctx, yes, no):
    assert _saved_in(ctx) == {yes: True, no: False}


@then("the person was not asked where to save it")  # noqa: V103  # pytest-bdd reads it
def then_not_asked(ctx):
    assert ctx[_ASKED] is False


@then("the person was asked where to save it")  # noqa: V103  # pytest-bdd reads it
def then_asked(ctx):
    assert ctx[_ASKED] is True
