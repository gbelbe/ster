"""ProjectFiles: the menu's housekeeping runs the command line's own code."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.compose_tools import ProjectFiles
from ster.store import _cache

TURTLE = '@prefix ex: <https://ex.org/> .\nex:a ex:b "c" .\n'


def test_a_copy_is_written_in_the_format_of_its_extension(tmp_path: Path) -> None:
    source = tmp_path / "onto.ttl"
    source.write_text(TURTLE)

    message = ProjectFiles().save_copy(source, tmp_path / "onto.nt")

    assert message == "Saved a copy as onto.nt"
    assert '<https://ex.org/a> <https://ex.org/b> "c" .' in (tmp_path / "onto.nt").read_text()


def test_a_copy_never_replaces_a_file(tmp_path: Path) -> None:
    source = tmp_path / "onto.ttl"
    source.write_text(TURTLE)
    taken = tmp_path / "taken.ttl"
    taken.write_text("keep me")

    with pytest.raises(ValueError, match="taken.ttl already exists; pick another name."):
        ProjectFiles().save_copy(source, taken)

    assert taken.read_text() == "keep me"


def test_a_name_with_no_known_format_is_refused(tmp_path: Path) -> None:
    source = tmp_path / "onto.ttl"
    source.write_text(TURTLE)

    with pytest.raises(ValueError):
        ProjectFiles().save_copy(source, tmp_path / "onto.unknown")


@pytest.mark.parametrize(
    ("removed", "sentence"),
    [(0, "Cleared 0 saved files."), (1, "Cleared 1 saved file."), (2, "Cleared 2 saved files.")],
)
def test_clearing_says_how_many_saved_files_went(
    monkeypatch: pytest.MonkeyPatch, removed: int, sentence: str
) -> None:
    monkeypatch.setattr(_cache, "clear_merged_caches", lambda: removed)

    assert ProjectFiles().clear_saved_graphs() == sentence


def test_the_ci_workflow_is_created_once(tmp_path: Path) -> None:
    tools = ProjectFiles()

    first = tools.create_ci_workflow(tmp_path)
    second = tools.create_ci_workflow(tmp_path)

    assert first == "Created .github/workflows/taxonomy-ci.yml"
    assert second == "The CI workflow already exists: .github/workflows/taxonomy-ci.yml"
    assert (tmp_path / ".github" / "workflows" / "taxonomy-ci.yml").is_file()
