"""BDD step defs for choosing what to open (tests/features/tui/open_files.feature).

Each scenario's When runs the whole async interaction and records what happened in ``ctx``; the Thens read it.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from textual.widgets import Button, DirectoryTree, SelectionList, Static
from typer.testing import CliRunner

from ster.cli import _app, _editor, _file_picker, _state, _viewer
from ster.cli._exit import ExitCode
from ster.tui.app import OntologyApp
from ster.tui.open_files_modal import OpenFilesModal, RdfTree, context_title
from ster.tui.remembered_context import remember_context, remembered_context, remembered_unlocked

scenarios("../../features/tui/open_files.feature")

_UNLOCKED = "unlocked"  # what a scenario records of the files that may be edited too

TTL = (
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    "<https://example.org/{name}> a owl:Ontology .\n"
    '<https://example.org/{name}#Thing> a owl:Class ; rdfs:label "Thing"@en .\n'
)


def _paths_of(app) -> list:
    """The files open in *app*; none while no file is open."""
    files = app.session_files()
    return [] if files is None else list(files.paths)


@pytest.fixture  # noqa: V103  # pytest hands it to the steps that name it
def ctx(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(_state, "session_file", None)
    monkeypatch.setattr(_file_picker, "_load_session", lambda: None)
    return {"folder": tmp_path}


class _Editor:
    def __init__(self) -> None:
        self.opened: list[tuple] = []

    def open_file(self, path, source=None, lang="en", context=None):
        self.opened.append((path, source, lang, context))


def _write(folder: Path, name: str) -> Path:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(TTL.format(name=path.stem), encoding="utf-8")
    return path


def _names(quoted: str) -> list[str]:
    quoted = quoted.removeprefix("only ")
    return [part.strip().strip('"') for part in quoted.replace(" and ", ", ").split(",")]


# ── Given ────────────────────────────────────────────────────────────────────


@given("a folder with no RDF files")  # noqa: V103  # pytest-bdd reads it
def given_empty_folder(ctx):
    (ctx["folder"] / "notes.txt").write_text("x")


@given(parsers.parse("a folder holding {names}"))  # noqa: V103  # pytest-bdd reads it
def given_folder_holding(ctx, names):
    for name in _names(names):
        _write(ctx["folder"], name)


@given(parsers.parse('"{other}" was read beside "{name}" last time'))  # noqa: V103  # pytest-bdd reads it
def given_remembered(ctx, other, name):
    remember_context(ctx["folder"] / name, [ctx["folder"] / other])


@given(parsers.parse('"{other}" was read beside "{name}" last time, and made editable'))  # noqa: V103  # pytest-bdd reads it
def given_remembered_editable(ctx, other, name):
    remember_context(ctx["folder"] / name, [ctx["folder"] / other], [ctx["folder"] / other])


@given(parsers.parse('a folder "vocab" holding "deep.ttl", inside a folder holding "gear.ttl"'))  # noqa: V103
def given_nested(ctx):
    _write(ctx["folder"], "gear.ttl")
    _write(ctx["folder"], "vocab/deep.ttl")


# ── When: the command line ───────────────────────────────────────────────────


def _show(ctx, monkeypatch, *, terminal: bool):
    editor = _Editor()
    monkeypatch.setattr(_editor, "_installed", editor)
    monkeypatch.setattr(_viewer, "_is_interactive_terminal", lambda: terminal)
    ctx["editor"] = editor
    ctx["result"] = CliRunner().invoke(_app.app, ["show"])


@when("ster show is run there in a terminal")  # noqa: V103  # pytest-bdd reads it
def when_show_in_terminal(ctx, monkeypatch):
    _show(ctx, monkeypatch, terminal=True)


@when("ster show is run there without a terminal")  # noqa: V103  # pytest-bdd reads it
def when_show_without_terminal(ctx, monkeypatch):
    _show(ctx, monkeypatch, terminal=False)


# ── When: the app ────────────────────────────────────────────────────────────


async def _settle(pilot, predicate, tries: int = 200) -> None:
    for _ in range(tries):
        if predicate():
            return
        await pilot.pause(0.05)


def _chooser(app) -> bool:
    return isinstance(app.screen, OpenFilesModal)


async def _choose(
    pilot, main: str, ticks: list[str], folder: Path, editable_too: tuple[str, ...] = ()
) -> None:
    """Choose *main* to edit; when the chooser asks about the others, tick *ticks*, mark *editable_too* and open."""
    app = pilot.app
    tree = app.screen.query_one("#of-tree", DirectoryTree)
    app.screen.post_message(DirectoryTree.FileSelected(tree.root, folder / main))
    await pilot.pause()
    if _chooser(app):
        choices = app.screen.query_one("#of-context-list", SelectionList)
        for name in ticks:
            choices.select(folder / name)
        for name in editable_too:
            choices.highlighted = [option.value for option in choices.options].index(folder / name)
            await pilot.press("e")
        await pilot.pause()
        app.screen.query_one("#of-context-open", Button).press()
    await pilot.pause()


def _ticks(said: str | None) -> list[str]:
    """The files a scenario ticks: ``nothing``, or quoted names; absent when the file has no company."""
    return [] if said is None or said == "nothing" else _names(said)


def _run(coro) -> None:
    asyncio.run(coro)


@when("the app starts with no file, no model and no endpoint")  # noqa: V103  # pytest-bdd reads it
def when_app_starts_empty(ctx):
    async def scenario() -> None:
        app = OntologyApp(None, progressive_startup=True)
        async with app.run_test() as pilot:
            await _settle(pilot, lambda: _chooser(app))
            ctx["chooser_open"] = _chooser(app)
            ctx["chooser_folder"] = str(app.screen.query_one("#of-folder", Static).render())
            ctx["loaded"] = app._loaded_successfully

    _run(scenario())


@when(parsers.parse('the app starts on "{name}"'))  # noqa: V103  # pytest-bdd reads it
def when_app_starts_on(ctx, name):
    async def scenario() -> None:
        app = OntologyApp(None, source=name, path=ctx["folder"] / name, progressive_startup=True)
        async with app.run_test() as pilot:
            await _settle(pilot, lambda: app._loaded_successfully)
            ctx["chooser_open"] = _chooser(app)

    _run(scenario())


def _start_empty_then(ctx, act):
    async def scenario() -> None:
        app = OntologyApp(None, progressive_startup=True)
        async with app.run_test() as pilot:
            await _settle(pilot, lambda: _chooser(app))
            await act(app, pilot)
            ctx["running"] = app.is_running
            ctx["path"] = app._path
            ctx["loaded_files"] = _paths_of(app)
            ctx["context"] = app._context_files
            ctx[_UNLOCKED] = set(app.tax.unlocked_files)

    _run(scenario())


@when(  # noqa: V103  # pytest-bdd reads it
    parsers.re(
        r'the app starts with nothing to open and the person picks "(?P<main>[^"]+)"'
        r"(?: and ticks (?P<ticks>.+))?"
    )
)
def when_picks(ctx, main, ticks):
    async def act(app, pilot):
        await _choose(pilot, main, _ticks(ticks), ctx["folder"])
        await _settle(pilot, lambda: app._loaded_successfully and not app._loading)

    _start_empty_then(ctx, act)


@when(  # noqa: V103  # pytest-bdd reads it
    parsers.parse(
        'the app starts with nothing to open and the person picks "{main}", ticks "{tick}" and marks "{mark}" editable'
    )
)
def when_picks_and_marks(ctx, main, tick, mark):
    async def act(app, pilot):
        await _choose(pilot, main, [tick], ctx["folder"], (mark,))
        await _settle(pilot, lambda: app._loaded_successfully and not app._loading)

    _start_empty_then(ctx, act)


@when("the app starts with nothing to open and the person cancels")  # noqa: V103  # pytest-bdd reads it
def when_cancels(ctx):
    async def act(app, pilot):
        await pilot.press("escape")
        await _settle(pilot, lambda: not app.is_running)

    _start_empty_then(ctx, act)


@when(  # noqa: V103  # pytest-bdd reads it
    parsers.parse(
        'the app is running on "{name}" and the person presses o and picks "{other}" and ticks nothing'
    )
)
def when_running_then_other(ctx, name, other):
    async def scenario() -> None:
        app = OntologyApp(None, source=name, path=ctx["folder"] / name, progressive_startup=True)
        async with app.run_test() as pilot:
            await _settle(pilot, lambda: app._loaded_successfully and not app._loading)
            await pilot.press("o")
            await _settle(pilot, lambda: _chooser(app))
            await _choose(pilot, other, [], ctx["folder"])
            await _settle(pilot, lambda: app._path == ctx["folder"] / other)
            ctx["path"] = app._path
            ctx["loaded_files"] = _paths_of(app)
            ctx["context"] = app._context_files

    _run(scenario())


# ── When: the chooser on its own ─────────────────────────────────────────────


class _Host(OntologyApp):
    """The app, held on its loading screen so the chooser can be driven by itself."""


def _with_chooser(ctx, act):
    async def scenario() -> None:
        app = OntologyApp(
            None, source="x", path=ctx["folder"] / "gear.ttl", progressive_startup=True
        )
        async with app.run_test() as pilot:
            await _settle(pilot, lambda: app._loaded_successfully and not app._loading)
            app.push_screen(OpenFilesModal(ctx["folder"], remembered_context, remembered_unlocked))
            await _settle(pilot, lambda: _chooser(app) and _tree_loaded(app))
            await act(app, pilot)

    _run(scenario())


def _tree_loaded(app) -> bool:
    """The chooser is composed and its tree has read the folder."""
    trees = app.screen.query("#of-tree")
    return bool(trees) and bool(trees.first(RdfTree).root.children)


def _listed(app) -> list[str]:
    tree = app.screen.query_one("#of-tree", RdfTree)
    return sorted(str(child.label) for child in tree.root.children)


@when("the file chooser is opened on that folder")  # noqa: V103  # pytest-bdd reads it
def when_chooser_on_folder(ctx):
    async def act(app, pilot):
        ctx["listed"] = _listed(app)

    _with_chooser(ctx, act)


@when(parsers.parse('the file chooser is opened and the person opens the folder "{name}"'))  # noqa: V103
def when_chooser_opens_folder(ctx, name):
    async def act(app, pilot):
        node = next(
            c
            for c in app.screen.query_one("#of-tree", RdfTree).root.children
            if str(c.label) == name
        )
        node.expand()
        await _settle(pilot, lambda: bool(node.children))
        ctx["under"] = {str(child.label) for child in node.children}

    _with_chooser(ctx, act)


def _asked_about(app) -> dict:
    """What the chooser shows once a file was chosen in it."""
    choices = app.screen.query_one("#of-context-list", SelectionList)
    ticked = set(choices.selected)
    return {
        "asking": app.screen.query_one("#of-box").has_class("-context"),
        "title": str(app.screen.query_one("#of-context-title", Static).render()),
        "rows": [(str(o.prompt), o.value in ticked) for o in choices.options],
    }


@when(parsers.parse('the file chooser is opened and the person picks "{name}"'))  # noqa: V103
def when_chooser_picks(ctx, name):
    async def act(app, pilot):
        tree = app.screen.query_one("#of-tree", DirectoryTree)
        app.screen.post_message(DirectoryTree.FileSelected(tree.root, ctx["folder"] / name))
        await pilot.pause()
        ctx.update(_asked_about(app))

    _with_chooser(ctx, act)


@when(parsers.parse('the file chooser is opened and the person picks "{name}" and goes back'))  # noqa: V103
def when_chooser_picks_and_goes_back(ctx, name):
    async def act(app, pilot):
        tree = app.screen.query_one("#of-tree", DirectoryTree)
        app.screen.post_message(DirectoryTree.FileSelected(tree.root, ctx["folder"] / name))
        await pilot.pause()
        app.screen.query_one("#of-back", Button).press()
        await pilot.pause()
        ctx["asking"] = app.screen.query_one("#of-box").has_class("-context")
        ctx["listed"] = _listed(app)

    _with_chooser(ctx, act)


# ── Then ─────────────────────────────────────────────────────────────────────


@then("the editor is asked which files to open")  # noqa: V103  # pytest-bdd reads it
def then_editor_asked(ctx):
    assert ctx["result"].exit_code == 0
    assert ctx["editor"].opened == [(None, None, "en", None)]


@then(parsers.parse('no "{message}" error is printed'))  # noqa: V103  # pytest-bdd reads it
def then_no_error(ctx, message):
    assert message not in ctx["result"].output


@then(parsers.parse('the "{message}" error is printed'))  # noqa: V103  # pytest-bdd reads it
def then_error(ctx, message):
    assert ctx["result"].exit_code == ExitCode.FILE
    assert message in ctx["result"].output


@then("the editor is not asked anything")  # noqa: V103  # pytest-bdd reads it
def then_editor_not_asked(ctx):
    assert ctx["editor"].opened == []


@then("the file chooser opens at that folder")  # noqa: V103  # pytest-bdd reads it
def then_chooser_at_folder(ctx):
    assert ctx["chooser_open"] is True
    assert ctx["chooser_folder"] == str(ctx["folder"])


@then("nothing is loaded yet")  # noqa: V103  # pytest-bdd reads it
def then_nothing_loaded(ctx):
    assert ctx["loaded"] is False


@then("the file chooser stays closed")  # noqa: V103  # pytest-bdd reads it
def then_chooser_closed(ctx):
    assert ctx["chooser_open"] is False


@then(parsers.parse('"{name}" is open and editable'))  # noqa: V103  # pytest-bdd reads it
def then_editable(ctx, name):
    assert ctx["path"] == ctx["folder"] / name
    assert ctx["loaded_files"][0] == ctx["folder"] / name


@then("no file is open beside it")  # noqa: V103  # pytest-bdd reads it
def then_no_context(ctx):
    assert ctx["loaded_files"] == [ctx["path"]]
    assert not ctx["context"]


@then(parsers.parse('"{name}" is open beside it, read-only'))  # noqa: V103  # pytest-bdd reads it
def then_context(ctx, name):
    assert ctx["loaded_files"][1:] == [ctx["folder"] / name]
    assert ctx["context"] == [ctx["folder"] / name]
    assert ctx[_UNLOCKED] == set()


@then(parsers.parse('"{name}" is open beside "{main}" and may be edited too'))  # noqa: V103  # pytest-bdd reads it
def then_context_unlocked(ctx, name, main):
    assert ctx["loaded_files"] == [ctx["folder"] / main, ctx["folder"] / name]
    assert ctx[_UNLOCKED] == {ctx["folder"] / name}


@then("the app has closed with nothing opened")  # noqa: V103  # pytest-bdd reads it
def then_closed(ctx):
    assert ctx["running"] is False
    assert ctx["path"] is None


@then(parsers.parse('the chooser lists "{name}" under "{folder}"'))  # noqa: V103  # pytest-bdd reads it
def then_lists_under(ctx, name, folder):
    assert ctx["under"] == {name}


@then(parsers.parse('the chooser lists "{name}" and nothing else'))  # noqa: V103  # pytest-bdd reads it
def then_lists_only(ctx, name):
    assert ctx["listed"] == [name]


@then(parsers.parse('the chooser asks for context beside "{name}"'))  # noqa: V103  # pytest-bdd reads it
def then_asks_context(ctx, name):
    assert ctx["asking"] is True
    assert ctx["title"] == context_title(ctx["folder"] / name)


@then(  # noqa: V103  # pytest-bdd reads it
    parsers.re(
        r'the chooser offers (?P<names>.+?), (?:none ticked|with "(?P<ticked>[^"]+)" ticked)'
    )
)
def then_offers(ctx, names, ticked):
    assert ctx["rows"] == [(name, name == ticked) for name in _names(names)]


@then("the chooser lists the folder again")  # noqa: V103  # pytest-bdd reads it
def then_lists_folder_again(ctx):
    assert ctx["asking"] is False
    assert ctx["listed"] == ["gear.ttl", "parts.ttl"]


@then(parsers.parse('"{other}" is remembered beside "{name}"'))  # noqa: V103  # pytest-bdd reads it
def then_remembered(ctx, other, name):
    assert remembered_context(ctx["folder"] / name) == [ctx["folder"] / other]


@then(parsers.parse('the chooser offers "{name}" ticked and marked editable'))  # noqa: V103  # pytest-bdd reads it
def then_offers_editable(ctx, name):
    assert ctx["rows"] == [(f"{name}  (editable)", True)]
