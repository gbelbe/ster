"""BDD step definitions for the result profile scenarios."""

from __future__ import annotations

import re

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster.result_profile import profile_of

scenarios("../../features/viz/result_profile.feature")

QUOTED = r'"([^"]*)"'


@pytest.fixture
def ctx():
    return {}


def _row(text: str) -> list[str]:
    return [cell.strip() for cell in text.split(",")]


@given(parsers.re(r"a result with the columns (?P<columns>.+) and the rows (?P<rows>.+)"))  # noqa: V103
def given_result(ctx, columns, rows):
    names = re.findall(QUOTED, columns)
    ctx["columns"] = names
    ctx["rows"] = [_row(r) for r in re.findall(QUOTED, rows)]


@given(parsers.parse('a result of entities with the labels "{first}" and "{second}"'))  # noqa: V103
def given_entities(ctx, first, second):
    ctx["columns"] = ["entity", "label"]
    ctx["rows"] = [[f"https://example.org/{x}", x] for x in (first, second)]


@when("the result is profiled")  # noqa: V103
def when_profiled(ctx):
    ctx["profile"] = profile_of(ctx["columns"], ctx["rows"])


def _kind_names(columns) -> list[str]:
    return [c.name for c in columns]


@then(parsers.parse('"{category}" is a category and "{measure}" is a measure'))  # noqa: V103
def then_category_measure(ctx, category, measure):
    assert _kind_names(ctx["profile"].categories) == [category]
    assert _kind_names(ctx["profile"].measures) == [measure]


@then(parsers.parse('"{date}" is a date and "{measure}" is a measure'))  # noqa: V103
def then_date_measure(ctx, date, measure):
    assert _kind_names(ctx["profile"].dates) == [date]
    assert _kind_names(ctx["profile"].measures) == [measure]


@then("the result is an aggregate")  # noqa: V103
def then_aggregate(ctx):
    assert ctx["profile"].is_aggregate


@then("the result is not an aggregate")  # noqa: V103
def then_not_aggregate(ctx):
    assert not ctx["profile"].is_aggregate


@then("the result has coordinates")  # noqa: V103
def then_coordinates(ctx):
    assert ctx["profile"].has_coordinates


@then("only the label is offered as a category")  # noqa: V103
def then_only_label(ctx):
    assert _kind_names(ctx["profile"].categories) == ["label"]


@then("the entities stay available for lookup")  # noqa: V103
def then_entities_available(ctx):
    assert _kind_names(ctx["profile"].iri_columns) == ["entity"]
