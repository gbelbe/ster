"""``ster.desktop.window``: pywebview is called with the page and the title, and only when a window is shown."""

from __future__ import annotations

import sys
import types

import pytest

from ster.desktop import window

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests


def test_showing_a_window_creates_it_then_starts_the_event_loop(monkeypatch) -> None:
    calls: list[tuple] = []
    fake = types.SimpleNamespace(
        create_window=lambda *args, **kwargs: calls.append(("create", args, kwargs)),
        start=lambda: calls.append(("start",)),
    )
    monkeypatch.setitem(sys.modules, "webview", fake)

    window.NativeWindow().show("http://127.0.0.1:9/secret/", "ster")

    assert calls == [
        (
            "create",
            ("ster", "http://127.0.0.1:9/secret/"),
            {"width": window.WIDTH, "height": window.HEIGHT},
        ),
        ("start",),
    ]


def test_importing_the_module_does_not_import_pywebview() -> None:
    assert "webview" not in vars(window)
