"""What an agent is told about a graph, whether the graph is held here or stays at an endpoint.

The MCP tools (overview, vocabulary, search, entity) ask one :class:`Knowledge` and shape what it gives; they do
not know which kind it is. A file and an endpoint answer with the same fields, and differ only in how the
knowledge is obtained and in how complete it is, which every answer says (``mode``, ``complete``, ``not_read``)
instead of leaving an agent to read an empty list as an absence. A new kind of graph is one class and one line in
:func:`knowledge_of`; no tool changes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

from . import entity_view
from . import mcp_context as ctx
from .graph_source import live_endpoint_of
from .live_entity import entity as entity_live
from .live_overview import live_overview
from .live_search import search as search_live
from .live_vocabulary import LiveFacts, facts_of, failure, known
from .search_result import SearchResult
from .sources import source_of
from .sparql_endpoint import EndpointError

if TYPE_CHECKING:
    from .model import Taxonomy
    from .sparql_endpoint import EndpointSource

FILE, LIVE = "file", "live"
NOT_READ = "not_read"
SOURCE_FILE = "file"
PROPERTY_CAP = 100  # triples told about one entity


class Knowledge(Protocol):
    """What the knowledge tools ask for, in one voice for every kind of graph."""

    def overview(self, lang: str) -> dict[str, Any]: ...

    def vocabulary(self) -> dict[str, Any]: ...

    # the vocabulary without its envelope
    def bare_vocabulary(self) -> dict[str, Any]: ...

    # the vocabulary when it costs nothing to give: shaping a query's answer must not send an endpoint a round of
    # questions, so a graph at an endpoint is told as empty until it was asked for
    def known_vocabulary(self) -> dict[str, Any]: ...

    # the names the graph declares for itself if already read, never asking; None for a graph held here
    def declared_names(self) -> LiveFacts | None: ...

    def search(self, query: str, limit: int, lang: str, within: str | None) -> SearchResult: ...

    def entity(self, uri: str, lang: str) -> dict[str, Any]: ...


def _properties_of(taxonomy: Taxonomy, uri: str) -> dict[str, list[str]]:
    """Every predicate of *uri* with all its values, as the graph the queries run on holds them."""
    answer = source_of(taxonomy).run(
        f"SELECT ?p ?o WHERE {{ <{uri}> ?p ?o }} LIMIT {PROPERTY_CAP}", None, None
    )
    grouped: dict[str, list[str]] = {}
    for predicate, value, *_ in answer.result.rows:
        grouped.setdefault(predicate, []).append(value)
    return grouped


def _told(answer: dict[str, Any], mode: str) -> dict[str, Any]:
    """*answer* with its envelope: the mode, whether it is complete, and what could not be read."""
    not_read = list(answer.get(NOT_READ) or [])
    complete = not not_read and "error" not in answer  # an answer that is an error has read nothing
    return {**answer, "mode": mode, "complete": complete, NOT_READ: not_read}


class LocalKnowledge:
    """A graph held here, read in full: every answer is complete."""

    def __init__(self, taxonomy: Taxonomy) -> None:
        self._taxonomy = taxonomy

    def overview(self, lang: str) -> dict[str, Any]:
        return _told(ctx.overview(self._taxonomy, lang), FILE)

    def vocabulary(self) -> dict[str, Any]:
        return _told(ctx.vocabulary(self._taxonomy), FILE)

    def bare_vocabulary(self) -> dict[str, Any]:
        return ctx.vocabulary(self._taxonomy)

    def known_vocabulary(self) -> dict[str, Any]:
        return ctx.vocabulary(self._taxonomy)

    def declared_names(self) -> LiveFacts | None:
        return None

    def search(
        self,
        query: str,
        limit: int,
        lang: str,
        within: str | None,  # NOSONAR - interface
    ) -> SearchResult:
        hits = [
            {**hit, "source": SOURCE_FILE} for hit in ctx.search(self._taxonomy, query, limit, lang)
        ]
        return SearchResult(hits, FILE, ["the whole file"], complete=True)

    def entity(self, uri: str, lang: str) -> dict[str, Any]:
        answer = ctx.entity(self._taxonomy, uri, lang)
        if "error" in answer:
            return _told(answer, FILE)
        properties = _properties_of(self._taxonomy, uri)
        return _told({**answer, "properties": properties, "source": SOURCE_FILE}, FILE)


class LiveKnowledge:
    """A graph that stays at its endpoint: what is told is what bounded questions got, and the rest is named."""

    def __init__(self, taxonomy: Taxonomy, source: EndpointSource) -> None:
        self._taxonomy = taxonomy
        self._source = source

    def overview(self, lang: str) -> dict[str, Any]:  # NOSONAR - interface
        try:
            facts = facts_of(self._source)
        except EndpointError as exc:
            return _told(failure(exc), LIVE)
        answer = live_overview(facts)
        return _told({**answer, NOT_READ: answer["schema"]["missing"]}, LIVE)

    def vocabulary(self) -> dict[str, Any]:
        return _told(self.bare_vocabulary(), LIVE)

    def bare_vocabulary(self) -> dict[str, Any]:
        try:
            named = ctx.vocabulary_from(ctx.facts_from_endpoint(self._source))
        except EndpointError as exc:
            return failure(exc)
        # an endpoint declares rdfs:subClassOf as a property whether or not its classes use it: until the
        # hierarchy is read, naming one would be a guess
        named.pop("hierarchy_predicates", None)
        return named

    def known_vocabulary(self) -> dict[str, Any]:
        return {} if known(self._source) is None else self.bare_vocabulary()

    def declared_names(self) -> LiveFacts | None:
        return known(self._source)

    def search(
        self,
        query: str,
        limit: int,
        lang: str,  # NOSONAR - interface
        within: str | None,
    ) -> SearchResult:
        return search_live(self._source, query, limit, within)

    def entity(self, uri: str, lang: str) -> dict[str, Any]:  # NOSONAR - interface
        # a search answers in short names, so the name it gave must ask for the entity; the sheet is told the same way
        prefixes = self.bare_vocabulary().get("namespaces", {})
        sheet = _told(entity_live(self._source, entity_view.expanded(uri, prefixes)), LIVE)
        return entity_view.shortened(sheet, prefixes)


def knowledge_of(taxonomy: Taxonomy) -> Knowledge:
    """The knowledge of *taxonomy*'s session: through its endpoint when it is live, from memory otherwise."""
    live = live_endpoint_of(taxonomy)
    return LiveKnowledge(taxonomy, live) if live is not None else LocalKnowledge(taxonomy)
