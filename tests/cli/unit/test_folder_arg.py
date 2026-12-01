"""A FOLDER given to ``ster show`` / ``ster serve``: what it opens, and the usage errors."""

from __future__ import annotations

from pathlib import Path

import pytest
import typer

from ster.cli._folder_arg import files_of_folder

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests


def _folder(root: Path, *names: str) -> Path:
    for name in names:
        (root / name).write_text("", encoding="utf-8")
    return root


def test_a_folder_gives_its_files_with_the_first_read_first(tmp_path) -> None:
    folder = _folder(tmp_path, "a.ttl", "b.ttl")

    files = files_of_folder(folder, None)

    assert (files.first, files.context) == (folder / "a.ttl", (folder / "b.ttl",))


def test_context_files_beside_a_folder_are_a_usage_error_naming_the_flag(tmp_path) -> None:
    folder = _folder(tmp_path, "a.ttl", "b.ttl")

    with pytest.raises(typer.BadParameter, match="drop --context-files"):
        files_of_folder(folder, [folder / "b.ttl"])


def test_an_empty_context_list_is_no_context(tmp_path) -> None:
    folder = _folder(tmp_path, "a.ttl")

    assert files_of_folder(folder, []).first == folder / "a.ttl"


def test_a_folder_with_no_rdf_file_is_a_usage_error_naming_the_folder(tmp_path) -> None:
    folder = _folder(tmp_path, "notes.md")

    with pytest.raises(typer.BadParameter, match=f"no RDF file under {folder}"):
        files_of_folder(folder, None)
