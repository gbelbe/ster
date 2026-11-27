"""Linting a project: the opened files read together, the shapes files found around them."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from rdflib import Graph
from semanticlint.checks.base import CheckConfig

from ster.lint_lines import SHAPE_APPLIES, SHAPE_MATCHES_NOTHING
from ster.plugins.semanticlint import project_lint as pl
from ster.plugins.semanticlint.project_shapes import ShapeTarget, ShapeUse

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

EX = "https://example.org/zoo#"
HEAD = (
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    "@prefix sh: <http://www.w3.org/ns/shacl#> .\n"
    f"@prefix ex: <{EX}> .\n"
)
ONTOLOGY = (
    HEAD
    + '<https://example.org/zoo> a owl:Ontology .\nex:Animal a owl:Class ; rdfs:label "Animal"@en .\n'
)


def _use(entities: int, defined: bool, file: Path) -> ShapeUse:
    return ShapeUse(ShapeTarget(file, EX + "S", EX + "Animal"), entities, defined)


# ── _shape_issue ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("entities", "word"), [(0, "entities"), (1, "entity"), (2, "entities"), (12, "entities")]
)
def test_a_shape_that_applies_says_how_many_entities_with_the_right_word(
    entities: int, word: str
) -> None:
    root = Path("/p")

    issue = pl._shape_issue(_use(entities, True, root / "rules" / "r.shapes.ttl"), root)

    assert issue == {
        "severity": "info",
        "check_id": SHAPE_APPLIES,
        "message": f"rules/r.shapes.ttl: <{EX}Animal> applies to {entities} {word}",
        "subject": "",
    }


def test_a_shape_that_matches_nothing_is_a_warning_naming_its_file_and_class() -> None:
    root = Path("/p")

    issue = pl._shape_issue(_use(0, False, root / "r.shapes.ttl"), root)

    assert issue == {
        "severity": "warning",
        "check_id": SHAPE_MATCHES_NOTHING,
        "message": f"r.shapes.ttl: the shape on <{EX}Animal> matches nothing, no opened file defines that class",
        "subject": "",
    }


def test_a_shapes_file_outside_the_project_is_named_by_its_whole_path() -> None:
    issue = pl._shape_issue(_use(1, True, Path("/elsewhere/r.shapes.ttl")), Path("/p"))

    assert issue["message"].startswith("/elsewhere/r.shapes.ttl: ")


# ── the project's folder and its shapes files ────────────────────────────────


def _git_init(folder: Path) -> None:
    subprocess.run(["git", "init", "-q", str(folder)], check=True)  # noqa: S603, S607  # a throwaway repository


def test_the_project_folder_is_the_git_root_else_the_folder_of_the_file(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    assert pl.project_root_of(tmp_path / "a" / "zoo.ttl") == tmp_path / "a"
    _git_init(tmp_path)
    assert pl.project_root_of(tmp_path / "a" / "zoo.ttl").resolve() == tmp_path.resolve()


def test_the_shapes_files_of_a_project_are_those_under_its_folder(tmp_path: Path) -> None:
    _git_init(tmp_path)
    (tmp_path / "a").mkdir()
    (tmp_path / "rules").mkdir()
    for name in ("rules/r.shapes.ttl", "top.shapes.ttl", "a/zoo.ttl"):
        (tmp_path / name).write_text("", encoding="utf-8")

    root = pl.project_root_of(tmp_path / "a" / "zoo.ttl")
    assert pl.project_shapes_files(tmp_path / "a" / "zoo.ttl") == [
        root / "rules" / "r.shapes.ttl",
        root / "top.shapes.ttl",
    ]


# ── reading the files together ───────────────────────────────────────────────


def test_the_files_are_read_into_one_graph_and_one_that_cannot_be_read_adds_nothing(
    tmp_path: Path,
) -> None:
    good = tmp_path / "g.ttl"
    good.write_text(HEAD + "ex:rex a ex:Animal .\n", encoding="utf-8")
    bad = tmp_path / "b.ttl"
    bad.write_text("not turtle {{{", encoding="utf-8")
    graph = Graph()

    pl._read_into(graph, [bad, tmp_path / "missing.ttl", good])

    assert len(graph) == 1


# ── lint_project ─────────────────────────────────────────────────────────────


def test_a_file_that_is_not_valid_turtle_reports_its_syntax_error_and_no_shape_line(
    tmp_path: Path,
) -> None:
    broken = tmp_path / "zoo.ttl"
    broken.write_text("this is not turtle {{{", encoding="utf-8")

    counts, issues = pl.lint_project(broken, [], [], CheckConfig())

    assert counts["error"] >= 1
    assert issues and all(
        i["check_id"] not in (SHAPE_APPLIES, SHAPE_MATCHES_NOTHING) for i in issues
    )


def test_every_issue_has_its_four_plain_fields(tmp_path: Path) -> None:
    ontology = tmp_path / "zoo.ttl"
    ontology.write_text(
        ONTOLOGY + "ex:Bare a owl:Class .\n", encoding="utf-8"
    )  # no label: a warning

    _counts, issues = pl.lint_project(ontology, [], [], CheckConfig())

    assert issues
    assert all(set(i) == {"severity", "check_id", "message", "subject"} for i in issues)


def test_the_counts_include_a_shape_that_matches_nothing_and_leave_out_the_lines_that_apply(
    tmp_path: Path,
) -> None:
    ontology = tmp_path / "zoo.ttl"
    ontology.write_text(ONTOLOGY, encoding="utf-8")
    shapes = tmp_path / "r.shapes.ttl"
    shapes.write_text(
        HEAD
        + "ex:A a sh:NodeShape ; sh:targetClass ex:Animal .\nex:G a sh:NodeShape ; sh:targetClass ex:Ghost .\n",
        encoding="utf-8",
    )
    without, _ = pl.lint_project(ontology, [], [], CheckConfig())

    counts, issues = pl.lint_project(ontology, [], [shapes], CheckConfig())

    assert [i["check_id"] for i in issues if i["check_id"].startswith("SHAPE")] == [
        SHAPE_APPLIES,
        SHAPE_MATCHES_NOTHING,
    ]
    assert counts["warning"] == without["warning"] + 1
    assert counts["info"] == without["info"]
    assert counts["error"] == without["error"]
