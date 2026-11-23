"""What ``ster serve`` serves: a file, or a SPARQL endpoint kept live.

The server starts the same way for both (see :func:`ster.api_server.serve_target`); only these four things
differ, so each target answers them and nothing else does.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from .model import Taxonomy
from .sparql_endpoint import EndpointSource


class ServeTarget(Protocol):
    """A graph to serve: where it comes from, and whether it can be written back or watched."""

    @property
    def file_path(self) -> Path | None:
        """None: there is nothing to edit or save, so the API refuses edits."""
        ...

    @property
    def context(self) -> list[Path]: ...

    @property
    def base_dir(self) -> Path:
        """Where the project's own files (query traces) live."""
        ...

    @property
    def label(self) -> str:
        """One line for the banner."""
        ...

    def load(self) -> Taxonomy: ...

    def save(self, taxonomy: Taxonomy) -> None: ...

    def renderer(self) -> Any: ...  # the landing-page renderer, or None for an MCP-only server

    def watch(self, app: Any, loop: asyncio.AbstractEventLoop) -> None: ...


@dataclass(frozen=True)
class FileTarget:
    """An ontology file, with context files beside it. *file_path* is written, and so is any *unlock*ed context file."""

    file_path: Path
    context: list[Path] = field(default_factory=list)
    unlock: list[Path] = field(default_factory=list)  # the context files that may be edited too

    @property
    def base_dir(self) -> Path:
        return self.file_path.parent

    @property
    def label(self) -> str:
        return str(self.file_path)

    def load(self) -> Taxonomy:
        from .store import load  # noqa: PLC0415

        return load(self.file_path, context=self.context, unlock=self.unlock)

    def save(self, taxonomy: Taxonomy) -> None:
        from .store import save  # noqa: PLC0415

        save(taxonomy, self.file_path)

    def renderer(self) -> Any:
        from .viz_vowl import render_vowl_html  # noqa: PLC0415

        file_path = self.file_path

        def render(taxonomy: Any, root_uri: str | None, api_token: str, full: bool) -> str:
            return render_vowl_html(
                taxonomy, file_path, api_token=api_token, root_uri=root_uri, full=full
            )

        return render

    def watch(self, app: Any, loop: asyncio.AbstractEventLoop) -> None:
        from .api_server import _start_file_watcher  # noqa: PLC0415

        _start_file_watcher(self.file_path, app, loop, self.context)


@dataclass(frozen=True)
class EndpointTarget:
    """A SPARQL endpoint, live: its schema is the model and the agent's queries go to it. Nothing is written."""

    source: EndpointSource
    file_path: None = None
    context: list[Path] = field(default_factory=list)

    @property
    def base_dir(self) -> Path:
        return Path.cwd()

    @property
    def label(self) -> str:
        return f"{self.source.shown} (live)"

    def load(self) -> Taxonomy:
        """An empty session attached to the endpoint, once the endpoint has answered a bare question.

        Nothing is read in advance: each knowledge tool asks the endpoint what it needs on its first call, bounded
        and remembered. A refused login still stops the start; an endpoint that is slow does not delay it.
        """
        from .endpoint_probe import check_connection  # noqa: PLC0415
        from .live_source import attach_live_endpoint  # noqa: PLC0415
        from .model import Taxonomy  # noqa: PLC0415

        check_connection(self.source)
        taxonomy = Taxonomy()
        attach_live_endpoint(taxonomy, self.source)
        return taxonomy

    def save(self, taxonomy: Taxonomy) -> None:  # NOSONAR - interface
        return None  # file_path is None, so the API never reaches a save

    def renderer(self) -> Any:
        return None

    def watch(self, app: Any, loop: asyncio.AbstractEventLoop) -> None:  # NOSONAR - interface
        return None
