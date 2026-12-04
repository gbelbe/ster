"""The app asks which file to open when it has none, and again whenever ``o`` is pressed.

One rule for every way of starting ster: no file, no model and no endpoint means the chooser opens.
"""

from __future__ import annotations

import asyncio
import shutil
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from textual.widgets import Button, DirectoryTree, SelectionList, Static

from ster.model import RDFClass, Taxonomy
from ster.tui.app import OntologyApp
from ster.tui.open_choice import OpenChoice
from ster.tui.open_files_modal import OpenFilesModal

from .test_tui_data import DEMO

PARTS = """\
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
<https://example.org/parts> a owl:Ontology .
<https://example.org/parts#Gear> a owl:Class ; rdfs:label "Gear"@en .
"""

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    shutil.copy(DEMO, tmp_path / "gear.ttl")
    (tmp_path / "parts.ttl").write_text(PARTS, encoding="utf-8")
    return tmp_path


def _run(coro_factory) -> None:  # noqa: ANN001
    asyncio.run(coro_factory())


def _chooser_is_open(app: OntologyApp) -> bool:
    return isinstance(app.screen, OpenFilesModal)


async def _pick(app: OntologyApp, pilot, main: Path, *context: Path) -> None:  # noqa: ANN001
    """Choose *main* to edit and, when the chooser asks about the others, tick *context* and open."""
    tree = app.screen.query_one("#of-tree", DirectoryTree)
    app.screen.post_message(DirectoryTree.FileSelected(tree.root, main))
    await pilot.pause()
    if _chooser_is_open(app):
        choices = app.screen.query_one("#of-context-list", SelectionList)
        for path in context:
            choices.select(path)
        await pilot.pause()
        app.screen.query_one("#of-context-open", Button).press()
    await pilot.pause()


def _endpoint_loader(_progress):  # noqa: ANN001, ANN202
    # An endpoint that holds something. A model with nothing in it makes ster show its "unreadable" window after the
    # first paint, which covered the chooser whenever the test opened it before that paint (flaky under load).
    taxonomy = Taxonomy()
    taxonomy.owl_classes["http://ex.org/Thing"] = RDFClass(uri="http://ex.org/Thing")
    return taxonomy, None


@asynccontextmanager
async def _app_that_opened(folder: Path, settle, *names: str):  # noqa: ANN001, ANN202
    """An app that started with nothing to open, where the person picked *names* in the chooser."""
    app = OntologyApp(None, progressive_startup=True)
    async with app.run_test() as pilot:
        assert await settle(pilot, lambda: _chooser_is_open(app))
        await _pick(app, pilot, *(folder / name for name in names))
        assert await settle(pilot, lambda: app._loaded_successfully and not app._loading)
        yield app


# ── when the chooser opens ───────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("kwargs", "needs_file"),
    [
        ({}, True),  # nothing at all
        ({"path": DEMO}, False),  # a file
        ({"loader": _endpoint_loader}, False),  # an endpoint
        ({"taxonomy": Taxonomy()}, False),  # a model already in hand
    ],
)
def test_a_session_needs_a_file_only_when_it_has_no_file_no_model_and_no_endpoint(
    kwargs: dict, needs_file: bool
) -> None:
    # Not kwargs.pop: the dict is the parametrized value, shared by every run of this test in a process, and a
    # second run (the mutation tool runs each test twice) would find the model gone.
    taxonomy = kwargs.get("taxonomy")
    rest = {key: value for key, value in kwargs.items() if key != "taxonomy"}
    app = OntologyApp(taxonomy, progressive_startup=True, **rest)
    assert app._needs_file is needs_file
    assert app._loading_from_file is (taxonomy is None and not needs_file)


def test_with_nothing_to_open_the_chooser_opens_in_the_working_folder(
    folder: Path, monkeypatch: pytest.MonkeyPatch, settle
) -> None:
    monkeypatch.chdir(folder)

    async def scenario() -> None:
        app = OntologyApp(None, progressive_startup=True)
        async with app.run_test() as pilot:
            assert await settle(pilot, lambda: _chooser_is_open(app))
            assert str(app.screen.query_one("#of-folder", Static).render()) == str(folder)
            assert app._loaded_successfully is False

    _run(scenario)


def test_with_a_file_to_open_no_chooser_opens(settle) -> None:
    async def scenario() -> None:
        app = OntologyApp(None, source="demo", path=DEMO, progressive_startup=True)
        async with app.run_test() as pilot:
            assert await settle(pilot, lambda: app._loaded_successfully)
            assert not _chooser_is_open(app)

    _run(scenario)


# ── the first choice ─────────────────────────────────────────────────────────


def test_cancelling_the_first_chooser_leaves_the_app(
    folder: Path, monkeypatch: pytest.MonkeyPatch, settle
) -> None:
    monkeypatch.chdir(folder)

    async def scenario() -> None:
        app = OntologyApp(None, progressive_startup=True)
        async with app.run_test() as pilot:
            assert await settle(pilot, lambda: _chooser_is_open(app))
            await pilot.press("escape")
            assert await settle(pilot, lambda: not app.is_running)
            assert app._loaded_successfully is False

    _run(scenario)


def test_the_file_picked_first_is_read_as_if_it_had_been_given(
    folder: Path, monkeypatch: pytest.MonkeyPatch, settle
) -> None:
    monkeypatch.chdir(folder)

    async def scenario() -> None:
        async with _app_that_opened(folder, settle, "gear.ttl") as app:
            assert app._path == folder / "gear.ttl"
            assert app._context_files is None
            assert app.source == "gear.ttl"
            assert app._needs_file is False
            assert list(app.session_files().paths) == [folder / "gear.ttl"]

    _run(scenario)


def test_further_files_picked_are_read_beside_it_read_only(
    folder: Path, monkeypatch: pytest.MonkeyPatch, settle
) -> None:
    monkeypatch.chdir(folder)

    async def scenario() -> None:
        async with _app_that_opened(folder, settle, "parts.ttl", "gear.ttl") as app:
            assert app._path == folder / "parts.ttl"
            assert list(app.session_files().paths) == [folder / "parts.ttl", folder / "gear.ttl"]
            assert app._context_files == [folder / "gear.ttl"]
            assert app.configured_langs == [app.lang]
            assert app._loading_from_file is True

    _run(scenario)


# ── opening more while the app runs ──────────────────────────────────────────


@asynccontextmanager
async def _running_app_with_chooser(folder: Path, settle):  # noqa: ANN001, ANN202
    """An app running on gear.ttl with the chooser opened by ``o``."""
    app = OntologyApp(None, source="gear.ttl", path=folder / "gear.ttl", progressive_startup=True)
    async with app.run_test() as pilot:
        assert await settle(pilot, lambda: app._loaded_successfully and not app._loading)
        await pilot.press("o")
        assert await settle(pilot, lambda: _chooser_is_open(app))
        yield app, pilot


def test_o_opens_the_chooser_beside_the_open_file(folder: Path, settle) -> None:
    async def scenario() -> None:
        async with _running_app_with_chooser(folder, settle) as (app, _pilot):
            assert str(app.screen.query_one("#of-folder", Static).render()) == str(folder)

    _run(scenario)


def test_picking_other_files_replaces_the_open_ones(folder: Path, settle) -> None:
    async def scenario() -> None:
        async with _running_app_with_chooser(folder, settle) as (app, pilot):
            await _pick(app, pilot, folder / "parts.ttl")
            assert await settle(pilot, lambda: app._path == folder / "parts.ttl")
            assert list(app.session_files().paths) == [folder / "parts.ttl"]
            assert app._needs_file is False

    _run(scenario)


def test_cancelling_the_chooser_of_a_running_app_keeps_the_open_file(folder: Path, settle) -> None:
    async def scenario() -> None:
        async with _running_app_with_chooser(folder, settle) as (app, pilot):
            await pilot.press("escape")
            assert await settle(pilot, lambda: not _chooser_is_open(app))
            assert app.is_running
            assert app._path == folder / "gear.ttl"

    _run(scenario)


def test_an_endpoint_session_does_not_ask_which_file_to_open_on_its_own(settle) -> None:
    # It used to press "o" here, and passed because the window for an empty model hid the chooser: opening a file
    # from an endpoint session is allowed now (see the next test), so the rule left is that nothing asks unprompted.
    async def scenario() -> None:
        app = OntologyApp(
            None, source="http://x", loader=_endpoint_loader, progressive_startup=True
        )
        async with app.run_test() as pilot:
            assert await settle(pilot, lambda: app._loaded_successfully and not app._loading)
            await pilot.pause(0.5)  # long enough for a window that opens by itself to appear
            assert not _chooser_is_open(app)
            assert app._needs_file is False

    _run(scenario)


def test_moving_in_the_chooser_does_not_reach_the_ontology_handlers_regression(
    folder: Path, monkeypatch: pytest.MonkeyPatch, settle
) -> None:
    """Root cause: the app's tree handlers read every Tree message that bubbles up as one of its own
    ontology rows, so a folder or file highlighted in the chooser's tree crashed the app
    (``'DirEntry' object has no attribute 'startswith'``). The chooser now keeps those messages."""
    monkeypatch.chdir(folder)
    reached: list[object] = []

    async def scenario() -> None:
        app = OntologyApp(None, progressive_startup=True)
        monkeypatch.setattr(app, "on_tree_node_highlighted", reached.append, raising=False)
        async with app.run_test() as pilot:
            assert await settle(pilot, lambda: _chooser_is_open(app))
            await pilot.press("down", "down", "up")
            await pilot.pause()
            assert app.is_running
            assert _chooser_is_open(app)

    _run(scenario)
    assert reached == []


# ── the words and the arguments, pinned one by one (each is a mutant otherwise) ──────────────


def test_asking_and_then_loading_are_told_on_the_loading_screen(
    folder: Path, monkeypatch: pytest.MonkeyPatch, settle
) -> None:
    monkeypatch.chdir(folder)
    told: list[str] = []

    async def scenario() -> None:
        app = OntologyApp(None, progressive_startup=True)
        original = app._set_loading_message
        monkeypatch.setattr(app, "_set_loading_message", lambda m: (told.append(m), original(m))[1])
        async with app.run_test() as pilot:
            assert await settle(pilot, lambda: _chooser_is_open(app))
            await _pick(app, pilot, folder / "gear.ttl")
            assert await settle(pilot, lambda: app._loaded_successfully and not app._loading)

    _run(scenario)
    assert told[:2] == ["Choose a file to open.", "Loading gear.ttl..."]


def test_picking_while_running_reads_the_files_on_a_worker_that_replaces_the_last_one() -> None:
    app = OntologyApp(None, source="gear.ttl", path=DEMO, progressive_startup=True)
    calls: list[tuple[tuple, dict]] = []
    app.run_worker = lambda *a, **k: calls.append((a, k))  # type: ignore[method-assign]
    choice = OpenChoice(DEMO, (Path("other.ttl"),))

    app._replace_session(choice)

    ((args, kwargs),) = calls
    assert kwargs == {
        "thread": True,
        "exclusive": True,
        "group": "working-file-switch",
        "name": "ster-open-files",
    }
    (work,) = args
    assert work.func == app._open_worker
    assert work.args == (choice,)


def test_the_worker_names_the_first_file_in_what_it_says_when_done_and_when_it_fails() -> None:
    app = OntologyApp(None, source="gear.ttl", path=DEMO, progressive_startup=True)
    told: list[dict] = []
    app._change_session = lambda work, **words: told.append(words)  # type: ignore[method-assign]

    app._open_worker(OpenChoice(Path("/x/gear.ttl"), (Path("other.ttl"),)))

    assert told == [{"done": "Opened gear.ttl.", "failed": "Could not read gear.ttl"}]


def _app_waiting_for_a_file() -> tuple[OntologyApp, list[tuple]]:
    app = OntologyApp(None, source="", progressive_startup=True)
    app._needs_file = True
    seen: list[tuple] = []
    app._lang_for = lambda path, lang: seen.append(("lang_for", path, lang)) or "fr"  # type: ignore[method-assign]
    app._load_configured_langs = lambda path, lang: (
        seen.append(("langs", path, lang)) or ["fr", "en"]
    )  # type: ignore[method-assign]
    app._set_loading_message = lambda text: seen.append(("message", text))  # type: ignore[method-assign]
    app._start_spinner = lambda: seen.append(("spinner",))  # type: ignore[method-assign]
    app._start_load_worker = lambda: seen.append(("worker",))  # type: ignore[method-assign]
    return app, seen


def test_the_first_file_chosen_is_read_as_a_file_given_at_the_start() -> None:
    app, seen = _app_waiting_for_a_file()
    first, other, third = Path("/x/gear.ttl"), Path("/x/a.ttl"), Path("/x/b.ttl")

    app._begin_first_load(OpenChoice(first, (other, third), (third,)))

    assert app._needs_file is False
    assert app._path == first
    assert app._context_files == [other, third]
    assert app._unlocked_files == [third]
    assert app.source == "gear.ttl"
    assert app.lang == "fr"
    assert app.configured_langs == ["fr", "en"]
    assert app._loading_from_file is True
    assert seen[0][:2] == ("lang_for", first)
    assert ("langs", first, "fr") in seen
    assert ("message", "Loading gear.ttl...") in seen
    assert seen[-2:] == [("spinner",), ("worker",)]


def test_a_first_file_with_nothing_beside_it_has_no_context_files() -> None:
    app, _ = _app_waiting_for_a_file()

    app._begin_first_load(OpenChoice(Path("/x/gear.ttl")))

    assert app._context_files is None
    assert app._unlocked_files == []


def test_an_endpoint_session_can_open_a_file_too(
    folder: Path, monkeypatch: pytest.MonkeyPatch, settle
) -> None:
    monkeypatch.chdir(folder)  # the chooser starts in the working folder: not the whole checkout

    async def scenario() -> None:
        app = OntologyApp(
            None, source="http://x", loader=_endpoint_loader, progressive_startup=True
        )
        async with app.run_test() as pilot:
            assert await settle(pilot, lambda: app._loaded_successfully and not app._loading)
            app.action_open_files()
            assert await settle(
                pilot, lambda: _chooser_is_open(app) and bool(app.screen.query("#of-tree"))
            )
            assert not any("no file to open" in note.message for note in app._notifications)

    _run(scenario)


def test_what_was_chosen_beside_a_file_is_remembered_and_offered_ticked_next_time(
    folder: Path, monkeypatch: pytest.MonkeyPatch, settle
) -> None:
    monkeypatch.chdir(folder)

    async def scenario() -> None:
        async with _app_that_opened(folder, settle, "gear.ttl", "parts.ttl") as app:
            assert app._context_files == [folder / "parts.ttl"]
        again = OntologyApp(None, progressive_startup=True)
        async with again.run_test() as pilot:
            assert await settle(pilot, lambda: _chooser_is_open(again))
            tree = again.screen.query_one("#of-tree", DirectoryTree)
            again.screen.post_message(DirectoryTree.FileSelected(tree.root, folder / "gear.ttl"))
            await pilot.pause()
            choices = again.screen.query_one("#of-context-list", SelectionList)
            assert choices.selected == [folder / "parts.ttl"]

    _run(scenario)


def test_opening_a_file_alone_leaves_no_ster_folder_behind(
    folder: Path, monkeypatch: pytest.MonkeyPatch, settle
) -> None:
    monkeypatch.chdir(folder)

    async def scenario() -> None:
        async with _app_that_opened(folder, settle, "gear.ttl"):
            assert not (folder / ".ster").exists()

    _run(scenario)


def test_the_chooser_is_given_the_folder_helpers_that_remember_and_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from ster.tui import remembered_context as remembered

    app = OntologyApp(None, source="gear.ttl", path=DEMO, progressive_startup=True)
    pushed: list[tuple] = []
    app.push_screen = lambda screen, callback: pushed.append((screen, callback))  # type: ignore[method-assign]

    app.action_open_files()

    ((modal, callback),) = pushed
    assert modal._remember_metamodel is remembered.remember_metamodel
    assert modal._folder_choice is remembered.folder_choice
    assert modal._plan_of is remembered.folder_plan
    assert callback == app._on_files_chosen


def test_a_chosen_folder_is_remembered_with_its_locks_and_its_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ster.tui.app import _open_files

    app = OntologyApp(None, source="gear.ttl", path=DEMO, progressive_startup=True)
    app._replace_session = lambda choice: None  # type: ignore[method-assign]
    seen: list[tuple] = []
    monkeypatch.setattr(_open_files, "remember_context", lambda *args: seen.append(args))
    choice = OpenChoice(DEMO, (tmp_path / "a.ttl",), (tmp_path / "a.ttl",), tmp_path)

    app._on_files_chosen(choice)

    assert seen == [(DEMO, [tmp_path / "a.ttl"], [tmp_path / "a.ttl"], tmp_path)]
    assert app._unlocked_files == [tmp_path / "a.ttl"]
