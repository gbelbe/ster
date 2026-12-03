"""App startup/shutdown lifecycle: __init__ state setup, progressive taxonomy loading (background workers), tree/browser initialization staging, and mount/unmount hooks."""

from __future__ import annotations

import threading
from functools import partial
from pathlib import Path
from typing import Final

from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.css.query import NoMatches
from textual.timer import Timer
from textual.widget import Widget
from textual.widgets import ContentSwitcher, Footer, Header, Static, Tree
from textual.widgets._header import HeaderIcon, HeaderTitle
from textual.widgets.tree import TreeNode

from ster import file_stamps
from ster.core.ports import Progress, SourceLoader
from ster.metadata_coverage import MetaProp
from ster.model import Taxonomy
from ster.nav.logic import DetailField
from ster.session_files import opening

from .. import data, detail
from ..context_menu import ContextMenu
from ..detail_view import DetailView
from ..menu_bar import MenuBar, MenuDrop
from ..source_view import SourceView
from ..theme import STER_THEME
from ..working_file_chip import WorkingFileChip, WorkingFileMenu
from ._constants import (
    _DETAIL_SELECTOR,
    _LARGE_TAXONOMY_THRESHOLD,
    _LOADING_SELECTOR,
    _ONTOLOGY_TREE_SELECTOR,
    _PROPERTY_TREE_SELECTOR,
    _TREE_SELECTOR,
)
from ._helpers import _context_server_notice, _start_context_server
from ._loading_quips import QUIP_EVERY, quip_for
from ._state import _AppState
from ._tree_widget import OntologyTree
from ._turtle import walking_turtle

_LIT_PREPARING: Final = "Preparing"
_REFETCH: Final = "refetch"  # the busy-overlay job and the worker group of a re-fetch


class StaticHeader(Header):
    """The app header, minus Textual's click-to-expand.

    ``Header._on_click`` toggles a "tall" class that reveals the sub-title. ster
    sets no sub-title, so a click only opened a blank strip and shoved the layout
    down — an affordance that looks like it does something and does not. Taps did
    the same, being delivered as clicks.

    Overriding the handler is *not* enough on its own. Textual dispatches a
    message to every matching handler down the MRO, not just the most derived
    one, so ``Header._on_click`` still ran after this one and toggled the class
    back. The walk stops only when a handler prevents the default, which is what
    this does — and why the override takes the event that ``Header`` itself
    declares without.
    """

    def _on_click(self, event: events.Click) -> None:  # type: ignore[override]
        """Swallow the click: there is nothing to expand into."""
        event.prevent_default()  # stops the MRO walk before Header's toggle

    def compose(self) -> ComposeResult:
        """Icon, title, and the working-file chip where the clock would sit.

        ``Header`` docks a ``HeaderClockSpace`` right to reserve the corner for a
        clock ster never shows. The chip takes that reservation, which is why
        the header can gain a control without gaining a row.
        """
        yield HeaderIcon().data_bind(Header.icon)
        yield HeaderTitle()
        yield WorkingFileChip(id="working-file")


class _LifecycleMixin(_AppState):  # pylint: disable=too-many-instance-attributes  # noqa: V102  # the app's whole startup state, set in one place
    """Mixin: app startup/shutdown lifecycle: __init__ state setup, progressive taxonomy loading (background workers), tree/browser initialization staging, and mount/unmount hooks."""

    def __init__(  # noqa: PLR0913  # the constructor's own arguments, passed through
        self,
        taxonomy: Taxonomy | None,
        source: str = "ontology",
        lang: str = "en",
        path: Path | None = None,
        progressive_startup: bool = False,
        context: list[Path] | None = None,
        loader: SourceLoader | None = None,
    ) -> None:
        super().__init__()
        self._init_loading_state(taxonomy, path, progressive_startup, context, loader)
        self._init_model_state(taxonomy, source, lang, path)
        self._init_view_state()
        self._init_lint_state()
        self._init_row_menu_state()
        self._init_save_state()

    def _init_loading_state(
        self,
        taxonomy: Taxonomy | None,
        path: Path | None,
        progressive_startup: bool,
        context: list[Path] | None,
        loader: SourceLoader | None,
    ) -> None:
        """Where the model comes from, and how far loading has got."""
        # Where the model comes from when it is not a file (a SPARQL endpoint): called
        # off the UI thread, with a progress callback, and re-called by "re-fetch".
        self._loader = loader
        # Files merged in read-only: the tree locks their rows and save excludes
        # them, so the whole graph is visible while one file stays editable.
        # Not `_context`: Textual's DOMNode already owns that name, and shadowing
        # it with a list breaks every reactive watcher on the app.
        self._context_files = context
        # context files the person may edit too: what was chosen beside this file last time
        self._last_edited_file: Path | None = None  # where the last new entity was placed
        self._unlocked_files: list[Path] = (
            list(opening(path, context).unlocked) if path and context else []
        )
        self._progressive_startup = progressive_startup or taxonomy is None
        self._loading = self._progressive_startup
        # Nothing to read and nowhere to read it from: the person is asked which file to open.
        self._needs_file = taxonomy is None and path is None and loader is None
        self._loading_from_file = taxonomy is None and not self._needs_file
        self._loading_spinner_frame = 0
        self._opening_agent = False
        self._loading_spinner_ticks = 0
        self._loading_step: tuple[str, int, str] | None = None
        self._loading_spinner_timer: Timer | None = None
        self._context_server_started = False
        self._browser_mounted = False
        self._loaded_successfully = taxonomy is not None
        self._browser_ready = False  # overview shown + first lint computed + tree recoloured

    def _init_model_state(
        self,
        taxonomy: Taxonomy | None,
        source: str,
        lang: str,
        path: Path | None,
    ) -> None:
        """The theme, the model, and what is configured for the file."""
        self.register_theme(STER_THEME)  # available alongside every built-in theme
        from ster.nav.prefs import _load_prefs

        self.theme = _load_prefs().get("theme") or "solarized-light"  # saved pref, else default
        self.tax = taxonomy or Taxonomy()
        lang = self._lang_for(path, lang)
        self.lang = lang
        self.source = source
        self._path = path
        self.configured_langs = self._load_configured_langs(path, lang)
        self.metadata_props = self._load_metadata_props()  # ontology-metadata catalog
        self.entity_metadata_props = self._load_entity_metadata_props()  # entity-metadata catalog
        self._configure_taxonomy_state(taxonomy, path, lang)

    def _init_view_state(self) -> None:
        """The tree, the detail pane and the panes around them."""
        self._uri_nodes: dict[str, TreeNode] = {}
        self._deferred_individuals: dict[int, tuple[TreeNode, list[str]]] = {}
        self._deferred_tree_nodes: dict[int, tuple[TreeNode, str, bool]] = {}
        self._individuals_by_class: dict[str, list[str]] = {}
        self._untyped_individuals: list[str] = []
        self._detail_text = ""  # last-rendered detail markup (handy for tests)
        self._detail_uri: str | None = None  # entity currently shown in the detail pane
        # The right pane's source face: whether it is the one showing, and the
        # session graph its text is cut from (built on first use, not at startup).
        self._source_showing: bool = False
        self._source_graph_cache: object | None = None
        self._source_provenance_cache: object | None = None
        self._source_lines_cache: dict = {}
        self._active_main_tree_id = "tree"  # last-focused main pane: "tree" (unified) or "ont-tree"
        self._detail_source_pid = (
            "tree"  # the pane Tab/→ crossed from; Escape in detail returns here
        )
        self._detail_source_uri: str | None = None  # the tree item Tab in the detail toggles to
        self._entered_pid: str | None = (
            None  # the pane currently entered (item layer); None = panel layer
        )
        self._folded_panels: set[str] = set()  # left panes folded to their title bar
        self._activity_cache: dict | None = None  # lazily-computed git activity (per session)
        self._activity_computed = False
        self._coverage_cache: tuple | None = (
            None  # (taxonomy, key, coverage); see _metadata_coverage
        )
        self._pending_show: tuple | None = None  # a detail draw waiting for the cursor to stop
        self._show_timer = None
        self._last_highlight = 0.0

    def _init_lint_state(self) -> None:
        """The semanticlint result and the indexes read from it."""
        # Semanticlint result (counts, issues) + a uri→worst-severity index for O(1)
        # per-entity lookups (icon colours, detail annotations). Recomputed in the
        # background after edits when the plugin is active.
        self._lint_cache: tuple[dict, list] | None = None
        self._lint_computed = False
        self._lint_index: dict[str, str] = {}
        self._lint_issues: dict[str, list[dict]] = {}  # uri → its issues (drives hover tooltip)
        self._lint_icons_on = False  # cached (plugin + 'icons' feature on)
        self._lint_detail_on = False  # cached (plugin + 'detail' feature on)
        self._lint_quality_on = False  # cached (plugin + 'quality_block' feature on)
        self._overview_quality_on = True  # overview Quality & Coverage group visible

    def _init_row_menu_state(self) -> None:
        """The detail row whose menu is open."""
        # The value row whose Edit/Delete submenu is open (set while it is shown).
        self._row_menu_field: DetailField | None = None
        self._row_menu_delete: DetailField | None = None
        self._row_menu_goto: str | None = None  # nav target for the row menu's "Go to" item
        self._row_menu_origin: Widget | None = None  # row to refocus after the submenu

    def _init_save_state(self) -> None:
        """Background saving, the busy indicator and the focus to restore."""
        # Persist off the UI thread (the slow part of an edit); the lock serialises writes
        # and each save writes the latest authority, so the disk converges to it.
        self._save_lock = threading.Lock()
        self._save_dirty = False
        self._stamps: file_stamps.FileStamps | None = (
            None  # what the open files held when last looked at
        )
        self._watch_timer: Timer | None = None  # the poll of the open files, once started
        self._reloading = False  # a changed file is being read again
        self._lint_timer: Timer | None = None  # debounce handle for the heavy re-lint
        self._activities: dict[str, str] = {}  # running background jobs → label (Saving/Checking)
        self._busy_timer: Timer | None = None  # spinner animation handle
        self._spinner_frame = 0
        # The detail row (by field key) that was being edited, so focus lands back on it
        # after a mutation rebuilds the pane — not on the first row / tree.
        self._pending_focus_key: str | None = None
        # A scan-on-open fix ran under the Problems modal; rebuild the panes on close.
        self._dirty_after_fix = False

    @staticmethod
    def _lang_for(path: Path | None, lang: str) -> str:
        """The display language saved for *path*, else *lang*."""
        if path is None:
            return lang
        from ster.nav.prefs import _load_lang_pref

        return _load_lang_pref(path) or lang

    def _configure_taxonomy_state(
        self, taxonomy: Taxonomy | None, path: Path | None, lang: str
    ) -> None:
        """Set load, persistence, search and navigation state for the initial taxonomy."""
        self._navigation_index_built = taxonomy is not None and not self.tax.owl_individuals
        self._service = self._make_service(self.tax, path) if taxonomy is not None else None
        self._defer_search_rows = (
            taxonomy is not None and self._entity_count(taxonomy) > _LARGE_TAXONOMY_THRESHOLD
        )
        if taxonomy is None or self._defer_search_rows:
            self.search_rows = []
        else:
            self.search_rows = data.search_rows(self.tax, lang)

    def _load_metadata_props(self) -> list[MetaProp]:
        """The configured ontology-metadata predicate catalog (built-in defaults
        when the user has never customised it)."""
        from ster.nav.logic import default_annotation_catalog
        from ster.nav.prefs import load_metadata_props

        return load_metadata_props() or default_annotation_catalog()

    def _load_entity_metadata_props(self) -> list[MetaProp]:
        """The configured entity-metadata predicate catalog (built-in defaults when
        the user has never customised it)."""
        from ster.nav.logic import default_entity_annotation_catalog
        from ster.nav.prefs import load_entity_metadata_props

        return load_entity_metadata_props() or default_entity_annotation_catalog()

    def _load_configured_langs(self, path: Path | None, lang: str) -> list[str]:
        """Per-file configured languages, defaulting to the display language."""
        if path is None:
            return [lang]
        from ster.nav.prefs import load_configured_langs

        return load_configured_langs(path) or [lang]

    @staticmethod
    def _entity_count(taxonomy: Taxonomy) -> int:
        return sum(
            len(getattr(taxonomy, name))
            for name in ("owl_classes", "owl_individuals", "owl_properties", "concepts")
        )

    def _start_search_rows_worker(self) -> None:
        """Build the large command-palette index after the first UI frame."""
        if not self._defer_search_rows:
            return
        self.run_worker(
            partial(self._search_rows_worker, self.tax, self.lang),
            thread=True,
            exclusive=True,
            group="search-rows",
            name="ster-search-rows",
        )

    def _search_rows_worker(self, taxonomy: Taxonomy, lang: str) -> None:
        rows = data.search_rows(taxonomy, lang)
        self.call_from_thread(self._set_search_rows, taxonomy, lang, rows)

    def _set_search_rows(
        self, taxonomy: Taxonomy, lang: str, rows: list[tuple[str, str, str]]
    ) -> None:
        if self.tax is taxonomy and self.lang == lang:
            self.search_rows = rows

    def _refresh_search_rows(self) -> None:
        """Refresh the command-palette index without blocking large-taxonomy edits."""
        self._defer_search_rows = self._entity_count(self.tax) > _LARGE_TAXONOMY_THRESHOLD
        if self._defer_search_rows:
            self.search_rows = []
            self._start_search_rows_worker()
        else:
            self.search_rows = data.search_rows(self.tax, self.lang)

    def _load_taxonomy_worker(self) -> None:
        """Load the source (a file, or the loader) away from Textual's event loop."""

        def progress(percent: int, message: str) -> None:
            self.call_from_thread(self._set_loading_progress, "Loading", percent, message)

        try:
            taxonomy, notice = self._read_source(progress)
        except Exception as exc:  # noqa: BLE001 — loading errors belong in the TUI
            self.call_from_thread(self._show_load_error, exc)
            return
        self.call_from_thread(self._finish_loading, taxonomy)
        if notice:
            self.call_from_thread(self.notify, notice, severity="warning")

    def _read_source(self, progress: Progress | None) -> tuple[Taxonomy, str | None]:
        """The model from its source, and an optional notice to show once it is up."""
        if self._loader is not None:
            return self._loader(progress)
        if self._path is None:
            raise ValueError("No taxonomy file was given.")
        from ..repository import current

        return current().load(
            self._path,
            progress=progress,
            context=self._context_files,
            unlock=self._unlocked_files,
        ), None

    def action_refetch(self) -> None:
        """Ask the source again (a SPARQL endpoint) and swap the fresh model in."""
        if self._loader is None:
            self.notify("This session reads a file; there is nothing to re-fetch.")
            return
        self.run_worker(
            self._refetch_worker, thread=True, exclusive=True, group=_REFETCH, name="ster-refetch"
        )

    def _refetch_worker(self) -> None:
        """Re-run the loader off the UI thread; a failure keeps what is on screen."""
        self.call_from_thread(self._begin_activity, _REFETCH, "Fetching from the endpoint")
        try:
            taxonomy, notice = self._read_source(None)
            index = data.individual_index(taxonomy, self.lang)
        except Exception as exc:  # noqa: BLE001 — the old data stays; say why
            self.call_from_thread(self.notify, f"Re-fetch failed: {exc}", severity="error")
            return
        finally:
            self.call_from_thread(self._end_activity, _REFETCH)
        self.call_from_thread(self._apply_refetched, taxonomy, index, notice)

    def _apply_refetched(self, taxonomy: Taxonomy, index, notice: str | None) -> None:  # type: ignore[no-untyped-def]
        """Swap in the re-fetched model, repaint, and update any live graph/map server."""
        self.tax = taxonomy
        self._individuals_by_class, self._untyped_individuals = index
        self._navigation_index_built = True
        self._refresh_for_new_model()
        self._show(detail.OVERVIEW_URI)
        try:
            from ster.tui.viewer_server import current  # noqa: PLC0415

            current().push_taxonomy(taxonomy)  # the open graph, map and timeline follow
        except Exception:  # noqa: BLE001 — a view of the old data is not worth failing for
            pass
        self.notify(
            notice or "Re-fetched from the endpoint.",
            severity="warning" if notice else "information",
        )

    def _finish_loading(self, taxonomy: Taxonomy) -> None:
        """Install the loaded model and replace the loading message in this app."""
        self.tax = taxonomy
        self._loaded_successfully = True
        self._service = self._make_service(taxonomy, self._path)
        self._ensure_context_server()  # not after the browser is built: MCP and the agent page wait on it
        self._defer_search_rows = self._entity_count(taxonomy) > _LARGE_TAXONOMY_THRESHOLD
        self.search_rows = [] if self._defer_search_rows else data.search_rows(taxonomy, self.lang)
        self._set_loading_progress(_LIT_PREPARING, 0, "Building navigation index")
        self.run_worker(
            partial(self._prepare_navigation_worker, taxonomy, self.lang),
            thread=True,
            exclusive=True,
            group="navigation-index",
            name="ster-navigation-index",
        )

    def _prepare_navigation_worker(self, taxonomy: Taxonomy, lang: str) -> None:
        self.call_from_thread(
            self._set_loading_progress, _LIT_PREPARING, 20, "Indexing individuals"
        )
        index = data.individual_index(taxonomy, lang)
        self.call_from_thread(self._navigation_index_ready, taxonomy, index)

    def _navigation_index_ready(
        self, taxonomy: Taxonomy, index: tuple[dict[str, list[str]], list[str]]
    ) -> None:
        if self.tax is not taxonomy:
            return
        self._individuals_by_class, self._untyped_individuals = index
        self._navigation_index_built = True
        if self._browser_mounted:
            self._set_loading_progress(_LIT_PREPARING, 80, "Building browser")
        else:
            self._set_loading_progress(_LIT_PREPARING, 60, "Building browser")
        self._mount_browser()
        self.call_after_refresh(self._initialize_browser)

    def _show_load_error(self, exc: Exception) -> None:
        """Keep the app open with a readable load failure instead of a blank terminal."""
        self._loading = False
        if self._loading_spinner_timer is not None:
            self._loading_spinner_timer.stop()
            self._loading_spinner_timer = None
        self._set_loading_message(f"Unable to load {self.source}: {exc}\n\nPress q to quit.")

    def _set_loading_message(self, message: str) -> None:
        self._loading_step = None  # a message of its own: the step the spinner would redraw is gone
        try:
            self.query_one(_LOADING_SELECTOR, Static).update(message)
        except NoMatches:
            pass

    def _set_loading_progress(self, phase: str, percent: int, message: str) -> None:
        """Render a phase percentage while the loader still covers the browser."""
        self._paint_loading_step((phase, percent, message))

    def _paint_loading_step(self, step: tuple[str, int, str]) -> None:
        """The spinner, the phase and its percentage, the step's message, and a line of commentary that rolls on."""
        phase, percent, message = step
        quip = quip_for(message, self._loading_spinner_ticks // QUIP_EVERY)
        turtle = walking_turtle(self._loading_spinner_frame, percent)
        self._set_loading_message(f"{turtle}\n\n{phase} {percent}%\n{message}\n{quip}")
        self._loading_step = step  # after the message, which forgets it

    def _opening_loading_text(self) -> str:
        """What the loading screen says before the first progress report, and the step it keeps repainting."""
        self._loading_step = (f"Loading {self.source}...", 0, "Starting")
        phase, percent, message = self._loading_step
        return f"{walking_turtle(0, percent)}\n\n{phase} {percent}%\n{message}"

    def _advance_loading_spinner(self) -> None:
        """Animate the loader independently of the coarse phase percentage."""
        if not self._loading:
            return
        self._loading_spinner_frame += 1
        self._loading_spinner_ticks += 1
        if self._loading_step is not None:
            self._paint_loading_step(self._loading_step)

    def _mount_browser(self) -> None:
        """Mark the browser widgets as available; they are composed from the start."""
        if self._browser_mounted:
            return
        self._browser_mounted = True

    def _ensure_context_server(self) -> None:
        """Start the API server on its own thread, once."""
        if self._context_server_started:
            return
        self._context_server_started = True
        threading.Thread(
            target=self._start_context_server_and_report,
            daemon=True,
            name="ster-context-server",
        ).start()

    def _start_context_server_and_report(self) -> None:
        """Start the API server (on a worker thread), then say so if the port was taken."""
        notice = _context_server_notice(_start_context_server(self.tax, self._path), self._path)
        if notice is not None:
            message, severity = notice
            self.call_from_thread(self.notify, message, severity=severity)

    def _initialize_browser(self) -> None:
        """Start browser work after its widgets have had a chance to paint."""
        if not self._browser_mounted or self._browser_ready:
            return
        if not self._progressive_startup:
            self._initialize_browser_direct()
            return
        self._set_loading_progress(_LIT_PREPARING, 75, "Configuring browser")
        self._ensure_context_server()
        for tree in self.query(Tree):
            tree.show_root = False  # noqa: V101  # Textual reads it when the tree draws
            tree.guide_depth = 3  # noqa: V101  # Textual reads it when the tree draws
        self._sync_lint_features()
        if not self._navigation_index_built:
            self._set_loading_progress(_LIT_PREPARING, 78, "Indexing individuals")
            self.run_worker(
                partial(self._prepare_navigation_worker, self.tax, self.lang),
                thread=True,
                exclusive=True,
                group="navigation-index",
                name="ster-navigation-index",
            )
            return
        self.call_after_refresh(self._build_property_tree_stage)

    def _initialize_browser_direct(self) -> None:
        """Keep the historical synchronous path for callers with a ready taxonomy."""
        threading.Thread(
            target=self._start_context_server_and_report,
            daemon=True,
            name="ster-context-server",
        ).start()
        for tree in self.query(Tree):
            tree.show_root = False  # noqa: V101  # Textual reads it when the tree draws
            tree.guide_depth = 3  # noqa: V101  # Textual reads it when the tree draws
        self._sync_lint_features()
        if self.tax.owl_individuals and not self._individuals_by_class:
            self._individuals_by_class, self._untyped_individuals = data.individual_index(
                self.tax, self.lang
            )
        self._navigation_index_built = True
        self._build_prop_tree(self.query_one(_PROPERTY_TREE_SELECTOR, Tree))
        self._folded_panels = self._default_folded()
        self._build_main_trees()
        self._start_search_rows_worker()
        self._present_browser()

    def _present_browser(self) -> None:
        """Title the panes, focus the main tree and schedule the first paint.

        The tail both ways of finishing browser start-up share, kept in one place so
        the two cannot drift (a pane titled in one path and not the other).
        """
        self.query_one(_TREE_SELECTOR, Tree).border_title = "Mixed SKOS/OWL"
        self.query_one(_ONTOLOGY_TREE_SELECTOR, Tree).border_title = "Ontology"
        self.query_one(_PROPERTY_TREE_SELECTOR, Tree).border_title = "Properties"
        self.query_one(_DETAIL_SELECTOR, DetailView).border_title = "Details"
        self.query_one(_TREE_SELECTOR, Tree).focus()
        self.call_after_refresh(self._initial_show)
        self._update_lang_indicator()

    def _build_property_tree_stage(self) -> None:
        """Build the small property pane in its own UI turn."""
        if not self._browser_mounted or self._browser_ready:
            return
        self._set_loading_progress(_LIT_PREPARING, 84, "Building properties")
        self._build_prop_tree(self.query_one(_PROPERTY_TREE_SELECTOR, Tree))
        self._folded_panels = self._default_folded()
        self.call_after_refresh(self._build_main_tree_stage)

    def _build_main_tree_stage(self) -> None:
        """Build the main panes in a separate UI turn."""
        if not self._browser_mounted or self._browser_ready:
            return
        self._set_loading_progress(_LIT_PREPARING, 92, "Building browser tree")
        self._deferred_individuals.clear()
        self._deferred_tree_nodes.clear()
        self._build_unified_tree(self.query_one(_TREE_SELECTOR, Tree))
        self.call_after_refresh(self._build_ontology_tree_stage)

    def _build_ontology_tree_stage(self) -> None:
        """Build the ontology pane after the unified pane can render."""
        if not self._browser_mounted or self._browser_ready:
            return
        self._set_loading_progress(_LIT_PREPARING, 95, "Building ontology tree")
        self._build_ontology_tree(self.query_one(_ONTOLOGY_TREE_SELECTOR, Tree))
        self._apply_layout()
        self.call_after_refresh(self._finish_browser_initialization)

    def _finish_browser_initialization(self) -> None:
        """Finish labels and focus after the tree has had a chance to render."""
        if not self._browser_mounted or self._browser_ready:
            return
        self._set_loading_progress(_LIT_PREPARING, 98, "Finalizing browser")
        self._start_search_rows_worker()
        self._present_browser()
        self._set_loading_progress(_LIT_PREPARING, 100, "Ready")
        self._loading = False
        loading = self.query(_LOADING_SELECTOR)
        if loading:
            loading.first(Static).display = False
        if self._loading_spinner_timer is not None:
            self._loading_spinner_timer.stop()
            self._loading_spinner_timer = None

    def compose(self) -> ComposeResult:
        yield StaticHeader()
        yield MenuBar(id="menu-bar")
        with Horizontal(id="body"):
            if self._loading:
                yield Static(self._opening_loading_text(), id="loading")
            with Vertical(id="nav"):
                yield OntologyTree("unified", id="tree", classes="main-tree")
                yield OntologyTree("ontology", id="ont-tree", classes="main-tree")
                yield OntologyTree("properties", id="prop-tree")
            # One slot, two faces. ContentSwitcher keeps both mounted, so
            # toggling is instant and each keeps its own scroll position.
            with ContentSwitcher(initial="detail", id="right"):
                yield DetailView(id="detail")
                yield SourceView(id="source")
        yield Footer()
        yield Static("", id="lang-indicator")  # bottom-right status: selected language
        yield Static("", id="busy")  # bottom-left status: Saving… / Checking… spinner
        yield MenuDrop(id="menu-drop")  # hidden overlay; shown under a menu title
        yield ContextMenu(id="ctx-menu")  # hidden overlay; shown on right-click
        yield WorkingFileMenu(id="working-file-menu")  # hidden overlay; shown from the header chip

    def on_mount(self) -> None:  # noqa: V105
        from ster._version import __version__ as _version  # noqa: PLC0415

        # The filename lives in the working-file chip now; repeating it here
        # would spend the header's width saying the same thing twice, and the
        # chip is the copy that can be acted on.
        self.title = f"STER version {_version}"
        self._refresh_working_file_chip()
        if self._needs_file:
            self._ask_for_file()
            return
        self._start_spinner()
        if self._loading_from_file:
            self._start_load_worker()
            return
        self._mount_browser()
        self._initialize_browser()

    def _start_spinner(self) -> None:
        """Animate the loading screen, when this session loads progressively."""
        if self._progressive_startup:
            self._loading_spinner_timer = self.set_interval(0.12, self._advance_loading_spinner)

    def _start_load_worker(self) -> None:
        """Read the source off the UI thread; ``_finish_loading`` takes over when it is read."""
        self.run_worker(
            self._load_taxonomy_worker,
            thread=True,
            exclusive=True,
            group="taxonomy-load",
            name="ster-taxonomy-load",
        )

    def _initial_show(self) -> None:
        """First paint: the overview, then the lint-coloured tree."""
        self._ensure_browser_ready()

    def _ensure_browser_ready(self) -> None:
        """Show the overview (which computes the first lint result), then recolour the tree.
        Idempotent — the browser's first paint, deferred when we open into the query screen."""
        if self._browser_ready:
            return
        self._browser_ready = True
        self._show(detail.OVERVIEW_URI)
        if self._lint_icons_on:
            self._rebuild_tree()
        self.call_after_refresh(self._after_first_paint)

    def _after_first_paint(self) -> None:
        """A file ster modelled nothing from owns the screen: no lint scan behind it."""
        if not self._maybe_block_unreadable():
            self._maybe_scan_on_open()
        self._start_file_watch()

    def _reload_from_disk(self) -> None:
        """Re-parse the file and rebuild the browser around the new model.

        Declaring a missing type changes what the *parser* recognises, not just
        the model, so the entities it unlocks only exist after a second read —
        no other edit needs this. Deliberately synchronous: it runs once, on a
        button press, over a file whose browser is still empty.
        """
        from ..repository import current

        if self._path is None:
            return
        self._flush_save()
        self._swap_in_reloaded(
            current().load(self._path, context=self._context_files, unlock=self._unlocked_files)
        )

    def _swap_in_reloaded(self, taxonomy: Taxonomy, *, keep_detail: bool = False) -> None:
        """Make *taxonomy* (read again from the files) the model and rebuild the browser around it.

        *keep_detail* stays on the entity being shown when it is still there, instead of going back to the overview.
        """
        shown = self._detail_uri
        self.tax = taxonomy
        self._service = self._make_service(taxonomy, self._path)
        self._individuals_by_class, self._untyped_individuals = data.individual_index(
            taxonomy, self.lang
        )
        self._navigation_index_built = True
        self._refresh_for_new_model()
        keep = keep_detail and shown is not None and shown in self._uri_nodes
        self._show(shown if keep else detail.OVERVIEW_URI)

    def _refresh_for_new_model(self) -> None:
        """Repaint everything derived from ``self.tax`` after the model was swapped.

        The three steps every swap repeated — search rows, the lint result and the
        tree — in one place, so a swap cannot forget one (a stale tree beside a
        fresh model is the failure this guards against).
        """
        self._refresh_search_rows()
        self._invalidate_lint()
        self._rebuild_tree()

    def on_unmount(self) -> None:  # noqa: V105
        """Flush a pending background save when the app closes."""
        self._flush_save()
