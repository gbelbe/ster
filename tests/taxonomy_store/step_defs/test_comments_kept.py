"""BDD step definitions for tests/features/io/comments_kept.feature."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import store
from ster.model import Label

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

scenarios("../../features/io/comments_kept.feature")

NS = "https://example.org/o#"
TEXT = f"""@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix ex: <{NS}> .

# the shop front
ex:Shop a owl:Class ;
    rdfs:label "Shop"@en .

ex:Brushes a owl:Class ;
    rdfs:label "Brushes"@en . # sold by the unit

# end of the file
"""


@pytest.fixture
def ctx(tmp_path: Path) -> dict[str, Any]:
    return {"path": tmp_path / "shop.ttl"}


@given('a file with a note above "Shop", a note after "Brushes" and a note at the end')  # noqa: V103  # pytest-bdd step, collected by decorator
def the_file(ctx: dict[str, Any]) -> None:
    ctx["path"].write_text(TEXT, encoding="utf-8")
    ctx["tax"] = store.load(ctx["path"])


@when("the file is loaded and saved")  # noqa: V103  # pytest-bdd step, collected by decorator
def load_and_save(ctx: dict[str, Any]) -> None:
    store.save(ctx["tax"], ctx["path"])


@when(parsers.parse('the English label of "{name}" is changed to "{value}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def change_label(ctx: dict[str, Any], name: str, value: str) -> None:
    for label in ctx["tax"].owl_classes[NS + name].labels:
        label.value = value


@when(parsers.parse('the entity "{name}" is added'))  # noqa: V103  # pytest-bdd step, collected by decorator
def add_entity(ctx: dict[str, Any], name: str) -> None:
    from ster.model import RDFClass  # noqa: PLC0415

    ctx["tax"].owl_classes[NS + name] = RDFClass(
        uri=NS + name, labels=[Label(lang="en", value=name)]
    )


@when("the file is saved")  # noqa: V103  # pytest-bdd step, collected by decorator
def save(ctx: dict[str, Any]) -> None:
    store.save(ctx["tax"], ctx["path"])


def _text(ctx: dict[str, Any]) -> str:
    return ctx["path"].read_text(encoding="utf-8")


@then("the file text is unchanged")  # noqa: V103  # pytest-bdd step, collected by decorator
def unchanged(ctx: dict[str, Any]) -> None:
    assert _text(ctx) == TEXT


@then(parsers.parse('the label of "{name}" in the file is "{value}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def label_in_file(ctx: dict[str, Any], name: str, value: str) -> None:
    assert f'"{value}"@en' in _text(ctx)


@then(parsers.parse('"{name}" is in the file'))  # noqa: V103  # pytest-bdd step, collected by decorator
def entity_in_file(ctx: dict[str, Any], name: str) -> None:
    assert f"ex:{name}" in _text(ctx)


@then('the note after "Brushes" is still in the file')  # noqa: V103  # pytest-bdd step, collected by decorator
def brushes_note(ctx: dict[str, Any]) -> None:
    assert '"Brushes"@en . # sold by the unit' in _text(ctx)


@then("the note at the end is still in the file")  # noqa: V103  # pytest-bdd step, collected by decorator
def end_note(ctx: dict[str, Any]) -> None:
    assert _text(ctx).rstrip().endswith("# end of the file")


@then('the note above "Shop" is still above it')  # noqa: V103  # pytest-bdd step, collected by decorator
def shop_note(ctx: dict[str, Any]) -> None:
    assert "# the shop front\nex:Shop" in _text(ctx)
