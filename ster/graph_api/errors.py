"""The one way the core says no."""

from __future__ import annotations


class Refused(Exception):
    """A request the core will not carry out, and why.

    *status* is the code an HTTP adapter answers with (400 for a malformed value, 422 for a well-formed one that
    names nothing, ...); an adapter that has no use for a number can ignore it.
    """

    def __init__(self, detail: str, status: int = 400) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status = status
