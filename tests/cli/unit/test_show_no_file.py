"""``ster show`` with no file to open lets the person choose in the editor; scripts keep the error."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from ster.cli import _app, _editor, _file_picker, _state, _viewer
from ster.cli._exit import ExitCode
from ster.model import Taxonomy

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests


class _Editor:
    def __init__(self, taxonomy: Taxonomy | None = None) -> None:
        self.opened: list[tuple] = []
        self.taxonomy = taxonomy

    def open_file(self, path, source=None, lang="en", context=None):
        self.opened.append((path, source, lang, context))
        return self.taxonomy


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder with nothing to open, and nothing remembered about it."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(_state, "session_file", None)
    monkeypatch.setattr(_file_picker, "_load_session", lambda: None)
    return tmp_path


@pytest.fixture
def editor(monkeypatch: pytest.MonkeyPatch) -> _Editor:
    fake = _Editor()
    monkeypatch.setattr(_editor, "_installed", fake)
    return fake


@pytest.fixture
def terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_viewer, "_is_interactive_terminal", lambda: True)


# ── what counts as nothing to open ───────────────────────────────────────────


def test_a_folder_with_no_rdf_file_and_nothing_remembered_has_nothing_to_open(folder: Path) -> None:
    (folder / "notes.txt").write_text("x")
    assert _file_picker.nothing_to_open() is True


def test_an_rdf_file_in_the_folder_is_something_to_open(folder: Path) -> None:
    (folder / "gear.ttl").write_text("x")
    assert _file_picker.nothing_to_open() is False


def test_a_file_already_chosen_this_session_is_something_to_open(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_state, "session_file", folder / "gear.ttl")
    assert _file_picker.nothing_to_open() is False


def test_a_file_remembered_for_this_folder_is_something_to_open(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_file_picker, "_load_session", lambda: folder / "gear.ttl")
    assert _file_picker.nothing_to_open() is False


# ── when the chooser is offered ──────────────────────────────────────────────


def test_nothing_to_open_in_a_terminal_opens_the_editor_asking_which_file(
    folder: Path, editor: _Editor, terminal: None
) -> None:
    assert _viewer.open_chooser_if_nothing_to_open(None, "fr", print_only=False) is True
    assert editor.opened == [(None, None, "fr", None)]


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(("named", "tty"), id="a file was named: use it, whatever else is true"),
        pytest.param(("print_only", "tty"), id="--plain and --handles print and exit"),
        pytest.param((), id="no terminal: nobody to answer"),
        pytest.param(("tty", "has_files"), id="there is a file to offer the usual way"),
    ],
)
def test_every_other_case_keeps_the_usual_way(
    folder: Path, editor: _Editor, monkeypatch: pytest.MonkeyPatch, case: tuple[str, ...]
) -> None:
    monkeypatch.setattr(_viewer, "_is_interactive_terminal", lambda: "tty" in case)
    if "has_files" in case:
        (folder / "gear.ttl").write_text("x")
    file = folder / "named.ttl" if "named" in case else None
    assert (
        _viewer.open_chooser_if_nothing_to_open(file, "en", print_only="print_only" in case)
        is False
    )
    assert editor.opened == []


# ── what happens with the file chosen ────────────────────────────────────────


def test_git_is_handled_on_the_file_that_was_chosen(
    folder: Path, monkeypatch: pytest.MonkeyPatch, terminal: None
) -> None:
    chosen = folder / "gear.ttl"
    taxonomy = Taxonomy()
    taxonomy.file_path = chosen
    monkeypatch.setattr(_editor, "_installed", _Editor(taxonomy))
    seen: list[tuple] = []
    monkeypatch.setattr("ster.git.manager.GitManager", lambda path, **_kw: ("git", path))
    monkeypatch.setattr(
        _viewer,
        "_handle_viewer_git",
        lambda gm, tax, path, fetch: seen.append((gm, tax, path, fetch)),
    )
    _viewer._open_viewer_choosing("en")
    assert seen == [(("git", chosen), taxonomy, chosen, None)]


@pytest.mark.parametrize("left", ["nothing", "no_file"])
def test_nothing_chosen_means_no_git(
    folder: Path, monkeypatch: pytest.MonkeyPatch, left: str
) -> None:
    taxonomy = None if left == "nothing" else Taxonomy()  # a model with no file behind it
    monkeypatch.setattr(_editor, "_installed", _Editor(taxonomy))
    monkeypatch.setattr(
        _viewer, "_handle_viewer_git", lambda *_a: pytest.fail("git must not run without a file")
    )
    _viewer._open_viewer_choosing("en")


# ── the command itself ───────────────────────────────────────────────────────


def test_ster_show_in_an_empty_folder_asks_instead_of_failing(
    folder: Path, editor: _Editor, terminal: None
) -> None:
    result = CliRunner().invoke(_app.app, ["show"])
    assert result.exit_code == 0
    assert "No taxonomy file found" not in result.output
    assert editor.opened == [(None, None, "en", None)]


def test_ster_show_without_a_terminal_still_says_no_file_was_found(
    folder: Path, editor: _Editor, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_viewer, "_is_interactive_terminal", lambda: False)
    result = CliRunner().invoke(_app.app, ["show"])
    assert result.exit_code == ExitCode.FILE
    assert "No taxonomy file found" in result.output
    assert editor.opened == []


@pytest.mark.parametrize("flag", ["--plain", "--handles"])
def test_ster_show_that_prints_still_says_no_file_was_found(
    folder: Path, editor: _Editor, terminal: None, flag: str
) -> None:
    result = CliRunner().invoke(_app.app, ["show", flag])
    assert result.exit_code == ExitCode.FILE
    assert "No taxonomy file found" in result.output
    assert editor.opened == []
