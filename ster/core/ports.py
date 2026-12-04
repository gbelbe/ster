"""Ports — the interfaces the core depends on, injected by each adapter.

The service decides *what* must happen; adapters supply *how*. Keeping these as
Protocols lets the curses TUI, the HTTP API, and tests inject different
implementations (real persistence, fakes, etc.) without the core knowing.

Only :class:`Persistence` is needed for the first slice; ``VersionControl`` and
``EventSink`` join when the ``_save_file`` fan-out is extracted (Phase 4).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Protocol

from ..model import Taxonomy
from ..validator import ValidationIssue

Progress = Callable[[int, str], None]
# What a session that is not a file hands the front-end: call it (off the UI thread, with a
# progress callback or None) for the model and an optional notice to show once it is up.
SourceLoader = Callable[[Progress | None], tuple[Taxonomy, str | None]]


class Persistence(Protocol):  # noqa: V102  # adapters implement it
    """Durably write a taxonomy to a file (implementations must be atomic)."""

    def save(self, taxonomy: Taxonomy, path: Path) -> None: ...  # noqa: V105  # adapters implement it


class TaxonomyRepository(Persistence, Protocol):  # noqa: V102  # adapters implement it
    """Where taxonomies are read from and written to: the core never names a file, a format or a cache.

    It extends :class:`Persistence`, so one repository serves both the service that writes and the front-end that
    opens. The file adapter lives in ``ster.store``; an in-memory one stands in for it in tests.
    """

    def load(  # noqa: V105  # adapters implement it
        self,
        path: Path,  # noqa: V107  # adapters implement it
        progress: Callable[[int, str], None] | None = None,  # noqa: V107  # adapters implement it
        context: list[Path] | None = None,  # noqa: V107  # adapters implement it
        unlock: Sequence[Path] = (),  # noqa: V107  # adapters implement it
    ) -> Taxonomy:
        """The taxonomy at *path*, with the *context* files merged in, read-only unless named in *unlock*; *progress* hears (percent, step)."""


class TaxonomyGraphs(Protocol):  # noqa: V102  # adapters implement it
    """The RDF graphs a front-end shows or queries, built from the taxonomy it holds in memory."""

    def graph(self, taxonomy: Taxonomy) -> Any: ...  # noqa: V105  # adapters implement it

    def full_graph(self, taxonomy: Taxonomy) -> Any: ...  # noqa: V105  # adapters implement it


class FileActivity(Protocol):  # noqa: V102  # adapters implement it
    """How much a file has been edited, from its history, for a front-end's overview."""

    def of(self, path: Path) -> dict[str, Any] | None: ...  # noqa: V105  # adapters implement it


class ProjectTools(Protocol):  # noqa: V102  # adapters implement it
    """The housekeeping a front-end offers on the file in front of the person: copy it, clean up, set up CI.

    Each call returns the sentence to show the person, and raises ``ValueError`` (with a sentence) when it cannot.
    """

    def save_copy(self, source: Path, destination: Path) -> str: ...  # noqa: V105  # adapters implement it

    def clear_saved_graphs(self) -> str: ...  # noqa: V105  # adapters implement it

    def create_ci_workflow(self, folder: Path) -> str: ...  # noqa: V105  # adapters implement it


class Validator(Protocol):  # noqa: V102  # adapters implement it
    """Return the consistency issues found in *taxonomy* (read-only)."""

    def check(self, taxonomy: Taxonomy) -> tuple[ValidationIssue, ...]: ...  # noqa: V105  # adapters implement it


class Workspace(Protocol):  # noqa: V102  # adapters implement it
    """The minimal authority the service reads/swaps taxonomies through."""

    taxonomies: dict[Path, Taxonomy]  # noqa: V107  # the service reads it


PORT_FREE: Final = "free"  # the port is usable (it was free, or the old server was closed)  # noqa: V107  # adapters implement it
PORT_REUSE: Final = "reuse"  # a suitable server is already up at ``PortClaim.url``  # noqa: V107  # adapters implement it
PORT_BLOCKED: Final = "blocked"  # not ours to free, or declined; ``PortClaim.message`` says why  # noqa: V107  # adapters implement it


HOLDER_SERVER: Final = "server"  # a ``ster serve``: a view, safe to replace  # noqa: V107  # adapters implement it
HOLDER_EDITOR: Final = "editor"  # an interactive ster session: someone is working in it  # noqa: V107  # adapters implement it
HOLDER_FOREIGN: Final = "foreign"  # not ster at all: never ours to close  # noqa: V107  # adapters implement it


@dataclass(frozen=True)
class PortHolder:
    """The process sitting on the server's port: who it is, what it is, and what to tell the reader about it."""

    pid: int  # noqa: V107  # adapters implement it
    command: str  # noqa: V107  # adapters implement it
    kind: str  # HOLDER_SERVER, HOLDER_EDITOR or HOLDER_FOREIGN  # noqa: V107  # adapters implement it
    message: str  # a clause, read after a caller's own prefix such as "Couldn't open the graph: "  # noqa: V107  # adapters implement it


@dataclass(frozen=True)
class PortClaim:
    """What claiming the server's port came to. *message* is a clause: the caller adds the framing."""

    outcome: str  # noqa: V107  # adapters implement it
    message: str = ""  # noqa: V107  # adapters implement it
    url: str = ""  # noqa: V107  # adapters implement it


class ViewerServer(Protocol):  # noqa: V102  # adapters implement it
    """The local server that serves the graph, map and timeline pages beside a front-end.

    A front-end asks it where it listens, whether it is up, starts it, and hands it a model to
    show. The front-end never names the implementation: the composition root installs one.
    """

    def address(self) -> tuple[str, int]:  # noqa: V105  # adapters implement it
        """The (url, port) this process's server answers on: the port actually bound, once started."""

    def bound_port(self) -> int | None:  # noqa: V105  # adapters implement it
        """The port the background server listens on, None when it has none."""

    def is_running(self) -> bool:  # noqa: V105  # adapters implement it
        """True while this process's background server exists, serving or still starting."""

    def is_serving(self) -> bool:  # noqa: V105  # adapters implement it
        """True once the server is bound and answering."""

    def start_background(  # noqa: V105  # adapters implement it
        self,
        taxonomy: Any,  # noqa: V107  # the port's signature
        file_path: Path | None = None,  # noqa: V107  # the port's signature
        *,
        html_renderer: Callable[..., str] | None = None,  # noqa: V107  # the port's signature
        on_change: Callable[[], None] | None = None,  # noqa: V107  # the port's signature
        fallback_ports: int = 0,  # noqa: V107  # the port's signature
    ) -> bool:
        """Start the server on a daemon thread; True once it is serving."""

    def holder(self) -> PortHolder | None:  # noqa: V105  # adapters implement it
        """The process holding the configured port, None when it is free or the holder cannot be named."""

    def release(self, holder: PortHolder) -> bool:  # noqa: V105  # adapters implement it
        """Close *holder* and wait for the port to free; True once it can be bound."""

    def ensure_running(self, taxonomy: Any, file_path: Path | None) -> str:  # noqa: V105  # adapters implement it
        """Make sure a server shows *taxonomy*, resolving a held port if it is ours to; "" on success, else why not."""

    def open_graph(self, taxonomy: Any, file_path: Path | None, focus: str | None = None) -> str:  # noqa: V105  # adapters implement it
        """Open the graph page in the browser, focused on *focus* when given; its address.

        Raises RuntimeError, with the reason, when no server can be had.
        """

    def claim(  # noqa: V105  # adapters implement it
        self, file_path: Path | None, confirm: Callable[[str], bool] | None = None
    ) -> PortClaim:
        """Make the server's port usable for *file_path*, if it is ours to: free, reuse the server there, or blocked.

        *confirm* is asked before an existing ``ster serve`` is closed; None closes it without asking. An
        interactive session or a foreign process is never closed either way.
        """

    def page_renderer(self, file_path: Path | None) -> Callable[..., str]:  # noqa: V105  # adapters implement it
        """The renderer of the graph page the server serves at ``/`` for *file_path*, loaded on its first call."""

    def push_taxonomy(self, taxonomy: Any, changed: Sequence[str] = ()) -> None:  # noqa: V105  # adapters implement it
        """Replace the model the open pages show; *changed* names the files another program changed, which the pages say."""

    def publish_session(self, taxonomy: Any, file_path: Path, context: list[Path]) -> None:  # noqa: V105  # adapters implement it
        """Tell the running server which first file, and which context files, it now serves (the taxonomy says which are unlocked)."""


class ViewCatalog(Protocol):  # noqa: V102  # adapters implement it
    """The views a front-end may offer beside the editor: what each can show, and where it opens.

    A view is named (``map``, ``timeline``, ``graph``). The front-end asks whether a view has anything to draw
    for the session or a result, whether a selection reaches something it can draw, and where the view opens; it
    never names the module that draws it. The composition root installs the catalog it has: with no viz
    installed that is one with no views, so the editor offers none.
    """

    def names(self) -> list[str]:  # noqa: V105  # adapters implement it
        """The views on offer, empty when none is installed."""

    def count(self, view: str, graph: Any, result: Any) -> int:  # noqa: V105  # adapters implement it
        """How many rows of *result* *view* can draw: 0 when it cannot draw it."""

    def has_any(self, view: str, graph: Any) -> bool:  # noqa: V105  # adapters implement it
        """True when the session's *graph* holds anything *view* could draw."""

    def reaches(self, view: str, graph: Any, uri: str) -> bool:  # noqa: V105  # adapters implement it
        """True when *uri*, or what stands over it, is something *view* could draw."""

    def url(self, view: str, sparql: str, focus: str | None = None) -> str:  # noqa: V105  # adapters implement it
        """Where *view* opens on the running server, carrying *sparql* and, when given, the entity to focus."""


class LintGate(Protocol):  # noqa: V102  # adapters implement it
    """The lint as the command line uses it: a check to run on files, and a way to have its answer ready.

    The commands (``ster lint``, the commit gate, opening a file) ask for it through this port and never name the
    program behind it. The composition root installs one.
    """

    def commit_check(  # noqa: V105  # adapters implement it
        self,
        fail_on: str | None = None,  # noqa: V107  # the port's signature
        project: Path | None = None,  # noqa: V107  # the port's signature
    ) -> Any:
        """A check with ``run(files)``: None when the lint is not there, else what it found (``blocks()``, ``show()``).

        *fail_on* is the lowest severity that blocks (default: the configured one); *project* is a folder whose
        ``onto-ci.yml`` gives the rules (default: the person's own configuration).
        """

    def prewarm(self, path: Path) -> None:  # noqa: V105  # adapters implement it
        """Run the lint on *path* ahead of time, so the screen that needs it finds it cached; never raises."""


@dataclass(frozen=True)
class EndpointChoice:
    """What the person typed in the form: the address, a named graph (empty for the default one), a header."""

    url: str
    graph: str = ""
    header: str = ""


class EndpointRefused(Exception):  # noqa: N818  # a refusal, worded for the person, not an error
    """A choice that cannot be opened; the message says why, in words for the form."""


class EndpointSessions(Protocol):  # noqa: V102  # the endpoint client implements it
    """What the TUI needs to switch a session to a SPARQL endpoint: what is recent, what is refused, the session."""

    def recent(self) -> list[str]:  # noqa: V105  # the endpoint client implements it
        """The endpoints that loaded properly before, newest first."""

    def refusal(self, choice: EndpointChoice) -> str | None:  # noqa: V105  # the endpoint client implements it
        """Why *choice* cannot be opened, in words for the form; None when it can. Nothing is sent."""

    def session(self, choice: EndpointChoice) -> tuple[SourceLoader, str]:  # noqa: V105  # the endpoint client implements it
        """The loader that reads *choice* and the name to show for it; :class:`EndpointRefused` when it cannot."""


class EditorLauncher(Protocol):  # noqa: V102  # adapters implement it
    """Opens the interactive editor on something and returns when the person quits.

    The command line asks for the editor through this port and never names the terminal UI, so it can
    run where there is no terminal UI (a web server, a script). The composition root installs one.
    """

    def open_file(  # noqa: V105  # adapters implement it
        self,
        path: Path | None,
        source: str | None = None,  # noqa: V107  # the port's signature
        lang: str = "en",  # noqa: V107  # the port's signature
        context: list[Path] | None = None,  # noqa: V107  # the port's signature
    ) -> Taxonomy | None:
        """Edit the file at *path*; the taxonomy as left, None when the file did not load.

        With no *path* the editor asks which files to open; the taxonomy as left carries the file
        chosen (``file_path``), and None comes back when none was.

        *context* names files merged in read-only, so the connected graph is on screen while only
        *path* can be edited.
        """

    def open_endpoint(self, source: Any, lang: str = "en") -> None:  # noqa: V105  # adapters implement it
        """Browse a SPARQL endpoint's snapshot, read-only."""

    def open_history(self, history: Any) -> None:  # noqa: V105  # adapters implement it
        """Show the semantic history of one file."""
