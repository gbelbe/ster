"""Which files ster reads as RDF, and the RDF files directly inside a folder (``ster.rdf_files``)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster import rdf_files
from ster.rdf_files import RDF_SUFFIXES, is_rdf_file, rdf_files_in

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

EXPECTED_SUFFIXES = {".ttl", ".rdf", ".jsonld", ".owl", ".n3", ".trig", ".nt"}


def test_the_suffixes_ster_reads_as_rdf_are_exactly_these() -> None:
    assert RDF_SUFFIXES == EXPECTED_SUFFIXES


@pytest.mark.parametrize("name", ["a.ttl", "a.rdf", "a.jsonld", "a.owl", "a.n3", "a.trig", "a.nt"])
def test_every_rdf_suffix_is_an_rdf_file(tmp_path: Path, name: str) -> None:
    (tmp_path / name).write_text("x")
    assert is_rdf_file(tmp_path / name) is True


@pytest.mark.parametrize("name", ["A.TTL", "b.Owl", "c.JsonLd"])
def test_the_letter_case_of_the_suffix_does_not_matter(tmp_path: Path, name: str) -> None:
    (tmp_path / name).write_text("x")
    assert is_rdf_file(tmp_path / name) is True


@pytest.mark.parametrize("name", ["notes.txt", "photo.png", "ttl", "gear.ttl.bak", "gear.ttlx"])
def test_any_other_name_is_not_an_rdf_file(tmp_path: Path, name: str) -> None:
    (tmp_path / name).write_text("x")
    assert is_rdf_file(tmp_path / name) is False


def test_a_folder_called_like_an_rdf_file_is_not_one(tmp_path: Path) -> None:
    (tmp_path / "vocab.ttl").mkdir()
    assert is_rdf_file(tmp_path / "vocab.ttl") is False


def test_a_path_that_does_not_exist_is_not_an_rdf_file(tmp_path: Path) -> None:
    assert is_rdf_file(tmp_path / "missing.ttl") is False


def test_only_the_rdf_files_directly_inside_a_folder_are_listed(tmp_path: Path) -> None:
    (tmp_path / "b.ttl").write_text("x")
    (tmp_path / "a.owl").write_text("x")
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "deep.ttl").write_text("x")
    assert sorted(rdf_files_in(tmp_path)) == [tmp_path / "a.owl", tmp_path / "b.ttl"]


def test_an_empty_folder_has_no_rdf_files(tmp_path: Path) -> None:
    assert rdf_files_in(tmp_path) == []


@pytest.mark.parametrize("where", ["missing", "a_file"])
def test_a_folder_that_cannot_be_read_has_no_rdf_files(tmp_path: Path, where: str) -> None:
    target = tmp_path / where
    if where == "a_file":
        target.write_text("x")
    assert rdf_files_in(target) == []


@pytest.mark.parametrize("name", ["vocab", "data", "v1.0", "ontologies"])
def test_an_ordinary_folder_is_worth_looking_in(tmp_path: Path, name: str) -> None:
    (tmp_path / name).mkdir()
    assert rdf_files.is_searchable_folder(tmp_path / name) is True


@pytest.mark.parametrize("name", [".git", ".venv", ".ster", "node_modules", "__pycache__"])
def test_hidden_and_tooling_folders_are_not_worth_looking_in(tmp_path: Path, name: str) -> None:
    (tmp_path / name).mkdir()
    assert rdf_files.is_searchable_folder(tmp_path / name) is False


def test_a_file_or_a_missing_path_is_not_a_folder_worth_looking_in(tmp_path: Path) -> None:
    (tmp_path / "vocab").write_text("x")
    assert rdf_files.is_searchable_folder(tmp_path / "vocab") is False
    assert rdf_files.is_searchable_folder(tmp_path / "missing") is False


def test_a_shapes_file_is_named_by_its_ending_in_any_letter_case() -> None:
    assert rdf_files.is_shapes_file(Path("rules/zoo.shapes.ttl"))
    assert rdf_files.is_shapes_file(Path("ZOO.SHAPES.TTL"))
    assert not rdf_files.is_shapes_file(Path("zoo.ttl"))
    assert not rdf_files.is_shapes_file(Path("shapes.ttl"))


def test_a_shapes_file_is_not_an_ontology_file(tmp_path: Path) -> None:
    shapes = tmp_path / "zoo.shapes.ttl"
    shapes.write_text("", encoding="utf-8")
    ontology = tmp_path / "zoo.ttl"
    ontology.write_text("", encoding="utf-8")

    assert not is_rdf_file(shapes)
    assert is_rdf_file(ontology)
    assert rdf_files_in(tmp_path) == [ontology]
    assert rdf_files.rdf_files_under(tmp_path) == [ontology]


def test_shapes_files_are_found_at_any_depth_and_hidden_folders_are_skipped(tmp_path: Path) -> None:
    for name in (
        "top.shapes.ttl",
        "a/b/deep.shapes.ttl",
        ".git/x.shapes.ttl",
        "node_modules/y.shapes.ttl",
        "a/zoo.ttl",
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    (tmp_path / "dir.shapes.ttl").mkdir()

    assert rdf_files.shapes_files_under(tmp_path) == [
        tmp_path / "a/b/deep.shapes.ttl",
        tmp_path / "top.shapes.ttl",
    ]
