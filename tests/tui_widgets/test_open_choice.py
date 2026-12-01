"""What the file chooser hands back: the first file picked is edited, the others are read-only context."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.tui.open_choice import OpenChoice, context_offered

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

A, B, C = Path("a.ttl"), Path("b.ttl"), Path("c.ttl")


def test_a_choice_is_the_file_to_edit_and_the_files_read_beside_it() -> None:
    choice = OpenChoice(A, (B, C))
    assert choice.first == A
    assert choice.context == (B, C)


def test_a_choice_without_context_has_none() -> None:
    assert OpenChoice(A).context == ()


# ── which files the second question lists ────────────────────────────────────


def test_the_files_beside_the_one_edited_are_listed_by_name_without_it() -> None:
    assert context_offered(B, [C, B, A], []) == [A, C]


def test_the_order_of_names_does_not_depend_on_letter_case() -> None:
    upper, lower = Path("Zed.ttl"), Path("apple.ttl")
    assert context_offered(A, [upper, lower], []) == [lower, upper]


def test_a_file_remembered_from_another_folder_follows_those_beside() -> None:
    elsewhere = Path("other/z.ttl")
    assert context_offered(A, [C, B], [elsewhere]) == [B, C, elsewhere]


def test_a_remembered_file_that_is_also_beside_it_is_listed_once() -> None:
    assert context_offered(A, [B, C], [C, B]) == [B, C]


def test_the_file_edited_is_never_offered_as_its_own_context() -> None:
    assert context_offered(A, [A, B], [A]) == [B]


def test_nothing_beside_and_nothing_remembered_offers_nothing() -> None:
    assert context_offered(A, [A], []) == []


# ── what the chooser lists ───────────────────────────────────────────────────


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    for name in ("gear.ttl", "notes.txt"):
        (tmp_path / name).write_text("x")
    for name in ("vocab", ".git", "node_modules"):
        (tmp_path / name).mkdir()
    return tmp_path


@pytest.mark.parametrize(
    ("name", "listed"),
    [
        ("gear.ttl", True),  # an RDF file
        ("vocab", True),  # a folder to look in
        ("notes.txt", False),  # not RDF
        (".git", False),  # hidden folder
        ("node_modules", False),  # tooling folder
        ("missing.ttl", False),  # nothing there
    ],
)
def test_the_chooser_lists_rdf_files_and_folders_worth_looking_in(
    folder: Path, name: str, listed: bool
) -> None:
    from ster.tui.open_choice import offered

    assert offered(folder / name) is listed
