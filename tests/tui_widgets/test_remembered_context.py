"""What was read beside a file last time, kept in the folder's ster project (``ster.tui.remembered_context``)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.project import STER_DIR, Project
from ster.tui.open_choice import FolderPlan, OpenChoice
from ster.tui.remembered_context import (
    folder_choice,
    folder_plan,
    remember_context,
    remember_metamodel,
    remembered_context,
)

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests


@pytest.fixture
def files(tmp_path: Path) -> dict[str, Path]:
    made = {name: tmp_path / name for name in ("gear.ttl", "parts.ttl", "places.ttl")}
    for path in made.values():
        path.write_text("x")
    return made


def test_nothing_is_remembered_in_a_folder_that_was_never_used(files: dict[str, Path]) -> None:
    assert remembered_context(files["gear.ttl"]) == []


def test_what_was_chosen_beside_a_file_comes_back_in_order(files: dict[str, Path]) -> None:
    remember_context(files["gear.ttl"], [files["places.ttl"], files["parts.ttl"]])
    assert remembered_context(files["gear.ttl"]) == [files["places.ttl"], files["parts.ttl"]]


def test_only_the_last_session_is_remembered(files: dict[str, Path]) -> None:
    remember_context(files["gear.ttl"], [files["parts.ttl"]])
    remember_context(files["parts.ttl"], [files["places.ttl"]])
    assert remembered_context(files["gear.ttl"]) == []  # the project remembers one session
    assert remembered_context(files["parts.ttl"]) == [files["places.ttl"]]


def test_choosing_no_context_forgets_the_earlier_choice(files: dict[str, Path]) -> None:
    remember_context(files["gear.ttl"], [files["parts.ttl"]])
    remember_context(files["gear.ttl"], [])
    assert remembered_context(files["gear.ttl"]) == []


def test_choosing_no_context_in_a_folder_never_used_leaves_no_trace(
    files: dict[str, Path], tmp_path: Path
) -> None:
    remember_context(files["gear.ttl"], [])
    assert not (tmp_path / STER_DIR).exists()


def test_a_remembered_file_that_no_longer_exists_is_not_offered(files: dict[str, Path]) -> None:
    remember_context(files["gear.ttl"], [files["parts.ttl"], files["places.ttl"]])
    files["parts.ttl"].unlink()
    assert remembered_context(files["gear.ttl"]) == [files["places.ttl"]]


def test_the_choice_is_kept_in_the_folders_ster_project(
    files: dict[str, Path], tmp_path: Path
) -> None:
    remember_context(files["gear.ttl"], [files["parts.ttl"]])
    project = Project.load(tmp_path)
    assert project is not None
    assert project.session == ["gear.ttl", "parts.ttl"]


def test_a_folder_that_cannot_be_written_does_not_stop_the_choice(
    files: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_self: Project) -> None:
        raise OSError("read-only")

    monkeypatch.setattr(Project, "save", refuse)
    remember_context(files["gear.ttl"], [files["parts.ttl"]])  # must not raise


# ── a folder opened as a whole ────────────────────────────────────────────────


def test_a_folder_never_used_offers_its_files_unlocked_with_the_question_unasked(
    tmp_path: Path,
) -> None:
    (tmp_path / "sub").mkdir()
    for name in ("b.ttl", "a.ttl", "sub/c.ttl"):
        (tmp_path / name).write_text("x")

    plan = folder_plan(tmp_path)

    assert plan == FolderPlan(
        (tmp_path / "a.ttl", tmp_path / "b.ttl", tmp_path / "sub" / "c.ttl"), (), None, False
    )


def test_a_folder_that_was_used_offers_its_metamodel_its_locks_and_the_answer(
    tmp_path: Path,
) -> None:
    for name in ("a.ttl", "model.ttl"):
        (tmp_path / name).write_text("x")
    project = Project(root=tmp_path)
    project.remember_metamodel(tmp_path / "model.ttl")
    project.remember_locked([tmp_path / "a.ttl"])
    project.save()

    plan = folder_plan(tmp_path)

    assert plan.metamodel == tmp_path / "model.ttl"
    assert plan.locked == (tmp_path / "a.ttl",)
    assert plan.asked is True
    assert plan.files == (tmp_path / "a.ttl", tmp_path / "model.ttl")


def test_a_project_where_the_question_was_never_answered_still_says_asked_is_false(
    tmp_path: Path,
) -> None:
    (tmp_path / "a.ttl").write_text("x")
    Project(root=tmp_path).save()

    assert folder_plan(tmp_path).asked is False


def test_the_metamodel_is_kept_in_the_project_of_the_folder_and_none_is_kept_too(
    tmp_path: Path,
) -> None:
    (tmp_path / "model.ttl").write_text("x")

    remember_metamodel(tmp_path, tmp_path / "model.ttl")
    project = Project.load(tmp_path)
    assert project is not None and project.remembered_metamodel() == tmp_path / "model.ttl"

    remember_metamodel(tmp_path, None)
    project = Project.load(tmp_path)
    assert project is not None
    assert (project.metamodel_answered, project.remembered_metamodel()) == (True, None)


def test_opening_a_folder_reads_the_metamodel_first_and_leaves_locked_files_read_only(
    tmp_path: Path,
) -> None:
    for name in ("a.ttl", "b.ttl", "model.ttl"):
        (tmp_path / name).write_text("x")
    project = Project(root=tmp_path)
    project.remember_locked([tmp_path / "b.ttl"])
    project.save()

    choice = folder_choice(tmp_path, tmp_path / "model.ttl")

    assert choice == OpenChoice(
        tmp_path / "model.ttl",
        (tmp_path / "a.ttl", tmp_path / "b.ttl"),
        (tmp_path / "a.ttl",),
        tmp_path,
    )


def test_a_folder_with_no_rdf_file_offers_no_choice(tmp_path: Path) -> None:
    assert folder_choice(tmp_path, None) is None


def test_the_choice_made_in_a_folder_is_kept_in_that_folders_project(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    first, other = tmp_path / "sub" / "a.ttl", tmp_path / "sub" / "b.ttl"
    for path in (first, other):
        path.write_text("x")

    remember_context(first, [other], [], folder=tmp_path)

    assert Project.load(tmp_path) is not None
    assert not (tmp_path / "sub" / STER_DIR).exists()
