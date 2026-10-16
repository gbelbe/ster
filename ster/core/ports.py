"""Ports — the interfaces the core depends on, injected by each adapter.

The service decides *what* must happen; adapters supply *how*. Keeping these as
Protocols lets the curses TUI, the HTTP API, and tests inject different
implementations (real persistence, fakes, etc.) without the core knowing.

Only :class:`Persistence` is needed for the first slice; ``VersionControl`` and
``EventSink`` join when the ``_save_file`` fan-out is extracted (Phase 4).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from ..model import Taxonomy
from ..validator import ValidationIssue


class Persistence(Protocol):
    """Durably write a taxonomy to a file (implementations must be atomic)."""

    def save(self, taxonomy: Taxonomy, path: Path) -> None: ...


class Validator(Protocol):
    """Return the consistency issues found in *taxonomy* (read-only)."""

    def check(self, taxonomy: Taxonomy) -> tuple[ValidationIssue, ...]: ...


class Workspace(Protocol):
    """The minimal authority the service reads/swaps taxonomies through."""

    taxonomies: dict[Path, Taxonomy]


class ViewerServer(Protocol):
    """The local server that serves the graph, map and timeline pages beside a front-end.

    A front-end asks it where it listens, whether it is up, starts it, and hands it a model to
    show. The front-end never names the implementation: the composition root installs one.
    """

    def address(self) -> tuple[str, int]:
        """The (url, port) this process's server answers on: the port actually bound, once started."""

    def bound_port(self) -> int | None:
        """The port the background server listens on, None when it has none."""

    def is_running(self) -> bool:
        """True while this process's background server exists, serving or still starting."""

    def is_serving(self) -> bool:
        """True once the server is bound and answering."""

    def start_background(
        self,
        taxonomy: Any,
        file_path: Path | None = None,
        *,
        html_renderer: Callable[..., str] | None = None,
        on_change: Callable[[], None] | None = None,
        fallback_ports: int = 0,
    ) -> bool:
        """Start the server on a daemon thread; True once it is serving."""

    def push_taxonomy(self, taxonomy: Any) -> None:
        """Replace the model the open pages show."""

    def publish_working_file(self, taxonomy: Any, file_path: Path, context: list[Path]) -> None:
        """Tell the running server which working file, and which context files, it now serves."""
