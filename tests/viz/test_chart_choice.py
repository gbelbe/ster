"""Which charts fit a result: the cases of agent-app's viz.js ``candidates`` tests, run on the Python port."""

from __future__ import annotations

import pytest

from ster.result_profile import MEASURE, Figures, profile_of
from ster.viz_charts.choice import (
    BAR,
    DONUT,
    GROUPED,
    KPI,
    LINE,
    SCATTER,
    STACKED,
    Candidate,
    candidates,
)

BRAND = "brand"
COUNTRY = "country"


def seq(count: int, make):
    return [make(i) for i in range(count)]


def kinds(columns, rows) -> list[str]:
    return [c.kind for c in candidates(profile_of(columns, rows))]


def recommended(columns, rows) -> str | None:
    return next((c.kind for c in candidates(profile_of(columns, rows)) if c.recommended), None)


CASES = [
    ("one value", ["n"], [["18"]], [KPI], KPI),
    (
        "category and count, few rows",
        [BRAND, "n"],
        [["A", "30"], ["B", "13"], ["C", "4"]],
        [BAR, DONUT],
        BAR,
    ),
    (
        "category and count, many rows",
        [BRAND, "n"],
        seq(12, lambda i: [f"B{i}", str(100 - i)]),
        [BAR],
        BAR,
    ),
    (
        "negative values rule out a doughnut",
        ["k", "d"],
        [["a", "5"], ["b", "-2"], ["c", "3"]],
        [BAR],
        BAR,
    ),
    (
        "several measures",
        ["c", "a", "b", "d"],
        [["x", "1", "2", "3"], ["y", "4", "5", "6"]],
        [GROUPED, STACKED],
        GROUPED,
    ),
    (
        "two categories and a measure",
        [BRAND, COUNTRY, "n"],
        [["L", "FR", "3"], ["L", "ES", "5"], ["B", "FR", "2"], ["B", "ES", "1"]],
        [GROUPED, STACKED],
        GROUPED,
    ),
    (
        "a date and a measure",
        ["year", "n"],
        [["2021", "1"], ["2022", "2"], ["2023", "3"]],
        [LINE, BAR],
        LINE,
    ),
    (
        "a date and a measure, two points",
        ["year", "n"],
        [["2021", "1"], ["2022", "2"]],
        [LINE, BAR],
        BAR,
    ),
    (
        "two measures, many rows",
        ["name", "a", "b"],
        seq(8, lambda i: [f"n{i}", str(i), str(i * 3)]),
        [GROUPED, STACKED, SCATTER],
        GROUPED,
    ),
    ("names only", ["store"], [["A"], ["B"]], [], None),
    (
        "postal codes are labels",
        ["store", "postalCode"],
        [["A", "59000"], ["B", "62000"]],
        [],
        None,
    ),
    ("no rows", ["a", "b"], [], [], None),
]


@pytest.mark.parametrize(
    ("columns", "rows", "expected", "pick"),
    [case[1:] for case in CASES],
    ids=[case[0] for case in CASES],
)
def test_which_charts_fit(columns, rows, expected, pick) -> None:
    assert kinds(columns, rows) == expected
    assert recommended(columns, rows) == pick


def test_two_categories_with_too_many_series_produce_no_chart() -> None:
    rows = seq(10, lambda i: [f"a{i}", f"b{i}", "1"])

    assert kinds(["a", "b", "n"], rows) == []


def test_two_measures_and_a_category_over_few_rows_get_no_scatter() -> None:
    rows = seq(5, lambda i: [f"n{i}", str(i), str(i * 3)])

    assert SCATTER not in kinds(["name", "a", "b"], rows)


def test_two_measures_alone_recommend_the_scatter() -> None:
    rows = seq(8, lambda i: [str(i), str(i * 3)])

    assert recommended(["a", "b"], rows) == SCATTER


def test_a_scatter_is_never_added_beside_dates() -> None:
    rows = seq(8, lambda i: [f"2020-0{i + 1}-01", str(i), str(i * 3)])

    assert SCATTER not in kinds(["day", "a", "b"], rows)


def test_exactly_one_candidate_is_recommended_when_there_are_several() -> None:
    found = candidates(profile_of([BRAND, "n"], [["A", "3"], ["B", "2"]]))

    assert sum(c.recommended for c in found) == 1


def test_every_candidate_carries_a_reason_key_and_its_parameters() -> None:
    bar, donut = candidates(profile_of([BRAND, "n"], [["A", "3"], ["B", "2"]]))

    assert bar == Candidate(BAR, "why.bar_cats", {"n": 2}, True)
    assert donut == Candidate(DONUT, "why.donut", {"n": 2}, False)


def test_one_value_among_several_measures_says_how_many_figures() -> None:
    [kpi] = candidates(profile_of(["a", "b", "c"], [["1", "2", "3"]]))

    assert (kpi.why, dict(kpi.params)) == ("why.kpi_many", {"n": 3})


def test_more_than_twenty_bars_say_so() -> None:
    rows = seq(25, lambda i: [f"k{i}", str(i)])

    [bar] = candidates(profile_of(["k", "n"], rows))

    assert (bar.why, dict(bar.params)) == ("why.bar_many", {})


def test_the_smaller_category_is_the_series_of_a_pivot() -> None:
    rows = [
        ["L", "FR", "3"],
        ["L", "ES", "5"],
        ["B", "FR", "2"],
        ["B", "ES", "1"],
        ["B", "DE", "4"],
    ]

    grouped = candidates(profile_of([BRAND, COUNTRY, "n"], rows))[0]

    assert dict(grouped.params) == {"series": BRAND, "x": COUNTRY}


def test_a_pivot_is_refused_when_even_its_smaller_category_has_more_than_six_values() -> None:
    rows = seq(8, lambda i: [f"s{i % 7}", f"x{i}", "1"])  # 7 and 8 distinct values

    assert kinds(["s", "x", "n"], rows) == []


def test_a_pivot_is_refused_when_its_axis_has_more_than_thirty_values() -> None:
    rows = seq(31, lambda i: [f"s{i % 2}", f"x{i}", "1"])

    assert kinds(["s", "x", "n"], rows) == []


def test_a_pivot_is_kept_at_exactly_six_series_and_thirty_values() -> None:
    rows = seq(30, lambda i: [f"s{i % 6}", f"x{i}", "1"])

    assert kinds(["s", "x", "n"], rows) == [GROUPED, STACKED]


def test_a_measure_knows_its_smallest_and_its_sum() -> None:
    profile = profile_of(["k", "n"], [["a", "5"], ["b", "-2"], ["c", "3.5"]])
    [measure] = [c for c in profile.columns if c.kind == MEASURE]

    assert measure.figures == Figures(minimum=-2.0, total=6.5)


def test_only_a_measure_carries_a_minimum_and_a_sum() -> None:
    profile = profile_of(["k", "n"], [["a", "5"]])
    category = next(c for c in profile.columns if c.name == "k")

    assert category.figures is None


def test_parts_that_add_up_to_nothing_are_not_a_doughnut() -> None:
    assert kinds(["k", "n"], [["a", "0"], ["b", "0"]]) == [BAR]
