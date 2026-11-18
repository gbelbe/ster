"""What was read beside a file last time, kept in the folder's ster project (``ster.tui.remembered_context``)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.project import STER_DIR, Project
from ster.tui.remembered_context import remember_context, remembered_context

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


def test_each_file_remembers_its_own_context(files: dict[str, Path]) -> None:
    remember_context(files["gear.ttl"], [files["parts.ttl"]])
    remember_context(files["parts.ttl"], [files["places.ttl"]])
    assert remembered_context(files["gear.ttl"]) == [files["parts.ttl"]]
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
    assert project.context == {"gear.ttl": ["parts.ttl"]}


def test_a_folder_that_cannot_be_written_does_not_stop_the_choice(
    files: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_self: Project) -> None:
        raise OSError("read-only")

    monkeypatch.setattr(Project, "save", refuse)
    remember_context(files["gear.ttl"], [files["parts.ttl"]])  # must not raise
