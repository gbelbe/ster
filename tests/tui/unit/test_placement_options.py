"""The question "Save it to…" names each candidate file so that two files of one name can be told apart."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from textual.widgets import Button

from ster import store
from ster.session_files import SessionFiles
from ster.tui.app import OntologyApp
from ster.tui.choice_modal import ChoiceModal

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

_OWL = (
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    "@prefix ex: <https://example.org/{ns}#> .\n"
    "<https://example.org/{ns}#> a owl:Ontology .\n"
    "ex:Existing a owl:Class .\n"  # a file with nothing in it is reported as unreadable instead
)


def _labels_asked(tmp_path: Path, others: list[str]) -> list[str]:
    """Open ``a.ttl`` beside *others* and ask where a new entity goes; the buttons' labels."""
    main = tmp_path / "a.ttl"
    main.write_text(_OWL.format(ns="a"), encoding="utf-8")
    context = []
    for index, name in enumerate(others):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_OWL.format(ns=f"o{index}"), encoding="utf-8")
        context.append(path)
    app = OntologyApp(store.load(main, context=context), source="a.ttl", path=main, context=context)
    files = SessionFiles(main, tuple(context), tuple(context))

    async def scenario() -> list[str]:
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app._ask_where("https://example.org/x#New", (main, *context), files)
            for _ in range(200):  # until the question is on screen, not for a number of turns
                if isinstance(app.screen, ChoiceModal) and app.screen.query(Button):
                    break
                await pilot.pause(0.05)
            assert isinstance(app.screen, ChoiceModal)
            return [str(button.label) for button in app.screen.query(Button)]

    return asyncio.run(scenario())


def test_candidates_are_named_by_their_path_from_the_first_file(tmp_path) -> None:
    assert _labels_asked(tmp_path, ["sub/a.ttl", "b.ttl"]) == ["a.ttl", "sub/a.ttl", "b.ttl"]


def test_leaving_the_question_unanswered_says_where_the_entity_stays(tmp_path) -> None:
    main = tmp_path / "a.ttl"
    other = tmp_path / "b.ttl"
    for path, ns in ((main, "a"), (other, "b")):
        path.write_text(_OWL.format(ns=ns), encoding="utf-8")
    app = OntologyApp(store.load(main, context=[other]), source="a.ttl", path=main, context=[other])
    files = SessionFiles(main, (other,), (other,))
    told: list[tuple[str, str | None]] = []
    app.notify = lambda message, **kw: told.append((message, kw.get("title")))  # type: ignore[method-assign]

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app._last_edited_file = other
            app._ask_where("https://example.org/x#New", (main, other), files)
            for _ in range(200):
                if isinstance(app.screen, ChoiceModal) and app.screen.query(Button):
                    break
                await pilot.pause(0.05)
            app.screen.dismiss(None)
            await pilot.pause()

    asyncio.run(scenario())
    assert told == [("a.ttl keeps this new entity.", "Files")]
    assert app._last_edited_file == main
