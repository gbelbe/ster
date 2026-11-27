"""BDD step definitions for tests/features/lint/project_lint.feature."""

from __future__ import annotations

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from semanticlint.checks.base import CheckConfig

from ster.lint_lines import SHAPE_APPLIES, SHAPE_MATCHES_NOTHING
from ster.plugins.semanticlint.project_lint import lint_project, project_shapes_files

scenarios("../../features/lint/project_lint.feature")

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

_PREFIXES = (
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    "@prefix sh: <http://www.w3.org/ns/shacl#> .\n"
    "@prefix ex: <https://example.org/zoo#> .\n"
)


@pytest.fixture
def context(tmp_path: Path) -> dict:
    return {"root": tmp_path}


def _write(root: Path, name: str, text: str) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_PREFIXES + text, encoding="utf-8")
    return path


@given(
    parsers.parse(
        'a project whose ontology "{name}" defines the class Animal and the property hasOwner'
    )
)  # noqa: V103
def project(context: dict, name: str) -> None:
    context["ontology"] = _write(
        context["root"],
        name,
        "<https://example.org/zoo> a owl:Ontology .\n"
        'ex:Animal a owl:Class ; rdfs:label "Animal"@en .\n'
        'ex:hasOwner a owl:ObjectProperty ; rdfs:label "owner"@en ; rdfs:domain ex:Animal ; rdfs:range ex:Animal .\n',
    )


@given(parsers.parse('a second file "{name}" with the animal Rex, who has no owner'))  # noqa: V103
def second_file(context: dict, name: str) -> None:
    context["second"] = _write(
        context["root"], name, 'ex:rex a ex:Animal ; rdfs:label "Rex"@en .\n'
    )


@given(parsers.parse('a shapes file "{name}" that requires every Animal to have an owner'))  # noqa: V103
def owner_rule(context: dict, name: str) -> None:
    _write(
        context["root"],
        name,
        "ex:OwnerShape a sh:NodeShape ; sh:targetClass ex:Animal ;"
        " sh:property [ sh:path ex:hasOwner ; sh:minCount 1 ] .\n",
    )


@given(parsers.parse('a shapes file "{name}" aimed at the class Ghost'))  # noqa: V103
def ghost_rule(context: dict, name: str) -> None:
    _write(context["root"], name, "ex:GhostShape a sh:NodeShape ; sh:targetClass ex:Ghost .\n")


def _lint(context: dict, *others: Path) -> None:
    ontology = context["ontology"]
    context["counts"], context["issues"] = lint_project(
        ontology, others, project_shapes_files(ontology), CheckConfig()
    )


@when(parsers.parse('the lint reads "{first}" together with "{second}"'))  # noqa: V103
def read_together(context: dict, first: str, second: str) -> None:
    _lint(context, context["second"])


@when(parsers.parse('the lint reads "{first}" alone'))  # noqa: V103
def read_alone(context: dict, first: str) -> None:
    _lint(context)


def _lines(context: dict, check_id: str) -> list[dict]:
    return [i for i in context["issues"] if i["check_id"] == check_id]


@then("the rule reports Rex as an error")  # noqa: V103
def reports_rex(context: dict) -> None:
    (error,) = [i for i in context["issues"] if i["severity"] == "error"]
    assert error["subject"] == "https://example.org/zoo#rex"
    assert context["counts"]["error"] == 1


@then("the rule reports no error")  # noqa: V103
def no_error(context: dict) -> None:
    assert context["counts"]["error"] == 0


@then(parsers.parse("the lint says the rule applies to {count:d} entity"))  # noqa: V103
def applies_to(context: dict, count: int) -> None:
    (line,) = _lines(context, SHAPE_APPLIES)
    assert line["message"].endswith(f"<https://example.org/zoo#Animal> applies to {count} entity")
    assert line["message"].startswith("rules/zoo.shapes.ttl: ")


@then(parsers.parse("the lint says the rule applies to {count:d} entities"))  # noqa: V103
def applies_to_none(context: dict, count: int) -> None:
    (line,) = _lines(context, SHAPE_APPLIES)
    assert line["message"].endswith(f"applies to {count} entities")


@then("the lint warns that the rule on Ghost matches nothing")  # noqa: V103
def ghost_warned(context: dict) -> None:
    (line,) = _lines(context, SHAPE_MATCHES_NOTHING)
    assert (line["severity"], line["subject"]) == ("warning", "")
    assert "<https://example.org/zoo#Ghost> matches nothing" in line["message"]


@then(
    "that warning is counted with the other warnings but the line about Animal is not counted at all"
)  # noqa: V103
def counted(context: dict) -> None:
    real = [
        i for i in context["issues"] if i["check_id"] not in (SHAPE_APPLIES, SHAPE_MATCHES_NOTHING)
    ]
    warnings = sum(1 for i in real if i["severity"] == "warning")
    assert context["counts"]["warning"] == warnings + 1
    assert context["counts"]["info"] == sum(1 for i in real if i["severity"] == "info")
