"""BDD step definitions for tests/features/lint/project_shapes.feature."""

from __future__ import annotations

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from rdflib import Graph

from ster.plugins.semanticlint import project_shapes
from ster.rdf_files import rdf_files_under, shapes_files_under

scenarios("../../features/lint/project_shapes.feature")

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

EX = "https://example.org/zoo#"
_PREFIXES = (
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    "@prefix sh: <http://www.w3.org/ns/shacl#> .\n"
    f"@prefix ex: <{EX}> .\n"
)


@pytest.fixture
def context() -> dict:
    return {"ontology": "", "found": [], "nearest": []}


def _write(root: Path, name: str, text: str = "") -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_PREFIXES + text, encoding="utf-8")
    return path


def _names(root: Path, paths: list[Path]) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in paths)


@given(
    parsers.parse(
        'a project folder with the ontology "{ontology}" and the shapes files "{one}" and "{two}"'
    )
)
def _project(tmp_path: Path, context: dict, ontology: str, one: str, two: str) -> None:
    context["root"] = tmp_path
    context["ontology_file"] = _write(tmp_path, ontology)
    _write(tmp_path, one)
    _write(tmp_path, two)


@given(parsers.parse('a project folder with the shapes files "{one}" and "{two}" and "{three}"'))  # noqa: V103
def _project_of_shapes(tmp_path: Path, context: dict, one: str, two: str, three: str) -> None:
    context["root"] = tmp_path
    for name in (one, two, three):
        _write(tmp_path, name)


@given(parsers.parse('the ontology defines the class "{name}" with {count:d} individuals'))  # noqa: V103
def _class_with_individuals(context: dict, name: str, count: int) -> None:
    lines = [f"ex:{name} a owl:Class ."] + [f"ex:{name}{i} a ex:{name} ." for i in range(count)]
    context["ontology"] = "\n".join(lines)


@given(parsers.parse('the shapes file "{name}" has a rule on "{cls}"'))  # noqa: V103
def _rule(context: dict, name: str, cls: str) -> None:
    _write(context["root"], name, f"ex:{cls}Shape a sh:NodeShape ; sh:targetClass ex:{cls} .")
    context["shapes_file"] = context["root"] / name


@when("ster looks for the project's shapes files")  # noqa: V103
def _look_for_shapes(context: dict) -> None:
    context["found"] = shapes_files_under(context["root"])


@when("ster looks for the project's ontology files")  # noqa: V103
def _look_for_ontologies(context: dict) -> None:
    context["found"] = rdf_files_under(context["root"])


@when("the shapes are matched against the ontology")  # noqa: V103
def _match(context: dict) -> None:
    graph = Graph().parse(data=_PREFIXES + context["ontology"], format="turtle")
    targets = project_shapes.targets_in(context["shapes_file"])
    context["uses"] = {
        use.target.target.rsplit("#", 1)[1]: use for use in project_shapes.uses_of(targets, graph)
    }


@when(parsers.parse('a rule is written for an entity defined in "{name}"'))  # noqa: V103
def _nearest(context: dict, name: str) -> None:
    context["nearest"] = project_shapes.nearest_shapes_files(
        context["root"] / name, shapes_files_under(context["root"])
    )


@then(parsers.parse('it finds "{one}" and "{two}"'))  # noqa: V103
def _finds_two(context: dict, one: str, two: str) -> None:
    assert _names(context["root"], context["found"]) == sorted([one, two])


@then(parsers.parse('it finds "{one}"'))  # noqa: V103
def _finds_one(context: dict, one: str) -> None:
    assert _names(context["root"], context["found"]) == [one]


@then(parsers.parse('the rule on "{cls}" applies to {count:d} entities'))  # noqa: V103
def _applies(context: dict, cls: str, count: int) -> None:
    use = context["uses"][cls]
    assert (use.entities, use.defined, use.matches_nothing) == (count, True, False)


@then(parsers.parse('the rule on "{cls}" matches nothing'))  # noqa: V103
def _matches_nothing(context: dict, cls: str) -> None:
    assert context["uses"][cls].matches_nothing is True


@then(parsers.parse('the rule goes to "{name}"'))  # noqa: V103
def _goes_to(context: dict, name: str) -> None:
    assert context["nearest"] == [context["root"] / name]
