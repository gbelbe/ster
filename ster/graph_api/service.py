"""GraphService: the read use cases an adapter asks of the graph, with no web framework in sight.

The REST routes call it today; the MCP in-process adapter and the TUI's viewer call it next, which is why it
takes the taxonomy as a function (the session swaps it when a file is reloaded) and answers in plain data.

The readers it leans on (what the ontology holds, running a query, how far loading has got) still live in
modules that reach the adapters, so they are handed in as :class:`Readers` by whoever builds the service
rather than imported here; they move in when those modules do.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from rdflib import Graph

from ..model import Taxonomy
from .entities import class_out, individuals_out
from .errors import Refused
from .models import IndividualOut, SchemaOut
from .places import graph_for_locate

_RETRY_AFTER_SECONDS = "10"


class Knowledge(Protocol):
    """What the ontology holds, as a reader wants it."""

    def overview(self, lang: str) -> dict[str, Any]: ...

    def vocabulary(self) -> dict[str, Any]: ...


class Warmup(Protocol):
    """How far the graph has got in loading."""

    def status(self, taxonomy: Taxonomy) -> dict[str, Any]: ...

    def loading_seconds(self, taxonomy: Taxonomy) -> int | None: ...

    def loading_message(self, seconds: int) -> str: ...


@dataclass(frozen=True)
class Readers:
    """The collaborators of :class:`GraphService`, supplied by the composition root."""

    knowledge_of: Callable[[Taxonomy], Knowledge]
    run_query: Callable[
        ..., dict[str, Any]
    ]  # (taxonomy, query, view, base_url, **options) -> rows and links
    warmup: Warmup


class GraphService:
    """What can be asked of the loaded graph, one method per question."""

    def __init__(self, taxonomy: Callable[[], Taxonomy], readers: Readers) -> None:
        self._taxonomy = taxonomy
        self._readers = readers

    def warmup_status(self) -> dict[str, Any]:
        """Whether the graph is ready to query and how far loading has got; answers while it loads."""
        return self._readers.warmup.status(self._taxonomy())

    def graph(self) -> Graph:
        """The session as one RDF graph, for the views that look things up in it; read it, never change it."""
        return graph_for_locate(self._taxonomy())

    def overview(self, lang: str) -> dict[str, Any]:
        """What this ontology is and how much of each thing it holds."""
        return self._readers.knowledge_of(self._loaded()).overview(lang)

    def vocabulary(self) -> dict[str, Any]:
        """The predicates, types and prefixes the ontology actually uses, with counts."""
        return self._readers.knowledge_of(self._loaded()).vocabulary()

    def classes(self, uri: str | None = None) -> SchemaOut:
        """Every class, or only *uri*; refused when *uri* names no class."""
        taxonomy = self._taxonomy()
        if uri is None:
            return SchemaOut(classes=[class_out(taxonomy, each) for each in taxonomy.owl_classes])
        if uri not in taxonomy.owl_classes:
            raise Refused("Class not found", status=404)
        return SchemaOut(classes=[class_out(taxonomy, uri)])

    def individuals(self, type_uri: str | None = None) -> list[IndividualOut]:
        """Every individual, or only those typed *type_uri*."""
        return individuals_out(self._taxonomy(), type_uri)

    def run_query(
        self, query: str, view: str | None, base_url: str, **options: Any
    ) -> dict[str, Any]:
        """Run a read-only SPARQL *query* and answer its rows, with the links to *view* it."""
        return self._readers.run_query(self._taxonomy(), query, view, base_url, **options)

    def _loaded(self) -> Taxonomy:
        """The taxonomy, or a refusal at once while it is still loading rather than keeping the caller waiting."""
        taxonomy = self._taxonomy()
        seconds = self._readers.warmup.loading_seconds(taxonomy)
        if seconds is not None:
            raise Refused(
                self._readers.warmup.loading_message(seconds),
                status=503,
                headers={"Retry-After": _RETRY_AFTER_SECONDS},
            )
        return taxonomy
