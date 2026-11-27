"""The shapes files of a project: what each shape targets, what it applies to, and which file is nearest."""

from __future__ import annotations

from pathlib import Path

import pytest
from rdflib import Graph

from ster.plugins.semanticlint import project_shapes as ps
from ster.plugins.semanticlint.project_shapes import ShapeTarget, ShapeUse

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

HEAD = """\
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix ex: <https://example.org/> .
"""
EX = "https://example.org/"


def _graph(body: str) -> Graph:
    return Graph().parse(data=HEAD + body, format="turtle")


def _target(cls: str) -> ShapeTarget:
    return ShapeTarget(Path("r.shapes.ttl"), EX + "S", EX + cls)


# ── targets_in ───────────────────────────────────────────────────────────────


def test_a_shapes_file_lists_each_shape_with_its_target_class(tmp_path: Path) -> None:
    file = tmp_path / "r.shapes.ttl"
    file.write_text(
        HEAD
        + "ex:B a sh:NodeShape ; sh:targetClass ex:Y .\nex:A a sh:NodeShape ; sh:targetClass ex:X .\n",
        encoding="utf-8",
    )

    assert ps.targets_in(file) == [
        ShapeTarget(file, EX + "A", EX + "X"),
        ShapeTarget(file, EX + "B", EX + "Y"),
    ]


def test_a_shape_without_a_target_class_is_not_listed(tmp_path: Path) -> None:
    file = tmp_path / "r.shapes.ttl"
    file.write_text(HEAD + "ex:A a sh:NodeShape .\n", encoding="utf-8")

    assert ps.targets_in(file) == []


def test_a_blank_node_shape_or_target_is_not_listed(tmp_path: Path) -> None:
    file = tmp_path / "r.shapes.ttl"
    file.write_text(HEAD + "[] sh:targetClass ex:X .\nex:A sh:targetClass [] .\n", encoding="utf-8")

    assert ps.targets_in(file) == []


@pytest.mark.parametrize("content", ["this is not turtle {{{", None])
def test_a_shapes_file_that_cannot_be_read_has_no_shapes(
    tmp_path: Path, content: str | None
) -> None:
    file = tmp_path / "r.shapes.ttl"
    if content is not None:
        file.write_text(content, encoding="utf-8")

    assert ps.targets_in(file) == []


# ── uses_of ──────────────────────────────────────────────────────────────────


def test_a_shape_applies_to_the_instances_of_its_class() -> None:
    graph = _graph("ex:C a owl:Class . ex:a a ex:C . ex:b a ex:C . ex:z a ex:Other .")

    assert ps.uses_of([_target("C")], graph) == [ShapeUse(_target("C"), 2, True)]


def test_a_shape_also_applies_to_the_instances_of_a_subclass() -> None:
    graph = _graph(
        "ex:C a owl:Class . ex:D a owl:Class ; rdfs:subClassOf ex:C . ex:E a owl:Class ; rdfs:subClassOf ex:D ."
        " ex:a a ex:C . ex:b a ex:D . ex:c a ex:E ."
    )

    in_class_and_two_subclasses = 3

    assert ps.uses_of([_target("C")], graph)[0].entities == in_class_and_two_subclasses


def test_an_entity_of_two_matching_classes_is_counted_once() -> None:
    graph = _graph(
        "ex:C a owl:Class . ex:D a owl:Class ; rdfs:subClassOf ex:C . ex:a a ex:C, ex:D ."
    )

    assert ps.uses_of([_target("C")], graph)[0].entities == 1


@pytest.mark.parametrize("kind", ["owl:Class", "rdfs:Class"])
def test_a_class_without_instances_is_defined_but_applies_to_nothing(kind: str) -> None:
    use = ps.uses_of([_target("C")], _graph(f"ex:C a {kind} ."))[0]

    assert (use.entities, use.defined, use.matches_nothing) == (0, True, False)


def test_a_class_with_instances_but_no_declaration_still_matches() -> None:
    use = ps.uses_of([_target("C")], _graph("ex:a a ex:C ."))[0]

    assert (use.entities, use.defined, use.matches_nothing) == (1, False, False)


def test_a_class_nothing_defines_matches_nothing() -> None:
    use = ps.uses_of([_target("Ghost")], _graph("ex:C a owl:Class ."))[0]

    assert (use.entities, use.defined, use.matches_nothing) == (0, False, True)


def test_every_shape_gets_its_own_answer_in_order() -> None:
    graph = _graph("ex:C a owl:Class . ex:a a ex:C .")

    uses = ps.uses_of([_target("Ghost"), _target("C")], graph)

    assert [u.matches_nothing for u in uses] == [True, False]


# ── nearest_shapes_files ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("entity", "shapes", "expected"),
    [
        ("/p/zoo.ttl", ["/p/zoo.shapes.ttl", "/p/rules/x.shapes.ttl"], ["/p/zoo.shapes.ttl"]),
        ("/p/a/zoo.ttl", ["/p/rules/x.shapes.ttl", "/p/a/b/y.shapes.ttl"], ["/p/a/b/y.shapes.ttl"]),
        (
            "/p/a/zoo.ttl",
            ["/p/b/x.shapes.ttl", "/p/c/y.shapes.ttl"],
            ["/p/b/x.shapes.ttl", "/p/c/y.shapes.ttl"],
        ),
        ("/p/a/zoo.ttl", ["/p/x.shapes.ttl"], ["/p/x.shapes.ttl"]),
        ("/p/a/zoo.ttl", [], []),
        ("/p/a/zoo.ttl", ["/q/x.shapes.ttl"], ["/q/x.shapes.ttl"]),
    ],
    ids=["same-folder", "below-beats-elsewhere", "tie-asks", "one-up", "none", "other-root"],
)
def test_the_nearest_shapes_files_are_those_fewest_folder_steps_away(
    entity: str, shapes: list[str], expected: list[str]
) -> None:
    assert ps.nearest_shapes_files(Path(entity), [Path(s) for s in shapes]) == [
        Path(e) for e in expected
    ]


@pytest.mark.parametrize(
    ("entity", "shapes", "steps"),
    [
        ("/p/a/z.ttl", "/p/a/s.shapes.ttl", 0),
        ("/p/a/z.ttl", "/p/s.shapes.ttl", 1),
        ("/p/z.ttl", "/p/a/b/s.shapes.ttl", 2),
        ("/p/a/z.ttl", "/p/b/s.shapes.ttl", 2),
    ],
)
def test_the_distance_counts_the_steps_up_and_down_between_two_folders(
    entity: str, shapes: str, steps: int
) -> None:
    assert ps._distance(Path(entity), Path(shapes)) == steps
