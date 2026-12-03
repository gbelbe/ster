"""The SPARQL endpoints the TUI can switch to, behind one port.

The TUI depends on :class:`EndpointSessions` only; it names no module of the endpoint client. The composition root
installs the real one with :func:`install` (``ster.endpoint_sessions``); until then :func:`current` lists no recent
endpoint and refuses every choice, saying no adapter is installed.
"""

from __future__ import annotations

from ster.core.ports import EndpointChoice, EndpointRefused, EndpointSessions, SourceLoader

__all__ = [
    "NOT_INSTALLED",
    "EndpointChoice",
    "EndpointRefused",
    "EndpointSessions",
    "NoEndpoints",
    "current",
    "install",
]

NOT_INSTALLED = "no endpoint adapter is installed: the composition root installs one."


class NoEndpoints:
    """An adapter that is not there: nothing is recent, and every choice is refused."""

    def recent(self) -> list[str]:
        return []

    def refusal(self, _choice: EndpointChoice) -> str | None:
        return NOT_INSTALLED

    def session(self, _choice: EndpointChoice) -> tuple[SourceLoader, str]:
        raise EndpointRefused(NOT_INSTALLED)


_installed: EndpointSessions | None = None


def install(adapter: EndpointSessions | None) -> None:
    """Make *adapter* the one the TUI uses; None goes back to having none."""
    global _installed  # noqa: PLW0603
    _installed = adapter


def current() -> EndpointSessions:
    """The installed adapter, or one that refuses every choice."""
    return _installed if _installed is not None else NoEndpoints()
