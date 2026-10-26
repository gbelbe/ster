"""BDD step definitions for tests/features/viz/chart_choice.feature."""

from __future__ import annotations

import re

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster.result_profile import profile_of
from ster.viz_charts.choice import candidates

scenarios("../../features/viz/chart_choice.feature")

QUOTED = r'"([^"]*)"'
CHARTS = "charts"


@pytest.fixture
def ctx() -> dict:
    return {}


def _row(text: str) -> list[str]:
    return [cell.strip() for cell in text.split(",")]


@given(parsers.re(r"a result with the columns (?P<columns>.+) and the rows (?P<rows>.+)"))  # noqa: V103
def given_result(ctx: dict, columns: str, rows: str) -> None:
    ctx["columns"] = re.findall(QUOTED, columns)
    ctx["rows"] = [_row(row) for row in re.findall(QUOTED, rows)]


@when("the fitting charts are listed")  # noqa: V103
def when_listed(ctx: dict) -> None:
    ctx[CHARTS] = candidates(profile_of(ctx["columns"], ctx["rows"]))


@then(parsers.re(r"the charts are (?P<kinds>.+)"))  # noqa: V103
def then_charts(ctx: dict, kinds: str) -> None:
    assert [chart.kind for chart in ctx[CHARTS]] == re.findall(QUOTED, kinds)


@then(parsers.parse('the chart to start from is "{kind}"'))  # noqa: V103
def then_start(ctx: dict, kind: str) -> None:
    assert [chart.kind for chart in ctx[CHARTS] if chart.recommended] == [kind]


@then("no chart is offered")  # noqa: V103
def then_none(ctx: dict) -> None:
    assert ctx[CHARTS] == []
