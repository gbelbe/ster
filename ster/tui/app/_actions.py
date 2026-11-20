"""Miscellaneous top-level key bindings: help screen, copy-to-clipboard, opening the map/query views, and expand/collapse-all."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final, Literal

from textual.widgets import Tree

from ... import link_opener
from .. import agent
from ..detail_view import DetailRow
from ..help_screen import HelpScreen
from ..source_view import SourceView
from ._constants import _TREE_SELECTOR
from ._state import _AppState
from ._tree_widget import OntologyTree

if TYPE_CHECKING:  # pragma: no cover - typing only
    import rdflib


# Textual's own severity name, spelled once: three notifications in this module
# use it and the duplicate-literal rule counts the third as drift. Typed as the
# literal rather than as str, because notify() takes a Literal and a widened
# constant silently stops satisfying it.
_WARNING: Final[Literal["warning"]] = "warning"
AGENT_SERVER_WAIT_S: Final = (
    20.0  # how long the key waits for ster's own server, which starts beside the browser
)


_COPIED_PREVIEW = 60  # characters of the copied text echoed in the toast


class _ActionsMixin(_AppState):  # noqa: V102  # the app mixes it in
    """Mixin: miscellaneous top-level key bindings: help screen, copy-to-clipboard, opening the map/query views, and expand/collapse-all."""

    def action_open_query(self) -> None:  # noqa: V105  # Textual binds the action by name
        """Open the SPARQL query workspace over the live taxonomy. On close, make sure the
        browser behind it is painted (it may have been deferred when we opened into query)."""
        from ..query_screen import QueryScreen

        self.push_screen(
            QueryScreen(self.tax, self._path), lambda _result: self._ensure_browser_ready()
        )

    def action_help(self) -> None:  # noqa: V105
        """Open the keys-and-actions help overlay."""
        self.push_screen(HelpScreen())

    # ── The OS clipboard seam ────────────────────────────────────────────────
    # Textual's own widgets copy through App.copy_to_clipboard, which writes
    # OSC 52 and nothing else — and its docstring says plainly that this "does
    # not work on macOS Terminal". So Ctrl+C inside a modal reached Input's
    # copy, emitted an escape sequence Terminal.app discards, and put nothing
    # on the clipboard, while ster's own action_copy (which does call pbcopy)
    # never ran because the widget had already handled the key.
    #
    # Overriding the two App members every widget goes through fixes the lot at
    # once — Input, TextArea, screen text selection, DataTable — instead of
    # racing each widget's bindings.

    def copy_to_clipboard(self, text: str) -> None:
        """Textual's OSC 52, plus the local clipboard for terminals that ignore it."""
        super().copy_to_clipboard(text)  # type: ignore[misc]
        from ...clipboard import copy_to_system_clipboard  # noqa: PLC0415

        copy_to_system_clipboard(text)

    @property  # noqa: V106  # the actions read it
    def clipboard(self) -> str:
        """What a paste should insert: the OS clipboard, else what Textual holds.

        ``App.clipboard`` records only what was copied inside the app, so a
        paste served from it cannot see anything copied from a browser, an
        editor, or another terminal. Reading the real clipboard is what makes
        Ctrl+V mean the same thing here as everywhere else.
        """
        from ...clipboard import paste_from_system_clipboard  # noqa: PLC0415

        system = paste_from_system_clipboard()
        return system if system is not None else str(self._clipboard)

    def action_copy(self) -> None:  # noqa: V105  # Textual binds the action by name
        """Ctrl+C / Cmd+C: copy the current text selection, or — with nothing selected — the
        value under the focus (a tree node's URI, or a detail row's value). Copies to the
        system clipboard (OSC 52, so it works over SSH too) and confirms with a toast."""
        text = self.screen.get_selected_text() or self._focused_copy_value()
        if not text:
            return
        # OSC 52 reaches the *client* clipboard over SSH; the local OS clipboard
        # covers terminals that ignore it. Shared with copy-on-select.
        local = self._copy_text(text)
        shown = text if len(text) <= _COPIED_PREVIEW else text[: _COPIED_PREVIEW - 3] + "…"
        where = "" if local else "  (OSC 52 — enable clipboard access in your terminal)"
        self.notify(f"Copied: {shown}{where}", timeout=3)

    def _focused_copy_value(self) -> str | None:
        """The value worth copying under the focus: a detail row's value, or a tree node's
        URI (sentinels / headers have no copyable value)."""
        focused = self.focused
        if isinstance(focused, DetailRow):
            return focused.field.value or None
        if isinstance(focused, SourceView):
            # The whole entity, not a row: the pane's unit is the statement block,
            # and pasting half a Turtle document is never what was wanted.
            return focused.text or None
        if isinstance(focused, OntologyTree):
            node = focused.cursor_node
            data = node.data if node is not None else None
            if isinstance(data, str) and data.startswith(
                (
                    "http://",  # NOSONAR - scheme prefix, not a URL
                    "https://",
                )
            ):
                return data
        return None

    def action_open_map(self) -> None:  # noqa: V105  # Textual binds the action by name
        """The 'm' shortcut: map the selection, or everything that carries coordinates.

        A view, not a mutation. Three answers, in order.

        A file with no geography at all gets a warning and no window. An empty
        map is not an answer — it reads as a broken feature, and the reader
        cannot tell it apart from one that failed to load.

        A selection that can be put on a map opens focused on it. "Can be" is
        read through what it is linked to, not only what it carries: a brand
        holds no coordinates and its stores hold them all.

        A selection that reaches nothing placeable still opens the whole map,
        saying so. Refusing there would be worse than the map the reader asked
        for, and the file does have something to show.
        """
        from ster.tui.graphs import current as graphs  # noqa: PLC0415
        from ster.tui.view_catalog import current as views  # noqa: PLC0415

        from .. import query as _query

        problem = _query.ensure_server(self.tax, self._path)
        if problem:
            self.notify(problem, severity=_WARNING)
            return

        # The session as one graph, not the file on disk: the same view the map
        # itself is built from, so what the reader is told matches what opens.
        graph = graphs().full_graph(self.tax)
        if not views().has_any("map", graph):
            self.notify(
                "Nothing in this file can be put on a map — no coordinates and no shapes.",
                severity=_WARNING,
            )
            return

        focus = self._focus_target("map", graph, "has nothing on the map")
        url = _query.map_url("", focus)  # empty query → the server builds one
        if not link_opener.current().open(url, "Map"):
            self.notify(link_opener.current().refused("the map"), severity=_WARNING)
            return
        self.notify(link_opener.current().opened("Map", url))

    def action_open_timeline(self) -> None:  # noqa: V105  # Textual binds the action by name
        """The 't' shortcut: put the selection on a time axis, or the whole file.

        The same three answers as :meth:`action_open_map`, and deliberately the
        same shape: a file with no dates gets a warning and no window, a
        selection that reaches something dated opens focused on it, and one that
        reaches nothing still opens the whole frieze rather than refusing.

        "Reaches" is read through what points at the selection, not only what it
        carries: a procedure holds no date of its own and its events hold them
        all.
        """
        from ster.tui.graphs import current as graphs  # noqa: PLC0415
        from ster.tui.view_catalog import current as views  # noqa: PLC0415

        from .. import query as _query

        problem = _query.ensure_server(self.tax, self._path)
        if problem:
            self.notify(problem, severity=_WARNING)
            return

        graph = graphs().full_graph(self.tax)
        if not views().has_any("timeline", graph):
            self.notify(
                "Nothing in this file can be put on a timeline — no dates.",
                severity=_WARNING,
            )
            return

        focus = self._focus_target("timeline", graph, "has no dates")
        url = _query.timeline_url("", focus)  # empty query → the server builds one
        if not link_opener.current().open(url, "Timeline"):
            self.notify(link_opener.current().refused("the timeline"), severity=_WARNING)
            return
        self.notify(link_opener.current().opened("Timeline", url))

    def action_open_agent(self) -> None:  # noqa: V105
        """The 'a' shortcut: open the talk-to-graph page for this file's folder in the browser.

        A session with no file (a SPARQL endpoint) uses the current folder, where its query traces already go.

        Only bound while the plugin is on. The page starts in its own process the first time and is found again after
        that. Without a usable agent it still opens, in its read-only mode: the history of earlier answers.

        Waiting for ster's server and starting the page take seconds, so they run on a worker: the key answers at once
        ("Opening the agent page…"), the TUI stays alive, and pressing it again meanwhile does not start a second page.
        """
        if self._opening_agent:
            self.notify("Still opening the agent page — one moment.")
            return
        self._opening_agent = True
        self.notify("Opening the agent page…")
        self.run_worker(
            self._open_agent_worker, thread=True, name="ster-open-agent", group="open-agent"
        )

    def _open_agent_worker(self) -> None:
        """Off the UI thread: say how it went once ster's server is up and the page answers."""
        try:
            message, severity = self._open_agent_page()
        except Exception as exc:  # noqa: BLE001  # the key must report a failure, never swallow it
            message, severity = f"Couldn't open the agent page: {exc}", _WARNING
        self.call_from_thread(self._agent_page_done, message, severity)

    def _agent_page_done(self, message: str, severity: str | None) -> None:
        self._opening_agent = False
        self.notify(message, severity=severity)  # type: ignore[arg-type]

    def _open_agent_page(self) -> tuple[str, str | None]:
        """Start or find the page and open it; the message to show, and its severity."""
        from ster.tui.viewer_server import current  # noqa: PLC0415

        from .. import query as _query

        if not _query.wait_for_server(AGENT_SERVER_WAIT_S):
            return _query.server_unavailable_reason("the agent page"), _WARNING
        url, port = current().address()
        address, why = agent.current().page_url(self._path, url, port)
        if address is None:
            return why or "Couldn't start the agent page.", _WARNING
        if not link_opener.current().open(address, "Agent"):
            return link_opener.current().refused("the agent page"), _WARNING
        return link_opener.current().opened("Agent page", address), None

    def _focus_target(self, view: str, graph: rdflib.Graph, why_not: str) -> str | None:
        """The selected entity, when it can put anything on *view*.

        Returns None, and says why, when the selection reaches nothing the view could draw, so the caller opens
        the whole view rather than a blank one.
        """
        from ster.tui.view_catalog import current  # noqa: PLC0415

        uri = self._detail_uri
        if not uri:
            return None
        if current().reaches(view, graph, uri):
            return uri
        self.notify(f"{uri.rsplit('#', 1)[-1]} {why_not} — showing the whole file.")
        return None

    def _active_tree(self) -> Tree:
        """The tree the expand/collapse shortcuts act on: whichever pane is focused
        (unified, ontology, or properties), falling back to the unified main tree."""
        focused = self.focused
        for tree_id in ("#ont-tree", "#prop-tree"):
            if focused is self.query_one(tree_id, Tree):
                return focused  # type: ignore[return-value]
        return self.query_one(_TREE_SELECTOR, Tree)

    def _focus_main_tree(self) -> None:  # noqa: V105  # the context menu calls it
        """Return focus to the main pane the user was last in (unified or ontology) —
        e.g. after closing the context menu or stepping left out of the detail pane."""
        self.query_one(f"#{self._active_main_tree_id}", Tree).focus()

    def action_expand_all(self) -> None:  # noqa: V105  # Textual binds the action by name
        self._active_tree().root.expand_all()

    def action_collapse_all(self) -> None:  # noqa: V105  # Textual binds the action by name
        for child in self._active_tree().root.children:
            child.collapse_all()
