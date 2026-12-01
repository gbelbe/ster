"""Modal to choose what to open: a whole folder, or single files.

``push_screen(OpenFilesModal(start), callback)`` dismisses with an :class:`OpenChoice` — the files to open and
which of them may be edited — or ``None`` on cancel.

0. *The folder*: it opens on *start* listing every RDF file under it, and one button opens them all, editable
   except those locked last time. The first time, and only when the folder holds several files, it asks which
   is the metamodel file (read first), or none; the answer is kept for the project.
1. *Open a file*: "Pick files…" browses from *start* and chooses the one file to edit. Only folders worth
   looking in and the files ster reads as RDF are listed, so the tree is never longer than what can be opened.
2. *Context*: asked only when that file's folder holds other RDF files. What was ticked beside the file last
   time is ticked again. A ticked file is read-only unless ``e`` marks it editable too.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Final

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.widgets import Button, DirectoryTree, OptionList, SelectionList, Static, Tree
from textual.widgets.option_list import Option
from textual.widgets.selection_list import Selection

from ster.rdf_files import is_rdf_file, rdf_files_in

from .hint_bar import Hint
from .modal import ModalBase
from .open_choice import FolderPlan, OpenChoice, context_offered, offered

_CANCEL: Final = "cancel"
_CONTEXT_STEP: Final = "-context"  # on the box while the second question is showing
_START_STEP: Final = "-start"  # on the box while the folder is shown
_META_STEP: Final = "-meta"  # on the box while the metamodel question is showing
_ALL: Final = "#of-all"
_META_LIST: Final = "#of-meta-list"
_START_FILES: Final = "#of-start-files"
_START_FOLDER: Final = "#of-start-folder"
_BOX: Final = "#of-box"
_TREE: Final = "#of-tree"
_OPEN: Final = "#of-open"
_CONTEXT_LIST: Final = "#of-context-list"

_CSS: Final = """
#of-box { width: 80%; }
#of-browse, #of-context { height: auto; }  /* a Vertical fills its parent by default: fit the content */
#of-folder { color: $text-muted; }
#of-tree { height: 18; border: round $primary; margin: 1 0; }
#of-context, #of-start, #of-meta { display: none; }
#of-start, #of-meta { height: auto; }
#of-box.-context #of-context { display: block; }
#of-box.-context #of-browse { display: none; }
#of-box.-start #of-start, #of-box.-meta #of-meta { display: block; }
#of-box.-start #of-browse, #of-box.-meta #of-browse { display: none; }
#of-start-scroll { height: auto; max-height: 18; border: round $primary; margin: 1 0; padding: 0 1; }
#of-meta-list { height: auto; max-height: 18; margin: 1 0; }
#of-start-folder, #of-meta-title { color: $text-muted; }
#of-context-title { margin: 1 0; }
#of-context-list { height: auto; max-height: 18; margin-bottom: 1; }
.of-buttons { height: auto; }
.of-buttons Button { width: auto; margin-right: 2; }
"""


def _nothing_remembered(_first: Path) -> list[Path]:
    return []


def _no_plan(_folder: Path) -> FolderPlan:
    """Without a project to ask, nothing is offered as a folder: the chooser starts on its file tree."""
    return FolderPlan()


def _nothing_kept(_folder: Path, _metamodel: Path | None) -> None:
    return None


def _no_folder_choice(_folder: Path, _metamodel: Path | None) -> OpenChoice | None:
    return None


_NONE_ROW: Final = "None: there is no metamodel file"
_LISTED_AT_MOST: Final = 200  # a folder of thousands of files is summarised, not listed


class RdfTree(DirectoryTree):
    """A directory tree that lists only what the chooser offers."""

    def filter_paths(self, paths: Iterable[Path]) -> Iterable[Path]:  # noqa: V105  # Textual calls it while it builds the tree
        return [path for path in paths if offered(path)]


def context_title(first: Path) -> str:
    """What the second step says: which file is edited, and what is asked about the others."""
    return (
        f"{first.name} is editable. Tick the files to read beside it (read-only);"
        " press e to let ster edit one of them too:"
    )


_EDITABLE_MARK: Final = "  (editable)"


class OpenFilesModal(ModalBase[OpenChoice | None]):
    """Browse from *start*, choose the file to edit, then the files to read beside it."""

    DEFAULT_CSS = _CSS  # noqa: V107  # Textual reads it

    BINDINGS = [
        Binding("escape", _CANCEL, "Back or cancel"),
        Binding("e", "toggle_editable", "Editable too"),
    ]

    def __init__(
        self,
        start: Path,
        remembered: Callable[[Path], list[Path]] = _nothing_remembered,
        remembered_editable: Callable[[Path], list[Path]] = _nothing_remembered,
        *,
        plan: Callable[[Path], FolderPlan] = _no_plan,
        remember_metamodel: Callable[[Path, Path | None], None] = _nothing_kept,
        folder_choice: Callable[[Path, Path | None], OpenChoice | None] = _no_folder_choice,
    ) -> None:
        super().__init__()
        self._plan_of = plan
        self._remember_metamodel = remember_metamodel
        self._folder_choice = folder_choice
        self._folder = start  # the folder offered as a whole
        self._plan = FolderPlan()
        self._start = start
        self._remembered = remembered
        self._remembered_editable = remembered_editable
        self._highlighted: Path | None = None  # the file the tree's cursor is on, when it is one
        self._editable: Path | None = None  # the file chosen in the first step
        self._offered: list[Path] = []  # the files the second step lists, in order
        self._editable_too: set[Path] = set()  # the offered files marked editable with ``e``

    def compose(self) -> ComposeResult:
        with Vertical(id="of-box", classes="modal-box"):
            with Vertical(id="of-start"):
                yield Static("", id="of-start-folder")
                with VerticalScroll(id="of-start-scroll"):
                    yield Static("", id="of-start-files")
                with Horizontal(classes="of-buttons"):
                    yield Button("Open all", id="of-all", variant="primary")
                    yield Button("Pick files…", id="of-pick")
                    yield Button("Cancel", id="of-start-cancel")
            with Vertical(id="of-meta"):
                yield Static(
                    "Is there a metamodel file? It is read first, and wins when two files define"
                    " the same thing.",
                    id="of-meta-title",
                )
                yield OptionList(id="of-meta-list")
                with Horizontal(classes="of-buttons"):
                    yield Button("Back", id="of-meta-back")
            with Vertical(id="of-browse"):
                yield Static(str(self._start), id="of-folder")
                yield RdfTree(self._start, id="of-tree")
                with Horizontal(classes="of-buttons"):
                    yield Button("Open", id="of-open", variant="primary", disabled=True)
                    yield Button("Up one folder", id="of-up")
                    yield Button("Use this folder", id="of-use-folder")
                    yield Button("Cancel", id="of-cancel")
            with Vertical(id="of-context"):
                yield Static("", id="of-context-title")
                yield SelectionList[Path](id="of-context-list")
                with Horizontal(classes="of-buttons"):
                    yield Button("Open", id="of-context-open", variant="primary")
                    yield Button("Back", id="of-back")

    def footer_hints(self) -> list[Hint]:
        return [Hint("esc", "back or cancel", _CANCEL)]

    # The type only narrows the widget for mypy; the selector is what finds it.
    def _button(self, selector: str) -> Button:
        return self.query_one(selector, Button)  # pragma: no mutate

    def _static(self, selector: str) -> Static:
        return self.query_one(selector, Static)  # pragma: no mutate

    def _options(self, selector: str) -> OptionList:
        return self.query_one(selector, OptionList)  # pragma: no mutate

    def _tree(self) -> RdfTree:
        return self.query_one(_TREE, RdfTree)  # pragma: no mutate

    def on_mount(self) -> None:  # noqa: V105  # Textual calls it when the screen mounts
        self.query_one(_BOX).border_title = "Open files"
        if not self._show_folder(self._start):
            self._tree().focus()  # nothing to open as a whole: the file tree

    # ── the folder, opened as a whole ────────────────────────────────────────

    def _show_folder(self, folder: Path) -> bool:
        """Show *folder* with the files it holds; False (and nothing shown) when it holds none."""
        plan = self._plan_of(folder)
        if not plan.files:
            return False
        self._folder, self._plan = folder, plan
        locked = set(plan.locked)
        rows = [
            f"{'🔒' if path in locked else '✎'} {path.relative_to(folder).as_posix()}"
            for path in plan.files[:_LISTED_AT_MOST]
        ]
        if len(plan.files) > _LISTED_AT_MOST:
            rows.append(f"… and {len(plan.files) - _LISTED_AT_MOST} more")
        self._static(_START_FOLDER).update(str(folder))
        self._static(_START_FILES).update("\n".join(rows))
        self._button(_ALL).label = f"Open all {len(plan.files)}"
        box = self.query_one(_BOX)
        box.remove_class(_META_STEP)
        box.add_class(_START_STEP)
        self._button(_ALL).focus()
        return True

    @on(Button.Pressed, _ALL)  # noqa: V105  # Textual dispatches it for the button named here
    def _open_all(self) -> None:
        """Open every file; the first time, and with several files, ask which is the metamodel file."""
        if len(self._plan.files) > 1 and not self._plan.asked:
            self._show_metamodel_question()
        else:
            self._open_folder(self._plan.metamodel)

    def _show_metamodel_question(self) -> None:
        choices = self._options(_META_LIST)
        choices.clear_options()
        choices.add_options(
            [
                *(Option(path.relative_to(self._folder).as_posix()) for path in self._plan.files),
                Option(_NONE_ROW),
            ]
        )
        box = self.query_one(_BOX)
        box.remove_class(_START_STEP)
        box.add_class(_META_STEP)
        choices.highlighted = (
            self._plan.files.index(self._plan.metamodel)
            if self._plan.metamodel in self._plan.files
            else len(self._plan.files)
        )
        choices.focus()

    @on(OptionList.OptionSelected, _META_LIST)  # noqa: V105  # Textual dispatches it for the list named here
    def _metamodel_chosen(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        index = event.option_index
        metamodel = self._plan.files[index] if index < len(self._plan.files) else None
        self._remember_metamodel(self._folder, metamodel)
        self._open_folder(metamodel)

    def _open_folder(self, metamodel: Path | None) -> None:
        choice = self._folder_choice(self._folder, metamodel)
        if choice is not None:
            self.dismiss(choice)

    @on(Button.Pressed, "#of-meta-back")  # noqa: V105  # Textual dispatches it for the button named here
    def _meta_back(self) -> None:
        self._show_folder(self._folder)

    @on(Button.Pressed, "#of-pick")  # noqa: V105  # Textual dispatches it for the button named here
    def _pick_files(self) -> None:
        self.query_one(_BOX).remove_class(_START_STEP)
        self._tree().focus()

    @on(Button.Pressed, "#of-use-folder")  # noqa: V105  # Textual dispatches it for the button named here
    def _use_folder(self) -> None:
        """The folder the tree is on becomes the one offered as a whole, if it holds any RDF file."""
        self._show_folder(Path(self._tree().path))

    # ── first step: the file to edit ─────────────────────────────────────────

    @on(Tree.NodeSelected)  # noqa: V105  # Textual dispatches it for the messages named here
    @on(Tree.NodeExpanded)
    @on(Tree.NodeCollapsed)
    def _keep_the_trees_messages(self, event: Message) -> None:
        """The app reads every tree message as one of its ontology rows; these are folders and files."""
        event.stop()

    @on(Tree.NodeHighlighted)  # noqa: V105  # Textual dispatches it for the message named here
    def _highlighted_changed(self, event: Tree.NodeHighlighted) -> None:
        event.stop()  # kept from the app, like the others
        entry = event.node.data
        path = Path(entry.path) if entry is not None else None
        self._highlighted = path if path is not None and is_rdf_file(path) else None
        self.query_one(_OPEN, Button).disabled = self._highlighted is None

    @on(DirectoryTree.FileSelected)  # noqa: V105  # Textual dispatches it for the message named here
    def _file_selected(self, event: DirectoryTree.FileSelected) -> None:
        event.stop()
        self._choose(Path(event.path))

    @on(Button.Pressed, "#of-up")  # noqa: V105  # Textual dispatches it for the button named here
    def _up(self) -> None:
        tree = self.query_one(_TREE, RdfTree)
        parent = Path(tree.path).parent
        tree.path = parent
        self.query_one("#of-folder", Static).update(str(parent))
        self._highlighted = None
        self.query_one(_OPEN, Button).disabled = True

    @on(Button.Pressed, _OPEN)
    def _open(self) -> None:
        if self._highlighted is not None:
            self._choose(self._highlighted)

    def _choose(self, editable: Path) -> None:
        """*editable* is the file to edit: ask about the others, or open it alone when there are none."""
        self._offered = context_offered(
            editable, rdf_files_in(editable.parent), self._remembered(editable)
        )
        if not self._offered:
            self.dismiss(OpenChoice(editable))
            return
        self._editable = editable
        self._show_context_step(editable)

    # ── second step: the files read beside it ────────────────────────────────

    def _show_context_step(self, editable: Path) -> None:
        self._editable_too = set(self._remembered_editable(editable)) & set(self._offered)
        self._fill_choices(editable, set(self._remembered(editable)) | self._editable_too)
        self.query_one("#of-context-title", Static).update(context_title(editable))
        self.query_one(_BOX).add_class(_CONTEXT_STEP)
        self.query_one(_CONTEXT_LIST, SelectionList).focus()

    def _fill_choices(self, editable: Path, ticked: set[Path]) -> None:
        """List the offered files, those in *ticked* ticked, those marked editable saying so."""
        choices = self.query_one(
            _CONTEXT_LIST, SelectionList
        )  # pragma: no mutate  # the type only narrows it for mypy
        choices.clear_options()
        choices.add_options(
            [Selection(self._label(path, editable), path, path in ticked) for path in self._offered]
        )

    def _label(self, path: Path, editable: Path) -> str:
        """The file's name, with its folder when it is not beside the one being edited."""
        name = path.name if path.parent == editable.parent else str(path)
        return name + (_EDITABLE_MARK if path in self._editable_too else "")

    def action_toggle_editable(self) -> None:  # noqa: V105  # Textual calls it for the e binding
        """``e`` on the second step: the file under the cursor may be edited too, or is read-only again."""
        if self._editable is None or not self.query_one(_BOX).has_class(_CONTEXT_STEP):
            return
        choices = self.query_one(_CONTEXT_LIST, SelectionList)
        row = choices.highlighted
        if row is None:
            return
        path = self._offered[row]
        self._editable_too ^= {path}
        ticked = set(choices.selected)
        if path in self._editable_too:
            ticked.add(path)  # a file to edit is a file to read
        self._fill_choices(self._editable, ticked)
        choices.highlighted = row

    @on(Button.Pressed, "#of-context-open")  # noqa: V105  # Textual dispatches it for the button named here
    def _open_with_context(self) -> None:
        assert self._editable is not None  # the second step only shows after a file was chosen
        ticked = set(self.query_one(_CONTEXT_LIST, SelectionList).selected)
        context = tuple(p for p in self._offered if p in ticked)
        self.dismiss(
            OpenChoice(
                self._editable, context, tuple(p for p in context if p in self._editable_too)
            )
        )

    @on(Button.Pressed, "#of-back")  # noqa: V105  # Textual dispatches it for the button named here
    def _back(self) -> None:
        self.query_one(_BOX).remove_class(_CONTEXT_STEP)
        self.query_one(_TREE, RdfTree).focus()

    # ── leaving ──────────────────────────────────────────────────────────────

    @on(Button.Pressed, "#of-cancel")
    @on(Button.Pressed, "#of-start-cancel")
    def action_cancel(self) -> None:
        """Esc goes back from the second question, and leaves from the first screen."""
        box = self.query_one(_BOX)
        if box.has_class(_CONTEXT_STEP):
            self._back()
        elif box.has_class(_META_STEP):
            self._meta_back()
        else:
            self.dismiss(None)
