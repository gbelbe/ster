"""Stands in for the browser a front-end opens links in: records them, and answers what the test says."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from ster import link_opener


class _Opener:
    def __init__(self, answer: Callable[[str], object]) -> None:
        self._answer = answer
        self.labels: list[str] = []

    def open(self, url: str, label: str = "") -> bool:
        self.labels.append(label)
        return bool(self._answer(url))

    # the words of a browser, which is what the front-ends' tests have always expected to read
    def opened(self, what: str, url: str) -> str:
        return link_opener.NothingToOpenWith().opened(what, url)

    def refused(self, what: str) -> str:
        return link_opener.NothingToOpenWith().refused(what)


def use_opener(monkeypatch: pytest.MonkeyPatch, answer: Callable[[str], object]) -> _Opener:
    """Install an opener that answers each URL with ``answer(url)`` until the test ends.

    It returns the opener, whose ``labels`` hold the label each link was opened with.
    """
    monkeypatch.setattr(link_opener, "_opener", link_opener.current())  # restored on teardown
    opener = _Opener(answer)
    link_opener.install(opener)
    return opener
