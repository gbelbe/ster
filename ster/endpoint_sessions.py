"""The SPARQL endpoint client as the TUI's :class:`~ster.tui.endpoints.EndpointSessions`.

A choice made in the TUI's form becomes an :class:`~ster.sparql_endpoint.EndpointSource` here: the address, an
optional named graph, an optional header and the row limit last saved. Nothing is sent until the loader is called.
"""

from __future__ import annotations

from .core.ports import EndpointChoice, EndpointRefused, SourceLoader
from .sparql_endpoint import (
    EndpointError,
    EndpointSource,
    endpoint_history,
    loader_for,
    parse_headers,
    saved_limit,
)

_NO_ADDRESS = "Type the address of an endpoint."


def _source_of(choice: EndpointChoice) -> EndpointSource:
    """The source *choice* names; an :class:`EndpointError` when its address or header cannot be used."""
    url = choice.url.strip()
    if not url:
        raise EndpointError(_NO_ADDRESS)
    header = choice.header.strip()
    return EndpointSource(
        url,
        graph=choice.graph.strip() or None,
        limit=saved_limit(),
        headers=parse_headers([header] if header else None),
    )


class SparqlEndpointSessions:
    """The endpoints the TUI can switch to, read through :mod:`ster.sparql_endpoint`."""

    def recent(self) -> list[str]:
        return endpoint_history()

    def refusal(self, choice: EndpointChoice) -> str | None:
        """Why *choice* cannot be opened, or None; nothing is sent."""
        try:
            _source_of(choice)
        except EndpointError as exc:
            return str(exc)
        return None

    def session(self, choice: EndpointChoice) -> tuple[SourceLoader, str]:
        """The loader that reads *choice* and the name to show for it (no credentials, no query string)."""
        try:
            source = _source_of(choice)
        except EndpointError as exc:
            raise EndpointRefused(str(exc)) from None
        return loader_for(source), source.shown
