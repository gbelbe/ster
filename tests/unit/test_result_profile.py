"""ster.result_profile: the one copy of the "what kind of data is this" rules."""

from __future__ import annotations

import pytest

from ster.result_profile import (
    CATEGORY,
    EMPTY,
    LATITUDE,
    LONGITUDE,
    MEASURE,
    TIME,
    profile_of,
)

IRI_A = "https://example.org/a"
IRI_B = "https://example.org/b"
LABEL = "label"
REGION = "region"
MONTH = "month"
JAN = "2024-01"
FEB = "2024-02"
CONSTRUCT = "CONSTRUCT"


def kinds(columns, rows):
    return [c.kind for c in profile_of(columns, rows).columns]


@pytest.mark.parametrize(
    ("column", "cells", "expected"),
    [
        ("n", ["1", "2.5", "-3"], MEASURE),
        ("n", ["1", "abc"], CATEGORY),
        ("n", ["007", "1"], CATEGORY),  # a leading zero names, it does not count
        ("n", ["-0", "1"], MEASURE),
        ("postcode", ["59000", "75001"], CATEGORY),  # digits that name
        ("customer_id", ["1", "2"], CATEGORY),
        ("lat", ["50.6", "48.8"], LATITUDE),
        ("Latitude", ["50.6"], LATITUDE),
        ("lng", ["3.0", "2.3"], LONGITUDE),
        ("lat", ["50.6", "north"], CATEGORY),
        ("when", ["2024-01-05", "2024-02-01"], TIME),
        ("year", ["2023", "2024"], TIME),
        ("n", ["2023", "2024"], MEASURE),  # a number is not a date unless it is named like one
        ("created", [JAN, FEB], TIME),  # no date word, but year-month cells
        ("date", ["2024-01-05T10:00:00Z"], TIME),
        ("date", ["2024-01-05", "soon"], CATEGORY),
        ("empty", ["", ""], EMPTY),
    ],
)
def test_one_column_is_given_the_kind_its_name_and_cells_show(column, cells, expected):
    assert kinds([column], [[c] for c in cells]) == [expected]


def test_a_missing_cell_is_ignored_not_counted_as_text():
    assert kinds(["n"], [["1"], [""], ["3"]]) == [MEASURE]


def test_a_short_row_does_not_fail_the_profile():
    assert kinds(["a", "b"], [["x", "1"], ["y"]]) == [CATEGORY, MEASURE]


def test_distinct_counts_the_different_values():
    column = profile_of(["c"], [["a"], ["a"], ["b"]]).columns[0]
    assert column.distinct == len({"a", "b"})


def test_a_column_of_http_addresses_is_an_iri_column():
    result = profile_of(["x"], [[IRI_A], [IRI_B]])
    assert [c.name for c in result.iri_columns] == ["x"]


def test_a_column_mixing_addresses_and_text_is_not_an_iri_column():
    assert profile_of(["x"], [[IRI_A], ["text"]]).iri_columns == ()


def test_an_iri_that_only_repeats_a_label_is_hidden():
    result = profile_of(["s", LABEL], [[IRI_A, "A"], [IRI_B, "B"]])
    assert [c.name for c in result.categories] == [LABEL]
    assert [c.name for c in result.iri_columns] == ["s"]  # still available for lookups


def test_an_iri_with_no_label_pair_stays_visible():
    result = profile_of(["s", LABEL], [[IRI_A, "A"], [IRI_B, "A"]])
    assert [c.name for c in result.categories] == ["s", LABEL]


def test_a_single_distinct_iri_is_never_hidden():
    result = profile_of(["s", LABEL], [[IRI_A, "A"], [IRI_A, "A"]])
    assert [c.name for c in result.categories] == ["s", LABEL]


def test_measures_dates_and_categories_are_listed_by_kind():
    result = profile_of([MONTH, REGION, "total"], [[JAN, "N", "5"], [FEB, "S", "7"]])
    assert [c.name for c in result.dates] == [MONTH]
    assert [c.name for c in result.categories] == [REGION]
    assert [c.name for c in result.measures] == ["total"]


def test_coordinates_need_both_columns():
    assert profile_of(["lat", "lon"], [["1", "2"]]).has_coordinates
    only_lat = profile_of(["lat", "name"], [["1", "x"]])
    assert only_lat.latitude is not None
    assert only_lat.longitude is None
    assert not only_lat.has_coordinates


def test_row_count_and_query_type_are_kept():
    result = profile_of(["x"], [["a"], ["b"]], "ASK")
    assert (result.row_count, result.query_type) == (2, "ASK")


@pytest.mark.parametrize(
    ("query_type", "rows", "expected"),
    [(CONSTRUCT, 1, True), ("DESCRIBE", 3, True), (CONSTRUCT, 0, False), ("SELECT", 5, False)],
)
def test_only_a_construct_or_describe_with_rows_is_graph_shaped(query_type, rows, expected):
    result = profile_of(["s", "p", "o"], [["a", "b", "c"]] * rows, query_type)
    assert result.is_graph_shaped is expected


def test_a_count_per_category_is_an_aggregate():
    assert profile_of([REGION, "n"], [["N", "5"], ["S", "7"]]).is_aggregate


def test_a_single_figure_is_an_aggregate():
    assert profile_of(["n"], [["12"]]).is_aggregate


def test_a_total_per_month_is_an_aggregate():
    assert profile_of([MONTH, "n"], [[JAN, "5"], [FEB, "7"]]).is_aggregate


def test_rows_with_no_measure_are_not_an_aggregate():
    assert not profile_of([REGION, "name"], [["N", "a"]]).is_aggregate


def test_coordinates_beside_a_measure_are_not_an_aggregate():
    assert not profile_of(["lat", "lon", "n"], [["1", "2", "3"]]).is_aggregate


def test_a_result_with_no_rows_is_not_an_aggregate():
    assert not profile_of(["n"], []).is_aggregate


def test_a_construct_is_not_an_aggregate():
    assert not profile_of(["n"], [["1"]], CONSTRUCT).is_aggregate


def test_an_empty_result_profiles_its_columns_as_empty():
    result = profile_of(["a", "b"], [])
    assert [c.kind for c in result.columns] == [EMPTY, EMPTY]
    assert result.row_count == 0
