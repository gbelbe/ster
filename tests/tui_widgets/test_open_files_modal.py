"""The file chooser modal: what it lists, the two questions it asks, and what it hands back."""

from __future__ import annotations

import asyncio
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from textual.app import App, ComposeResult
from textual.widgets import Button, DirectoryTree, SelectionList, Static, Tree

from ster.tui.hint_bar import Hint
from ster.tui.open_choice import OpenChoice
from ster.tui.open_files_modal import OpenFilesModal, RdfTree, context_title

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests


class _Host(App):
    def compose(self) -> ComposeResult:
        return iter(())


class _Listening(_Host):
    """A host that records every tree message that reaches the app, as the ontology browser would read them."""

    def __init__(self) -> None:
        super().__init__()
        self.reached: list[str] = []

    def on_tree_node_selected(self, _event: Tree.NodeSelected) -> None:  # noqa: V105
        self.reached.append("selected")

    def on_tree_node_expanded(self, _event: Tree.NodeExpanded) -> None:  # noqa: V105
        self.reached.append("expanded")

    def on_tree_node_collapsed(self, _event: Tree.NodeCollapsed) -> None:  # noqa: V105
        self.reached.append("collapsed")

    def on_tree_node_highlighted(self, _event: Tree.NodeHighlighted) -> None:  # noqa: V105
        self.reached.append("highlighted")


def _run(coro_factory) -> None:  # noqa: ANN001
    asyncio.run(coro_factory())


def _folder(tmp_path: Path) -> Path:
    (tmp_path / "gear.ttl").write_text("x")
    (tmp_path / "parts.ttl").write_text("x")
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / "photo.png").write_text("x")
    (tmp_path / "vocab").mkdir()
    (tmp_path / "vocab" / "deep.ttl").write_text("x")
    (tmp_path / ".git").mkdir()
    (tmp_path / "node_modules").mkdir()
    return tmp_path


async def _open_modal(app: App, pilot, folder: Path, results: list, remembered=None):  # noqa: ANN001
    modal = OpenFilesModal(folder) if remembered is None else OpenFilesModal(folder, remembered)
    app.push_screen(modal, results.append)
    await pilot.pause()
    await pilot.pause()
    return app.screen


@asynccontextmanager
async def _chooser(folder: Path, results: list, remembered=None, app=None):  # noqa: ANN001, ANN202
    """A host app with the chooser open on *folder*: yields (app, pilot, modal)."""
    app = app or _Host()
    async with app.run_test() as pilot:
        yield app, pilot, await _open_modal(app, pilot, folder, results, remembered)


def _tree_labels(modal) -> list[str]:  # noqa: ANN001
    tree = modal.query_one("#of-tree", RdfTree)
    return [str(child.label) for child in tree.root.children]


def _choose(modal, path: Path) -> None:  # noqa: ANN001
    modal.post_message(DirectoryTree.FileSelected(modal.query_one("#of-tree").root, path))


def _context_rows(modal) -> list[tuple[str, bool]]:  # noqa: ANN001
    """What the second question lists, as (label, ticked) in order."""
    choices = modal.query_one("#of-context-list", SelectionList)
    ticked = set(choices.selected)
    return [(str(option.prompt), option.value in ticked) for option in choices.options]


def _asking_for_context(modal) -> bool:  # noqa: ANN001
    return modal.query_one("#of-box").has_class("-context")


# ── what the second step says ────────────────────────────────────────────────


def test_the_second_step_names_the_file_being_edited() -> None:
    assert context_title(Path("dir/gear.ttl")) == (
        "gear.ttl is editable. Tick the files to read beside it (read-only);"
        " press e to let ster edit one of them too:"
    )


# ── what is listed ───────────────────────────────────────────────────────────


def test_only_folders_worth_looking_in_and_rdf_files_are_listed(tmp_path: Path) -> None:
    folder = _folder(tmp_path)

    async def scenario() -> None:
        async with _chooser(folder, []) as (app, pilot, modal):
            assert sorted(_tree_labels(modal)) == ["gear.ttl", "parts.ttl", "vocab"]

    _run(scenario)


def test_the_chooser_starts_at_the_folder_it_is_given(tmp_path: Path) -> None:
    folder = _folder(tmp_path)

    async def scenario() -> None:
        async with _chooser(folder, []) as (app, pilot, modal):
            assert str(modal.query_one("#of-folder", Static).render()) == str(folder)
            assert Path(modal.query_one("#of-tree", RdfTree).path) == folder

    _run(scenario)


def test_up_one_folder_lists_the_parent_and_says_so(tmp_path: Path) -> None:
    folder = _folder(tmp_path) / "vocab"

    async def scenario() -> None:
        async with _chooser(folder, []) as (app, pilot, modal):
            assert _tree_labels(modal) == ["deep.ttl"]
            modal.query_one("#of-up", Button).press()
            await pilot.pause()
            await pilot.pause()
            assert str(modal.query_one("#of-folder", Static).render()) == str(folder.parent)
            assert sorted(_tree_labels(modal)) == ["gear.ttl", "parts.ttl", "vocab"]

    _run(scenario)


# ── the first step: the file to edit ─────────────────────────────────────────


def test_open_waits_for_the_cursor_to_rest_on_a_file(tmp_path: Path) -> None:
    folder = _folder(tmp_path)

    async def scenario() -> None:
        async with _chooser(folder, []) as (app, pilot, modal):
            tree = modal.query_one("#of-tree", RdfTree)
            node_of = {str(child.label): child for child in tree.root.children}
            opener = modal.query_one("#of-open", Button)
            assert opener.disabled is True
            tree.move_cursor(node_of["gear.ttl"])
            await pilot.pause()
            assert opener.disabled is False
            tree.move_cursor(node_of["vocab"])  # a folder is not a file to edit
            await pilot.pause()
            assert opener.disabled is True

    _run(scenario)


def test_open_chooses_the_file_the_cursor_is_on(tmp_path: Path) -> None:
    folder = _folder(tmp_path)

    async def scenario() -> None:
        async with _chooser(folder, []) as (app, pilot, modal):
            tree = modal.query_one("#of-tree", RdfTree)
            tree.move_cursor(next(c for c in tree.root.children if str(c.label) == "gear.ttl"))
            await pilot.pause()
            modal.query_one("#of-open", Button).press()
            await pilot.pause()
            assert _asking_for_context(modal)
            assert _context_rows(modal) == [("parts.ttl", False)]

    _run(scenario)


def test_leaving_the_folder_unselects_the_file_the_cursor_was_on(tmp_path: Path) -> None:
    folder = _folder(tmp_path)

    async def scenario() -> None:
        async with _chooser(folder, []) as (app, pilot, modal):
            tree = modal.query_one("#of-tree", RdfTree)
            tree.move_cursor(next(c for c in tree.root.children if str(c.label) == "gear.ttl"))
            await pilot.pause()
            modal.query_one("#of-up", Button).press()
            await pilot.pause()
            await pilot.pause()
            assert modal.query_one("#of-open", Button).disabled is True

    _run(scenario)


def test_a_file_alone_in_its_folder_opens_without_a_second_question(tmp_path: Path) -> None:
    (tmp_path / "gear.ttl").write_text("x")
    results: list = []

    async def scenario() -> None:
        async with _chooser(tmp_path, results) as (app, pilot, modal):
            _choose(modal, tmp_path / "gear.ttl")
            await pilot.pause()

    _run(scenario)
    assert results == [OpenChoice(tmp_path / "gear.ttl")]


# ── the second step: the files read beside it ────────────────────────────────


def test_choosing_a_file_asks_for_the_others_with_none_ticked(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    (folder / "places.ttl").write_text("x")

    async def scenario() -> None:
        async with _chooser(folder, []) as (app, pilot, modal):
            assert _asking_for_context(modal) is False
            _choose(modal, folder / "gear.ttl")
            await pilot.pause()
            assert _asking_for_context(modal) is True
            assert str(modal.query_one("#of-context-title", Static).render()) == context_title(
                folder / "gear.ttl"
            )
            assert _context_rows(modal) == [("parts.ttl", False), ("places.ttl", False)]
            assert app.focused is modal.query_one("#of-context-list", SelectionList)

    _run(scenario)


def test_what_was_read_beside_the_file_last_time_is_ticked(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    (folder / "places.ttl").write_text("x")
    asked: list[Path] = []

    def remembered(main: Path) -> list[Path]:
        asked.append(main)
        return [folder / "places.ttl"]

    async def scenario() -> None:
        async with _chooser(folder, [], remembered) as (app, pilot, modal):
            _choose(modal, folder / "gear.ttl")
            await pilot.pause()
            assert _context_rows(modal) == [("parts.ttl", False), ("places.ttl", True)]

    _run(scenario)
    assert set(asked) == {folder / "gear.ttl"}


def test_a_remembered_file_from_another_folder_is_offered_with_its_folder(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    far = folder / "vocab" / "deep.ttl"

    async def scenario() -> None:
        async with _chooser(folder, [], lambda _main: [far]) as (app, pilot, modal):
            _choose(modal, folder / "gear.ttl")
            await pilot.pause()
            assert _context_rows(modal) == [("parts.ttl", False), (str(far), True)]

    _run(scenario)


def test_open_hands_back_the_file_to_edit_and_the_ticked_files_in_listing_order(
    tmp_path: Path,
) -> None:
    folder = _folder(tmp_path)
    (folder / "places.ttl").write_text("x")
    results: list = []

    async def scenario() -> None:
        async with _chooser(folder, results) as (app, pilot, modal):
            _choose(modal, folder / "gear.ttl")
            await pilot.pause()
            choices = modal.query_one("#of-context-list", SelectionList)
            choices.select(folder / "places.ttl")  # ticked in the opposite order to the listing
            choices.select(folder / "parts.ttl")
            await pilot.pause()
            modal.query_one("#of-context-open", Button).press()
            await pilot.pause()

    _run(scenario)
    assert results == [
        OpenChoice(folder / "gear.ttl", (folder / "parts.ttl", folder / "places.ttl"))
    ]


def test_open_with_nothing_ticked_hands_back_the_file_alone(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    results: list = []

    async def scenario() -> None:
        async with _chooser(folder, results) as (app, pilot, modal):
            _choose(modal, folder / "gear.ttl")
            await pilot.pause()
            modal.query_one("#of-context-open", Button).press()
            await pilot.pause()

    _run(scenario)
    assert results == [OpenChoice(folder / "gear.ttl", ())]


def test_back_returns_to_the_first_step_with_the_tree_in_hand(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    results: list = []

    async def scenario() -> None:
        async with _chooser(folder, results) as (app, pilot, modal):
            _choose(modal, folder / "gear.ttl")
            await pilot.pause()
            modal.query_one("#of-back", Button).press()
            await pilot.pause()
            assert _asking_for_context(modal) is False
            assert app.focused is modal.query_one("#of-tree", RdfTree)

    _run(scenario)
    assert results == []


def test_choosing_again_after_going_back_lists_the_new_files_others(tmp_path: Path) -> None:
    folder = _folder(tmp_path)

    async def scenario() -> None:
        async with _chooser(folder, []) as (app, pilot, modal):
            _choose(modal, folder / "gear.ttl")
            await pilot.pause()
            modal.query_one("#of-back", Button).press()
            await pilot.pause()
            _choose(modal, folder / "parts.ttl")
            await pilot.pause()
            assert _context_rows(modal) == [("gear.ttl", False)]

    _run(scenario)


# ── leaving ──────────────────────────────────────────────────────────────────


def test_cancel_hands_back_nothing(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    results: list = []

    async def scenario() -> None:
        async with _chooser(folder, results) as (app, pilot, modal):
            modal.query_one("#of-cancel", Button).press()
            await pilot.pause()

    _run(scenario)
    assert results == [None]


def test_escape_on_the_first_step_hands_back_nothing(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    results: list = []

    async def scenario() -> None:
        async with _chooser(folder, results) as (app, pilot, _modal):
            await pilot.press("escape")
            await pilot.pause()

    _run(scenario)
    assert results == [None]


def test_escape_on_the_second_step_goes_back_and_a_second_escape_leaves(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    results: list = []

    async def scenario() -> None:
        async with _chooser(folder, results) as (app, pilot, modal):
            _choose(modal, folder / "gear.ttl")
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause()
            assert _asking_for_context(modal) is False
            assert results == []
            await pilot.press("escape")
            await pilot.pause()

    _run(scenario)
    assert results == [None]


# ── how the window is laid out and what it says ──────────────────────────────


def test_the_footer_names_the_one_key() -> None:
    assert OpenFilesModal(Path(".")).footer_hints() == [Hint("esc", "back or cancel", "cancel")]


def test_the_window_has_a_title_and_puts_the_cursor_in_the_tree(tmp_path: Path) -> None:
    folder = _folder(tmp_path)

    async def scenario() -> None:
        async with _chooser(folder, []) as (app, pilot, modal):
            assert modal.query_one("#of-box").border_title == "Open files"
            assert app.focused is modal.query_one("#of-tree", RdfTree)

    _run(scenario)


def test_each_step_offers_its_buttons(tmp_path: Path) -> None:
    folder = _folder(tmp_path)

    async def scenario() -> None:
        async with _chooser(folder, []) as (app, pilot, modal):
            buttons = {b.id: (str(b.label), b.variant) for b in modal.query(Button)}
            assert buttons == {
                "of-all": ("Open all", "primary"),
                "of-pick": ("Pick files…", "default"),
                "of-start-cancel": ("Cancel", "default"),
                "of-meta-back": ("Back", "default"),
                "of-open": ("Open", "primary"),
                "of-up": ("Up one folder", "default"),
                "of-use-folder": ("Use this folder", "default"),
                "of-cancel": ("Cancel", "default"),
                "of-context-open": ("Open", "primary"),
                "of-back": ("Back", "default"),
            }
            assert modal.query_one("#of-box").has_class("modal-box")
            assert modal.query_one("#of-open", Button).disabled is True

    _run(scenario)


# ── what the chooser keeps to itself ─────────────────────────────────────────


def test_a_fresh_chooser_has_chosen_nothing_yet() -> None:
    modal = OpenFilesModal(Path("start"))
    assert modal._highlighted is None
    assert modal._editable is None
    assert modal._offered == []


def test_open_with_no_file_under_the_cursor_chooses_nothing(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    results: list = []

    async def scenario() -> None:
        async with _chooser(folder, results) as (_app, pilot, modal):
            button = modal.query_one("#of-open", Button)
            modal.post_message(
                Button.Pressed(button)
            )  # the button is disabled; this is the handler alone
            await pilot.pause()
            assert _asking_for_context(modal) is False

    _run(scenario)
    assert results == []


def test_moving_around_the_tree_never_reaches_the_app(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    listening = _Listening()

    async def scenario() -> None:
        async with _chooser(folder, [], app=listening) as (_app, pilot, modal):
            tree = modal.query_one("#of-tree", RdfTree)
            vocab = next(c for c in tree.root.children if str(c.label) == "vocab")
            tree.move_cursor(vocab)
            await pilot.pause()
            await pilot.press("enter")  # selects the folder and opens it
            await pilot.pause()
            await pilot.press("enter")  # and closes it again
            await pilot.pause()

    _run(scenario)
    assert listening.reached == []


# ── the window fits what it shows ────────────────────────────────────────────

TALL_SCREEN = (100, 60)
BOX_ROWS_AT_MOST = (
    32  # the folder line, an 18-row tree, the buttons and the box's own border and padding
)


def test_the_first_step_is_no_taller_than_what_it_shows(tmp_path: Path) -> None:
    async def scenario() -> None:
        app = _Host()
        async with app.run_test(size=TALL_SCREEN) as pilot:
            modal = await _open_modal(app, pilot, _folder(tmp_path), [])

            assert modal.query_one("#of-box").size.height <= BOX_ROWS_AT_MOST

    _run(scenario)


def test_the_second_step_is_no_taller_than_what_it_shows(tmp_path: Path) -> None:
    async def scenario() -> None:
        app = _Host()
        async with app.run_test(size=TALL_SCREEN) as pilot:
            modal = await _open_modal(app, pilot, _folder(tmp_path), [])
            _choose(modal, tmp_path / "gear.ttl")
            await pilot.pause()

            assert _asking_for_context(modal)
            assert modal.query_one("#of-box").size.height <= BOX_ROWS_AT_MOST

    _run(scenario)


# ── files that may be edited too ─────────────────────────────────────────────


async def _second_step(pilot, modal, folder: Path) -> SelectionList:  # noqa: ANN001
    _choose(modal, folder / "gear.ttl")
    await pilot.pause()
    return modal.query_one("#of-context-list", SelectionList)


def test_e_marks_the_file_under_the_cursor_editable_and_ticks_it(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    (folder / "places.ttl").write_text("x")
    results: list = []

    async def scenario() -> None:
        async with _chooser(folder, results) as (app, pilot, modal):
            choices = await _second_step(pilot, modal, folder)
            choices.highlighted = 1  # places.ttl, after parts.ttl
            await pilot.press("e")
            assert _context_rows(modal) == [("parts.ttl", False), ("places.ttl  (editable)", True)]
            assert choices.highlighted == 1
            modal.query_one("#of-context-open", Button).press()
            await pilot.pause()

    _run(scenario)
    assert results == [
        OpenChoice(folder / "gear.ttl", (folder / "places.ttl",), (folder / "places.ttl",))
    ]


def test_e_again_makes_the_file_read_only_but_still_read(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    results: list = []

    async def scenario() -> None:
        async with _chooser(folder, results) as (app, pilot, modal):
            choices = await _second_step(pilot, modal, folder)
            choices.highlighted = 0
            await pilot.press("e")
            await pilot.press("e")
            assert _context_rows(modal) == [("parts.ttl", True)]
            modal.query_one("#of-context-open", Button).press()
            await pilot.pause()

    _run(scenario)
    assert results == [OpenChoice(folder / "gear.ttl", (folder / "parts.ttl",), ())]


def test_unticking_an_editable_file_drops_it_from_what_is_edited(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    results: list = []

    async def scenario() -> None:
        async with _chooser(folder, results) as (app, pilot, modal):
            choices = await _second_step(pilot, modal, folder)
            choices.highlighted = 0
            await pilot.press("e")
            choices.deselect(folder / "parts.ttl")
            modal.query_one("#of-context-open", Button).press()
            await pilot.pause()

    _run(scenario)
    assert results == [OpenChoice(folder / "gear.ttl")]


def test_e_does_nothing_on_the_first_step(tmp_path: Path) -> None:
    folder = _folder(tmp_path)

    async def scenario() -> None:
        async with _chooser(folder, []) as (app, pilot, modal):
            await pilot.press("e")
            assert not _asking_for_context(modal)

    _run(scenario)


def test_what_was_editable_beside_the_file_last_time_is_marked_and_ticked_again(
    tmp_path: Path,
) -> None:
    folder = _folder(tmp_path)
    results: list = []

    async def scenario() -> None:
        app = _Host()
        async with app.run_test() as pilot:
            modal = OpenFilesModal(folder, lambda _main: [], lambda _main: [folder / "parts.ttl"])
            app.push_screen(modal, results.append)
            await pilot.pause()
            await pilot.pause()
            _choose(app.screen, folder / "gear.ttl")
            await pilot.pause()
            assert _context_rows(app.screen) == [("parts.ttl  (editable)", True)]

    _run(scenario)


def test_a_new_chooser_starts_on_the_first_step_with_nothing_chosen_or_remembered() -> None:
    modal = OpenFilesModal(Path("dir"))

    assert modal._start == Path("dir")
    assert modal._highlighted is None
    assert modal._editable is None
    assert modal._offered == []
    assert modal._editable_too == set()
    assert modal._remembered(Path("gear.ttl")) == []
    assert modal._remembered_editable(Path("gear.ttl")) == []


def test_a_chooser_keeps_what_it_is_told_was_remembered_and_what_was_editable() -> None:
    def remembered(_main: Path) -> list[Path]:
        return [Path("parts.ttl")]

    def editable(_main: Path) -> list[Path]:
        return [Path("places.ttl")]

    modal = OpenFilesModal(Path("dir"), remembered, editable)

    assert modal._remembered is remembered
    assert modal._remembered_editable is editable


def test_filling_the_choices_lists_each_offered_file_with_its_label_value_and_tick(
    tmp_path: Path,
) -> None:
    folder = _folder(tmp_path)
    nested = folder / "vocab" / "deep.ttl"
    results: list = []

    async def scenario() -> None:
        async with _chooser(folder, results) as (app, pilot, modal):
            modal._offered = [folder / "parts.ttl", nested]
            modal._editable_too = {nested}
            choices = modal.query_one("#of-context-list", SelectionList)
            modal._fill_choices(folder / "gear.ttl", {nested})
            first = [
                (str(o.prompt), o.value, o.value in set(choices.selected)) for o in choices.options
            ]
            modal._fill_choices(folder / "gear.ttl", set())  # refilled: the old rows are gone
            second = [
                (str(o.prompt), o.value, o.value in set(choices.selected)) for o in choices.options
            ]
            assert first == [
                ("parts.ttl", folder / "parts.ttl", False),
                (f"{nested}  (editable)", nested, True),
            ]
            assert second == [
                ("parts.ttl", folder / "parts.ttl", False),
                (f"{nested}  (editable)", nested, False),
            ]
            assert choices.option_count == len(modal._offered)

    _run(scenario)


# ── the folder, opened as a whole ────────────────────────────────────────────

_ROOT_DIR = tempfile.TemporaryDirectory(
    prefix="ster-chooser-"
)  # the tree needs a folder that exists
_NONE_ROW_INDEX = 2  # after the two files: the "None" row
_BUTTON_ROWS = 4  # the folder, metamodel, tree and context steps each end in a row of buttons
ROOT = Path(_ROOT_DIR.name).resolve()


@asynccontextmanager
async def _folder_chooser(plan, *, kept=None, choices=None):  # noqa: ANN001, ANN202
    """A host app with the chooser open on ROOT, offering *plan*; yields (app, pilot, modal)."""
    from ster.tui.open_choice import FolderPlan  # noqa: F401, PLC0415

    results: list = []
    handed = [] if choices is None else choices
    app = _Host()

    def choice_for(folder, metamodel):  # noqa: ANN001, ANN202
        handed.append((folder, metamodel))
        return OpenChoice(folder / "first.ttl")

    async with app.run_test() as pilot:
        modal = OpenFilesModal(
            ROOT,
            plan=lambda folder: plan,
            remember_metamodel=lambda folder, metamodel: (kept if kept is not None else []).append(
                (folder, metamodel)
            ),
            folder_choice=choice_for,
        )
        app.push_screen(modal, results.append)
        await pilot.pause()
        await pilot.pause()
        yield app, pilot, app.screen, results


def test_a_fresh_chooser_offers_its_start_folder_and_no_files_yet() -> None:
    from ster.tui.open_choice import FolderPlan

    modal = OpenFilesModal(Path("start"))

    assert modal._folder == Path("start")
    assert modal._plan == FolderPlan()


def test_the_folder_is_listed_by_path_with_its_locked_files_marked(tmp_path: Path) -> None:
    from ster.tui.open_choice import FolderPlan

    plan = FolderPlan((ROOT / "a.ttl", ROOT / "sub" / "b.ttl"), (ROOT / "sub" / "b.ttl",))

    async def scenario() -> None:
        async with _folder_chooser(plan) as (_app, _pilot, modal, _results):
            assert str(modal.query_one("#of-start-folder", Static).render()) == str(ROOT)
            assert (
                str(modal.query_one("#of-start-files", Static).render()) == "✎ a.ttl\n🔒 sub/b.ttl"
            )
            assert str(modal.query_one("#of-all", Button).label) == "Open all 2"
            assert modal.query_one("#of-box").has_class("-start")
            assert _app.focused is modal.query_one("#of-all", Button)

    _run(scenario)


def test_a_folder_with_nothing_to_open_starts_on_the_file_tree() -> None:
    from ster.tui.open_choice import FolderPlan

    async def scenario() -> None:
        async with _folder_chooser(FolderPlan()) as (app, _pilot, modal, _results):
            assert not modal.query_one("#of-box").has_class("-start")
            assert app.focused is modal.query_one("#of-tree", RdfTree)
            assert modal._show_folder(ROOT) is False

    _run(scenario)


def test_showing_a_folder_that_holds_files_says_so() -> None:
    from ster.tui.open_choice import FolderPlan

    async def scenario() -> None:
        async with _folder_chooser(FolderPlan((ROOT / "a.ttl",))) as (
            _app,
            _pilot,
            modal,
            _results,
        ):
            assert modal._show_folder(ROOT) is True

    _run(scenario)


@pytest.mark.parametrize(
    ("count", "more"), [(200, None), (201, "… and 1 more"), (205, "… and 5 more")]
)
def test_a_long_folder_is_summarised_after_two_hundred_files(count: int, more: str | None) -> None:
    from ster.tui.open_choice import FolderPlan

    plan = FolderPlan(tuple(ROOT / f"f{n:03}.ttl" for n in range(count)))

    async def scenario() -> None:
        async with _folder_chooser(plan) as (_app, _pilot, modal, _results):
            lines = str(modal.query_one("#of-start-files", Static).render()).splitlines()
            assert len(lines) == 200 + (more is not None)
            assert lines[-1] == (more or "✎ f199.ttl")

    _run(scenario)


def test_several_files_and_no_answer_yet_ask_for_the_metamodel_with_none_last() -> None:
    from ster.tui.open_choice import FolderPlan

    plan = FolderPlan((ROOT / "a.ttl", ROOT / "b.ttl"), asked=False)

    async def scenario() -> None:
        async with _folder_chooser(plan) as (app, pilot, modal, _results):
            modal.query_one("#of-all", Button).press()
            await pilot.pause()
            meta = modal.query_one("#of-meta-list")
            assert [str(meta.get_option_at_index(i).prompt) for i in range(meta.option_count)] == [
                "a.ttl",
                "b.ttl",
                "None: there is no metamodel file",
            ]
            assert meta.highlighted == _NONE_ROW_INDEX  # no earlier choice
            assert modal.query_one("#of-box").has_class("-meta")
            assert not modal.query_one("#of-box").has_class("-start")
            assert app.focused is meta

    _run(scenario)


def test_the_metamodel_chosen_before_is_the_row_the_question_starts_on() -> None:
    from ster.tui.open_choice import FolderPlan

    plan = FolderPlan((ROOT / "a.ttl", ROOT / "b.ttl"), metamodel=ROOT / "b.ttl", asked=False)

    async def scenario() -> None:
        async with _folder_chooser(plan) as (_app, pilot, modal, _results):
            modal.query_one("#of-all", Button).press()
            await pilot.pause()
            assert modal.query_one("#of-meta-list").highlighted == 1

    _run(scenario)


@pytest.mark.parametrize(
    ("row", "metamodel"),
    [(1, ROOT / "b.ttl"), (_NONE_ROW_INDEX, None)],  # the second file, and the "None" row
)
def test_the_metamodel_answer_is_kept_and_the_folder_opens_with_it(
    row: int, metamodel: Path | None
) -> None:
    from ster.tui.open_choice import FolderPlan

    plan = FolderPlan((ROOT / "a.ttl", ROOT / "b.ttl"), asked=False)
    kept: list = []
    handed: list = []

    async def scenario() -> None:
        async with _folder_chooser(plan, kept=kept, choices=handed) as (
            _app,
            pilot,
            modal,
            results,
        ):
            modal.query_one("#of-all", Button).press()
            await pilot.pause()
            meta = modal.query_one("#of-meta-list")
            meta.highlighted = row
            meta.action_select()
            await pilot.pause()
            assert (kept, handed) == ([(ROOT, metamodel)], [(ROOT, metamodel)])
            assert results == [OpenChoice(ROOT / "first.ttl")]

    _run(scenario)


@pytest.mark.parametrize(
    "plan_args",
    [
        {"files": (ROOT / "a.ttl",), "asked": False},  # one file: nothing to choose between
        {"files": (ROOT / "a.ttl", ROOT / "b.ttl"), "asked": True, "metamodel": ROOT / "b.ttl"},
    ],
)
def test_a_single_file_or_an_answered_question_opens_straight_away(plan_args: dict) -> None:
    from ster.tui.open_choice import FolderPlan

    handed: list = []

    async def scenario() -> None:
        async with _folder_chooser(FolderPlan(**plan_args), choices=handed) as (
            _app,
            pilot,
            modal,
            results,
        ):
            modal.query_one("#of-all", Button).press()
            await pilot.pause()
            assert handed == [(ROOT, plan_args.get("metamodel"))]
            assert results == [OpenChoice(ROOT / "first.ttl")]

    _run(scenario)


def test_going_back_from_the_metamodel_question_shows_the_folder_again() -> None:
    from ster.tui.open_choice import FolderPlan

    plan = FolderPlan((ROOT / "a.ttl", ROOT / "b.ttl"), asked=False)

    async def scenario() -> None:
        async with _folder_chooser(plan) as (_app, pilot, modal, results):
            modal.query_one("#of-all", Button).press()
            await pilot.pause()
            modal.query_one("#of-meta-back", Button).press()
            await pilot.pause()
            box = modal.query_one("#of-box")
            assert (box.has_class("-start"), box.has_class("-meta")) == (True, False)
            assert results == []

    _run(scenario)


def test_escape_goes_back_from_the_question_and_then_leaves() -> None:
    from ster.tui.open_choice import FolderPlan

    plan = FolderPlan((ROOT / "a.ttl", ROOT / "b.ttl"), asked=False)

    async def scenario() -> None:
        async with _folder_chooser(plan) as (_app, pilot, modal, results):
            modal.query_one("#of-all", Button).press()
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause()
            assert modal.query_one("#of-box").has_class("-start")
            await pilot.press("escape")
            await pilot.pause()
            assert results == [None]

    _run(scenario)


def test_picking_files_shows_the_tree_and_using_a_folder_offers_it_as_a_whole(
    tmp_path: Path,
) -> None:
    from ster.tui.open_choice import FolderPlan

    plan = FolderPlan((ROOT / "a.ttl",))

    async def scenario() -> None:
        async with _folder_chooser(plan) as (app, pilot, modal, _results):
            modal.query_one("#of-pick", Button).press()
            await pilot.pause()
            assert not modal.query_one("#of-box").has_class("-start")
            assert app.focused is modal.query_one("#of-tree", RdfTree)
            modal.query_one("#of-use-folder", Button).press()
            await pilot.pause()
            assert modal.query_one("#of-box").has_class("-start")

    _run(scenario)


def test_the_folder_and_metamodel_steps_are_composed_with_their_widgets(tmp_path: Path) -> None:
    from textual.containers import Vertical, VerticalScroll
    from textual.widgets import OptionList

    folder = _folder(tmp_path)

    async def scenario() -> None:
        async with _chooser(folder, []) as (_app, _pilot, modal):
            box = modal.query_one("#of-box")
            assert [child.id for child in box.children if child.id] == [
                "of-start",
                "of-meta",
                "of-browse",
                "of-context",
            ]
            assert isinstance(modal.query_one("#of-start-scroll"), VerticalScroll)
            assert isinstance(modal.query_one("#of-meta-list"), OptionList)
            assert isinstance(modal.query_one("#of-start"), Vertical)
            assert str(modal.query_one("#of-start-folder", Static).render()) == ""
            assert str(modal.query_one("#of-start-files", Static).render()) == ""
            assert str(modal.query_one("#of-meta-title", Static).render()) == (
                "Is there a metamodel file? It is read first, and wins when two files define"
                " the same thing."
            )
            assert len(modal.query(".of-buttons")) == _BUTTON_ROWS

    _run(scenario)
