"""Opening a folder: every RDF file in it is open, all editable unless locked, the metamodel file read first."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.rdf_files import discover_rdf_files, rdf_files_under
from ster.session_files import Role, opening_folder

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests


def _folder(tmp_path: Path, *names: str) -> Path:
    for name in names:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    return tmp_path


# ── which files a folder holds ────────────────────────────────────────────────


def test_a_folder_holds_its_rdf_files_by_name_and_nothing_else(tmp_path) -> None:
    folder = _folder(tmp_path, "b.ttl", "a.ttl", "notes.md", "c.JSONLD")

    assert [p.name for p in discover_rdf_files(folder)] == ["a.ttl", "b.ttl", "c.JSONLD"]


def test_a_folders_own_listing_leaves_its_subfolders_out(tmp_path) -> None:
    folder = _folder(tmp_path, "a.ttl", "vocab/v.ttl", "vocab/deeper/w.ttl")

    assert [p.name for p in discover_rdf_files(folder)] == ["a.ttl"]


def test_hidden_and_tooling_folders_are_never_looked_in(tmp_path) -> None:
    folder = _folder(tmp_path, "a.ttl", ".git/x.ttl", "node_modules/y.ttl")

    assert [p.name for p in rdf_files_under(folder)] == ["a.ttl"]


def test_every_level_of_a_folder_is_looked_in_and_files_are_listed_by_path(tmp_path) -> None:
    folder = _folder(tmp_path, "b.ttl", "a.ttl", "vocab/v.ttl", "vocab/deeper/w.ttl", "z.ttl")

    assert [p.relative_to(folder).as_posix() for p in rdf_files_under(folder)] == [
        "a.ttl",
        "b.ttl",
        "vocab/deeper/w.ttl",
        "vocab/v.ttl",
        "z.ttl",
    ]


def test_hidden_and_tooling_folders_are_skipped_at_every_depth(tmp_path) -> None:
    folder = _folder(
        tmp_path, "a.ttl", ".git/x.ttl", "node_modules/y.ttl", "sub/.venv/z.ttl", "sub/ok.ttl"
    )

    assert [p.relative_to(folder).as_posix() for p in rdf_files_under(folder)] == [
        "a.ttl",
        "sub/ok.ttl",
    ]


def test_a_folder_that_does_not_exist_holds_nothing(tmp_path) -> None:
    assert rdf_files_under(tmp_path / "missing") == []


# ── the files a session opens ─────────────────────────────────────────────────


def test_every_file_is_open_and_editable_with_nothing_remembered(tmp_path) -> None:
    folder = _folder(tmp_path, "b.ttl", "a.ttl", "c.ttl")

    files = opening_folder(folder)

    assert files is not None
    assert [(p.name, str(role)) for p, role in files.rows()] == [
        ("a.ttl", "editable"),
        ("b.ttl", "editable"),
        ("c.ttl", "editable"),
    ]


def test_the_metamodel_file_is_read_first_and_the_rest_follow_by_name(tmp_path) -> None:
    folder = _folder(tmp_path, "a.ttl", "b.ttl", "model.ttl")

    files = opening_folder(folder, metamodel=folder / "model.ttl")

    assert files is not None
    assert [p.name for p in files.paths] == ["model.ttl", "a.ttl", "b.ttl"]


def test_a_metamodel_that_is_not_in_the_folder_is_ignored(tmp_path) -> None:
    folder = _folder(tmp_path, "a.ttl", "b.ttl")

    files = opening_folder(folder, metamodel=tmp_path / "elsewhere.ttl")

    assert files is not None
    assert [p.name for p in files.paths] == ["a.ttl", "b.ttl"]


def test_locked_files_open_read_only_and_the_others_stay_editable(tmp_path) -> None:
    folder = _folder(tmp_path, "a.ttl", "b.ttl", "c.ttl")

    files = opening_folder(folder, locked=[folder / "b.ttl"])

    assert files is not None
    assert files.role_of(folder / "b.ttl") is Role.READ_ONLY
    assert files.role_of(folder / "c.ttl") is Role.EDITABLE


def test_the_file_read_first_is_always_editable_even_when_it_was_locked(tmp_path) -> None:
    folder = _folder(tmp_path, "a.ttl", "b.ttl")

    files = opening_folder(folder, locked=[folder / "a.ttl"])

    assert files is not None
    assert files.role_of(folder / "a.ttl") is Role.EDITABLE


def test_a_locked_file_that_is_not_in_the_folder_is_ignored(tmp_path) -> None:
    folder = _folder(tmp_path, "a.ttl", "b.ttl")

    files = opening_folder(folder, locked=[tmp_path / "x.ttl"])

    assert files is not None
    assert files.unlocked == (folder / "b.ttl",)


def test_files_in_subfolders_at_any_depth_are_open(tmp_path) -> None:
    folder = _folder(tmp_path, "a.ttl", "vocab/v.ttl", "vocab/deeper/w.ttl")

    files = opening_folder(folder)

    assert files is not None
    assert [p.name for p in files.paths] == ["a.ttl", "w.ttl", "v.ttl"]


def test_a_folder_with_no_rdf_file_opens_nothing(tmp_path) -> None:
    assert opening_folder(_folder(tmp_path, "notes.md")) is None


# ── opening a folder from the command line: the project's own answers ─────────


def _project(folder: Path):
    from ster.project import Project

    return Project.load(folder) or Project(root=folder)


def test_a_folder_without_a_project_opens_with_the_first_file_by_name_and_all_editable(
    tmp_path,
) -> None:
    from ster.session_files import opening_remembered_folder

    folder = _folder(tmp_path, "b.ttl", "a.ttl")

    files = opening_remembered_folder(folder)

    assert files is not None
    assert (files.first, files.context, files.unlocked) == (
        folder / "a.ttl",
        (folder / "b.ttl",),
        (folder / "b.ttl",),
    )


def test_the_projects_locked_files_open_read_only(tmp_path) -> None:
    from ster.session_files import opening_remembered_folder

    folder = _folder(tmp_path, "a.ttl", "b.ttl", "c.ttl")
    project = _project(folder)
    project.remember_locked([folder / "b.ttl"])
    project.save()

    files = opening_remembered_folder(folder)

    assert files is not None
    assert (files.context, files.unlocked) == (
        (folder / "b.ttl", folder / "c.ttl"),
        (folder / "c.ttl",),
    )


def test_the_projects_metamodel_is_read_first(tmp_path) -> None:
    from ster.session_files import opening_remembered_folder

    folder = _folder(tmp_path, "a.ttl", "b.ttl")
    project = _project(folder)
    project.remember_metamodel(folder / "b.ttl")
    project.save()

    files = opening_remembered_folder(folder)

    assert files is not None
    assert (files.first, files.context) == (folder / "b.ttl", (folder / "a.ttl",))


def test_a_remembered_folder_with_no_rdf_file_opens_nothing(tmp_path) -> None:
    from ster.session_files import opening_remembered_folder

    assert opening_remembered_folder(_folder(tmp_path, "notes.md")) is None


# ── the files the home menu lists, as one session ─────────────────────────────


def test_no_files_make_no_session() -> None:
    from ster.session_files import opening_these

    assert opening_these([]) is None


def test_one_file_is_opened_as_it_was_last_time(tmp_path) -> None:
    from ster.session_files import SessionFiles, opening_these, remember

    folder = _folder(tmp_path, "a.ttl", "b.ttl", "c.ttl")
    remember(SessionFiles(folder / "a.ttl", (folder / "b.ttl",), ()))

    files = opening_these([folder / "a.ttl"])

    assert files is not None
    assert (files.first, files.context, files.unlocked) == (
        folder / "a.ttl",
        (folder / "b.ttl",),
        (),
    )


def test_several_files_are_one_graph_all_editable_without_a_project(tmp_path) -> None:
    from ster.session_files import opening_these

    folder = _folder(tmp_path, "a.ttl", "b.ttl", "c.ttl")

    files = opening_these([folder / "a.ttl", folder / "b.ttl", folder / "c.ttl"])

    assert files is not None
    assert (files.first, files.context, files.unlocked) == (
        folder / "a.ttl",
        (folder / "b.ttl", folder / "c.ttl"),
        (folder / "b.ttl", folder / "c.ttl"),
    )


def test_several_files_follow_the_projects_metamodel_and_locks(tmp_path) -> None:
    from ster.session_files import opening_these

    folder = _folder(tmp_path, "a.ttl", "b.ttl", "c.ttl")
    project = _project(folder)
    project.remember_metamodel(folder / "c.ttl")
    project.remember_locked([folder / "a.ttl"])
    project.save()

    files = opening_these([folder / "a.ttl", folder / "b.ttl", folder / "c.ttl"])

    assert files is not None
    assert (files.first, files.context, files.unlocked) == (
        folder / "c.ttl",
        (folder / "a.ttl", folder / "b.ttl"),
        (folder / "b.ttl",),
    )
