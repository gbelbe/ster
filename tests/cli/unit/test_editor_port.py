"""The commands open the interactive editor through a port, so they run where there is no terminal UI."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.cli import _editor
from ster.tui.launcher import TuiEditor


class _Recorder:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def open_file(self, path, source=None, lang="en", context=None):
        self.calls.append(("file", path, source, lang, context))

    def open_endpoint(self, source, lang="en"):
        self.calls.append(("endpoint", source, lang))

    def open_history(self, history):
        self.calls.append(("history", history))


def test_an_installed_editor_is_the_one_the_commands_get(monkeypatch) -> None:
    monkeypatch.setattr(_editor, "_installed", None)  # put back after the test
    editor = _Recorder()
    _editor.install(editor)

    assert _editor.current() is editor


def test_without_an_editor_each_way_of_opening_one_says_so(monkeypatch) -> None:
    monkeypatch.setattr(_editor, "_installed", None)
    editor = _editor.current()

    for call in (
        lambda: editor.open_file(Path("a.ttl")),
        lambda: editor.open_endpoint(object()),
        lambda: editor.open_history(object()),
    ):
        with pytest.raises(RuntimeError, match="no interactive editor is installed"):
            call()


def test_the_terminal_editor_opens_what_it_is_asked_with_what_it_was_given(monkeypatch) -> None:
    seen: list[tuple] = []
    monkeypatch.setattr(
        "ster.tui._launch.launch_file",
        lambda path, source=None, lang="en", context=None: (
            seen.append(("file", path, source, lang, context)) or "left"
        ),
    )
    monkeypatch.setattr(
        "ster.tui._launch.launch_endpoint",
        lambda source, lang="en": seen.append(("endpoint", source, lang)),
    )
    monkeypatch.setattr(
        "ster.tui.plugins.semanticdiff_ui.screen.run_history",
        lambda history: seen.append(("history", history)),
    )
    editor = TuiEditor()

    assert editor.open_file(Path("a.ttl"), source="a", lang="fr", context=[Path("c.ttl")]) == "left"
    editor.open_endpoint("endpoint", lang="de")
    editor.open_history("history")

    assert seen == [
        ("file", Path("a.ttl"), "a", "fr", [Path("c.ttl")]),
        ("endpoint", "endpoint", "de"),
        ("history", "history"),
    ]
