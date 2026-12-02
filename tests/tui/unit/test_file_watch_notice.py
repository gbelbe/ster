"""The words ster uses when a file was changed by another program."""

from __future__ import annotations

import pytest

from ster.tui.app._file_watch import change_notice, unreadable_notice

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests


@pytest.mark.parametrize(
    ("names", "errors", "message", "severity"),
    [
        (["a.ttl"], 0, "Change on a.ttl detected: updated in ster, no errors.", "information"),
        (["a.ttl"], None, "Change on a.ttl detected: updated in ster.", "information"),
        (
            ["a.ttl"],
            1,
            "Change on a.ttl detected: updated in ster, with 1 error: press ! to fix.",
            "warning",
        ),
        (
            ["a.ttl", "b.ttl"],
            2,
            "Change on a.ttl, b.ttl detected: updated in ster, with 2 errors: press ! to fix.",
            "warning",
        ),
    ],
)
def test_the_notice_says_what_the_change_did(names, errors, message, severity) -> None:
    assert change_notice(names, errors) == (message, severity)


def test_an_unreadable_change_says_why_and_that_the_previous_version_stays() -> None:
    assert unreadable_notice(["a.ttl"], "Syntax error at line 3") == (
        "Change on a.ttl detected but it cannot be read (Syntax error at line 3): "
        "ster keeps the previous version."
    )
