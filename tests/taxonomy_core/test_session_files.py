"""The edges the scenarios leave: a folder that cannot be written, and what a project file keeps."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ster.model import Taxonomy
from ster.project import Project
from ster.session_files import (
    SessionFiles,
    file_facts,
    kind_of,
    namespace_of,
    recalled,
    remember,
)

GEAR, PARTS = "gear.ttl", "parts.ttl"
pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests


def _files(folder: Path, *names: str) -> list[Path]:
    paths = [folder / name for name in names]
    for path in paths:
        path.write_text("x")
    return paths


def test_a_choice_with_nothing_beside_the_main_file_makes_no_project(tmp_path: Path) -> None:
    (main,) = _files(tmp_path, GEAR)

    remember(SessionFiles(main))

    assert not (tmp_path / ".ster").exists()


def test_the_files_and_the_locked_ones_are_kept_in_the_project_file(tmp_path: Path) -> None:
    main, parts, places = _files(tmp_path, GEAR, PARTS, "places.ttl")

    remember(SessionFiles(main, (parts, places), (places,)))

    data = json.loads((tmp_path / ".ster" / "project.json").read_text())
    assert data["session"] == [GEAR, PARTS, "places.ttl"]
    assert data["locked"] == [PARTS]


def test_a_locked_file_that_is_no_longer_beside_the_main_file_is_not_recalled(
    tmp_path: Path,
) -> None:
    main, parts, places = _files(tmp_path, GEAR, PARTS, "places.ttl")
    remember(SessionFiles(main, (parts,), (parts,)))
    project = Project.load(tmp_path)
    assert project is not None
    project.remember_locked([places])  # locked, yet not read beside the main file
    project.save()

    assert recalled(main) == SessionFiles(main, (parts,), (parts,))


def test_a_read_only_folder_does_not_stop_the_choice_being_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    main, parts = _files(tmp_path, GEAR, PARTS)

    def refuse(_self: Project) -> None:
        raise OSError("read-only")

    monkeypatch.setattr(Project, "save", refuse)

    remember(SessionFiles(main, (parts,)))  # does not raise


def test_forgetting_the_choices_forgets_the_session_and_the_locks(tmp_path: Path) -> None:
    main, parts = _files(tmp_path, GEAR, PARTS)
    remember(SessionFiles(main, (parts,), (parts,)))
    project = Project.load(tmp_path)
    assert project is not None

    project.forget_choices()

    assert (project.session, project.locked) == ([], [])


@pytest.mark.parametrize(
    ("uri", "namespace"),
    [
        ("https://example.org/gear#Wheel", "https://example.org/gear#"),
        ("https://example.org/gear/Wheel", "https://example.org/gear/"),
        ("https://example.org/a/b#c/d", "https://example.org/a/b#"),  # the # wins over a later /
        ("Wheel", ""),
    ],
)
def test_the_namespace_is_what_precedes_the_name(uri: str, namespace: str) -> None:
    assert namespace_of(uri) == namespace


def test_the_kind_of_an_entity_is_read_from_where_the_model_keeps_it() -> None:
    taxonomy = Taxonomy()
    taxonomy.owl_classes["ex:A"] = object()  # type: ignore[assignment]
    taxonomy.owl_properties["ex:p"] = object()  # type: ignore[assignment]

    assert (kind_of(taxonomy, "ex:A"), kind_of(taxonomy, "ex:p"), kind_of(taxonomy, "ex:?")) == (
        "class",
        "property",
        "",
    )


def test_the_entity_being_placed_is_left_out_of_the_facts(tmp_path: Path) -> None:
    main, parts = _files(tmp_path, GEAR, PARTS)
    taxonomy = Taxonomy()
    taxonomy.owl_classes["https://a.org/g#One"] = object()  # type: ignore[assignment]
    taxonomy.owl_classes["https://a.org/p#Two"] = object()  # type: ignore[assignment]
    taxonomy.context_source["https://a.org/p#Two"] = parts
    files = SessionFiles(main, (parts,), (parts,))

    facts = {f.path.name: f for f in file_facts(taxonomy, files, "https://a.org/g#One")}

    assert facts[GEAR].counts == {} and facts[GEAR].namespaces == ()
    assert facts[PARTS].counts == {"class": 1}
    assert facts[PARTS].namespaces == ("https://a.org/p#",)
    assert facts[PARTS].writable is True


def test_the_files_beside_the_first_that_are_read_only_are_remembered_as_locked(
    tmp_path: Path,
) -> None:
    main, parts, places = _files(tmp_path, GEAR, PARTS, "places.ttl")

    remember(SessionFiles(main, (parts, places), (places,)))

    project = Project.load(tmp_path)
    assert project is not None
    assert project.remembered_locked() == [parts]


def test_a_folder_opened_as_a_whole_keeps_its_choice_in_the_projects_of_that_folder(
    tmp_path: Path,
) -> None:
    (tmp_path / "sub").mkdir()
    main, parts = tmp_path / "sub" / GEAR, tmp_path / "sub" / PARTS
    for path in (main, parts):
        path.write_text("", encoding="utf-8")

    remember(SessionFiles(main, (parts,)), tmp_path)

    assert Project.load(tmp_path) is not None
    assert not (tmp_path / "sub" / ".ster").exists()


def test_a_first_file_in_a_subfolder_of_a_repository_keeps_the_choice_at_the_repository_root(
    tmp_path: Path,
) -> None:
    import subprocess

    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "sub").mkdir()
    main, parts = tmp_path / "sub" / GEAR, tmp_path / "sub" / PARTS
    for path in (main, parts):
        path.write_text("", encoding="utf-8")

    remember(SessionFiles(main, (parts,)))

    assert (tmp_path.resolve() / ".ster" / "project.json").exists()
    assert not (tmp_path / "sub" / ".ster").exists()
