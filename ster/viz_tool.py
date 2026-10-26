"""The contract of a viz tool: what a tool declares, offers and mounts.

A viz tool (graph, map, timeline, charts) plays two roles, and the contract names them apart:

* **driven**: the platform asks the tool whether it can draw a result (:meth:`VizTool.offer`),
  from a :class:`~ster.result_profile.ResultProfile` and the request that carries the query;
* **driving**: the tool is given a :class:`PageHost` and mounts its pages and assets on it
  (:meth:`VizTool.mount`), so it never imports the web framework the host runs on.

A tool that needs data of its own (the timeline dates entities, the map places them) declares data routes with
:meth:`PageHost.api` and reads through the :class:`DataAccess` it is given.

The descriptor is data. The platform derives everything it can from it (the capabilities list,
the ``show_<view>`` MCP tool, the TUI action), so adding a tool means writing the tool, not
wiring it in. This module imports nothing of ster beyond the profile, so a tool built on it
drags in no TUI, MCP or editor model.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Protocol, runtime_checkable

from .result_profile import ResultProfile

if TYPE_CHECKING:
    from rdflib import Graph

ENTRY_POINT_GROUP: Final = "ster.viz_tools"
"""Where a tool declares itself: one entry point per tool, a callable that returns it."""

CONTRACT_VERSION: Final = 1
"""The version of this contract. A tool declares the one it targets; a mismatch is refused."""

_NAME = re.compile(r"[a-z][a-z0-9-]*")


@dataclass(frozen=True)
class ViewDescriptor:
    """What a tool is, as data.

    *name* is unique and appears in URLs (``/views/<name>``) and in the ``show_<view>`` tool name,
    so it is lower-case words joined by ``-``. *kind* is what the tool draws (``map``, ``graph``,
    ``timeline``, ``chart``): two tools of one kind are alternatives, and a setting picks between
    them. *parameters* is a JSON Schema of the options a caller may pass (dates, grouping, ...).
    """

    name: str
    kind: str
    label: str
    description: str = ""  # noqa: V107  # listed by the capabilities route
    parameters: Mapping[str, Any] = field(default_factory=lambda: {"type": "object"})
    contract_version: int = CONTRACT_VERSION

    def __post_init__(self) -> None:
        if not _NAME.fullmatch(self.name):
            raise ValueError(f"a view name is lower-case words joined by '-', not {self.name!r}")
        if not _NAME.fullmatch(self.kind):
            raise ValueError(f"a view kind is lower-case words joined by '-', not {self.kind!r}")
        if not self.label.strip():
            raise ValueError(f"the view {self.name!r} needs a label")


@dataclass(frozen=True)
class ViewRequest:
    """What a tool needs, beyond the profile, to answer :meth:`VizTool.offer`.

    *sparql* is the query the link must carry, *base_url* the address the caller reached the
    server on (never assumed to be localhost), *options* the parameters the caller passed.
    """

    sparql: str
    base_url: str
    options: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ViewOffer:
    """A view of a result: its URL and size, or the reason it cannot be drawn.

    Exactly one of *url* and *reason* is set, and the reason says what would fix it, because a
    refusal without a next step is the one that gets retried verbatim.
    """

    url: str | None = None
    reason: str | None = None
    count: int = 0

    def __post_init__(self) -> None:
        if (self.url is None) == (self.reason is None):
            raise ValueError("an offer is either a url or a reason, never both and never neither")

    @classmethod
    def link(cls, url: str, count: int) -> ViewOffer:
        return cls(url=url, count=count)

    @classmethod
    def refusal(cls, reason: str) -> ViewOffer:
        return cls(reason=reason)


class DataAccess(Protocol):
    """What a tool may read, handed in by the host with each call: the contract's read side.

    A tool never reaches for the session itself; it asks for the data here, so a host can serve it from a
    file, an endpoint or a fake.
    """

    def graph(self) -> Graph:
        """The session's data as one RDF graph. Look things up in it; never change it."""


@dataclass(frozen=True)
class PageRequest:
    """What a page handler receives: the query string, flattened, whether it is embedded, and the data it may read.

    *data* is there when the host has any to give; a page that primes itself from the graph (the timeline opened on
    one entity) uses it, and one that does not never looks.
    """

    query: Mapping[str, str]
    embed: bool = False
    data: DataAccess | None = None


PageHandler = Callable[[PageRequest], str]


@dataclass(frozen=True)
class ApiRequest:
    """What a data handler receives: the JSON object the page posted."""

    body: Mapping[str, Any]


class ViewRefused(ValueError):  # noqa: N818  # named for what the tool does, like Refused in graph-api
    """A data handler refuses a request, and says why. *status* is the code an HTTP host answers with."""

    def __init__(self, detail: str, status: int = 400) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status = status


ApiHandler = Callable[[ApiRequest, DataAccess], Mapping[str, Any]]


class PageHost(Protocol):
    """Where a tool mounts its pages: the driving side of the contract.

    The web adapter implements it over its framework; a test implements it over a dict. A tool
    gives paths *relative to its own prefix*, so two tools cannot take each other's routes.
    """

    def page(self, path: str, handler: PageHandler) -> None:
        """Serve the HTML *handler* returns at ``<prefix><path>``."""

    def assets(self, directory: Path) -> None:
        """Serve the files of *directory* under the tool's own asset prefix."""

    def api(self, path: str, handler: ApiHandler) -> None:
        """Answer ``POST <prefix>/api<path>`` with the JSON object *handler* returns.

        The host checks the caller's token before the handler runs, hands it a :class:`DataAccess`, and
        turns a :class:`ViewRefused` into the refusal it names. A page reaches it with the token the host
        put in the page, so a tool's data route is as private as the read API it stands beside.
        """


@dataclass(frozen=True)
class Sample:
    """A result a tool is tested with: ``columns`` and ``rows`` as a query returns them."""

    name: str
    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    query_type: str = "SELECT"


@dataclass(frozen=True)
class ToolSamples:
    """The results the conformance suite feeds a tool.

    *shows* must be offered (at least one), *does_not_show* must be refused with a reason, and
    *hostile* holds cells built to break a page (markup, quotes) that must come out escaped.
    """

    shows: tuple[Sample, ...]  # noqa: V107  # read by the conformance suite
    does_not_show: tuple[Sample, ...]  # noqa: V107  # read by the conformance suite
    hostile: tuple[Sample, ...] = ()


@runtime_checkable
class VizTool(Protocol):
    """A tool that can draw some query results."""

    descriptor: ViewDescriptor

    def offer(self, profile: ResultProfile, request: ViewRequest) -> ViewOffer:
        """Whether this result can be drawn, as a link or a reason. Pure: no network, no disk."""

    def mount(self, host: PageHost) -> None:
        """Declare the pages and assets of the tool on *host*."""

    def samples(self) -> ToolSamples:  # noqa: V105  # called by the conformance suite
        """The results the tool is tested with."""
