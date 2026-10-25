"""The one way the core says no."""

from __future__ import annotations


class Refused(Exception):
    """A request the core will not carry out, and why.

    *status* is the code an HTTP adapter answers with (400 for a malformed value, 422 for a well-formed one that
    names nothing, 503 for "not ready", ...) and *headers* the extra headers that go with it (``Retry-After``);
    an adapter that has no use for either can ignore them.
    """

    def __init__(
        self, detail: str, status: int = 400, headers: dict[str, str] | None = None
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status = status
        self.headers = headers
