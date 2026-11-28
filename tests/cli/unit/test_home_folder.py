"""The terminal home screen opens the folder as one: the editor lists every file under it and asks the metamodel."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from ster.cli import _constants, _home, _workspace_ui
from ster.project import Project

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

FOLDER = _constants._FOLDER_SENTINEL


def _touch(root: Path, *names: str) -> None:
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")


def test_the_home_screen_finds_every_rdf_file_under_the_folder(tmp_path, monkeypatch) -> None:
    _touch(tmp_path, "a.ttl", "vocab/b.ttl", "vocab/deep/c.owl", ".git/x.ttl", "notes.md")
    monkeypatch.chdir(tmp_path)
    assert _home._found_taxonomy_files() == [
        tmp_path / "a.ttl",
        tmp_path / "vocab/b.ttl",
        tmp_path / "vocab/deep/c.owl",
    ]


def test_the_folder_opens_straight_in_the_editor_without_a_file_menu(monkeypatch) -> None:
    monkeypatch.setattr(_home, "_print_home_intro", lambda: None)
    with patch.object(_workspace_ui, "_select_home_file", return_value=FOLDER):
        assert _home._home_obtain_action(None, None, [Path("a.ttl")]) == (FOLDER, [FOLDER])


def test_after_the_editor_closes_the_folder_shows_its_action_menu_not_the_list(monkeypatch) -> None:
    monkeypatch.setattr(_home, "_print_home_intro", lambda: None)
    with (
        patch.object(_workspace_ui, "_select_home_file") as select,
        patch.object(
            _workspace_ui, "_home_action_menu", return_value=_constants._GRAPH_SENTINEL
        ) as menu,
    ):
        assert _home._home_obtain_action(None, FOLDER, [Path("a.ttl")]) == (
            FOLDER,
            _constants._GRAPH_SENTINEL,
        )
    select.assert_not_called()
    menu.assert_called_once_with(FOLDER)


def test_a_file_that_is_no_longer_there_sends_the_person_back_to_the_list(monkeypatch) -> None:
    monkeypatch.setattr(_home, "_print_home_intro", lambda: None)
    with patch.object(_workspace_ui, "_select_home_file", return_value=None) as select:
        assert _home._home_obtain_action(None, Path("gone.ttl"), [Path("a.ttl")]) == (
            None,
            _constants._QUIT_SENTINEL,
        )
    select.assert_called_once_with([Path("a.ttl")])


def test_performing_open_on_the_folder_opens_the_editor_on_the_folder() -> None:
    project = Project(root=Path("."), lang="fr")
    with (
        patch.object(_home._query_launcher, "_dispatch_menu_action", return_value=False),
        patch.object(_home._viewer, "_open_viewer_choosing") as choosing,
    ):
        assert _home._home_perform([FOLDER], FOLDER, [Path("a.ttl")], project) == "continue"
    choosing.assert_called_once_with("fr")


def test_an_action_on_the_folder_acts_on_every_file_of_it() -> None:
    found = [Path("a.ttl"), Path("b.ttl")]
    with patch.object(
        _home._query_launcher, "_dispatch_menu_action", return_value=True
    ) as dispatch:
        _home._home_perform(_constants._GRAPH_SENTINEL, FOLDER, found, None)
    dispatch.assert_called_once_with(_constants._GRAPH_SENTINEL, found)


def test_an_action_on_a_single_file_acts_on_that_file_only() -> None:
    one = Path("a.ttl")
    with patch.object(
        _home._query_launcher, "_dispatch_menu_action", return_value=True
    ) as dispatch:
        _home._home_perform(_constants._GRAPH_SENTINEL, one, [one, Path("b.ttl")], None)
    dispatch.assert_called_once_with(_constants._GRAPH_SENTINEL, [one])


def test_the_editor_error_is_reported_not_raised(capsys) -> None:
    with patch.object(_home._viewer, "_open_viewer_choosing", side_effect=RuntimeError("boom")):
        _home._open_folder_in_viewer(None)
    assert "boom" in capsys.readouterr().err


def test_the_editor_opens_in_english_without_a_project() -> None:
    with patch.object(_home._viewer, "_open_viewer_choosing") as choosing:
        _home._open_folder_in_viewer(None)
    choosing.assert_called_once_with("en")


def test_the_folder_is_named_in_the_menus_and_a_file_by_its_name(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert _workspace_ui.home_label(FOLDER) == f"{tmp_path.name}/"
    assert _workspace_ui.home_label(tmp_path / "gear.ttl") == "gear.ttl"


def test_opening_one_file_keeps_every_answer_given_for_the_project(tmp_path, monkeypatch) -> None:
    """Regression: the project was rebuilt from three of its fields, so the locks, the metamodel and its
    answer were lost the first time a single file was opened."""
    monkeypatch.chdir(tmp_path)
    _touch(tmp_path, "a.ttl", "b.ttl")
    project = Project(
        root=tmp_path,
        lang="fr",
        context={"a.ttl": ["b.ttl"]},
        unlocked={"a.ttl": ["b.ttl"]},
        metamodel="b.ttl",
        metamodel_answered=True,
        locked=["b.ttl"],
    )
    with (
        patch.object(_home._workspace_ui, "_load_workspace"),
        patch.object(_home._workspace_ui, "context_files_for", return_value=[]),
        patch.object(_home._viewer, "_open_viewer"),
        patch.object(_home._file_picker, "_save_session"),
    ):
        _home._open_selected_in_viewer([tmp_path / "a.ttl"], [tmp_path / "a.ttl"], project)
    kept = Project.load(tmp_path)
    assert kept is not None
    assert (kept.lang, kept.context, kept.unlocked) == (
        "fr",
        {"a.ttl": ["b.ttl"]},
        {"a.ttl": ["b.ttl"]},
    )
    assert (kept.metamodel, kept.metamodel_answered, kept.locked) == ("b.ttl", True, ["b.ttl"])
    assert kept.files == [Path("a.ttl")]
