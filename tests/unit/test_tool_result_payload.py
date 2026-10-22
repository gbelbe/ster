"""The payload a traced tool call records for its result: the columns and rows an answer has, or the answer itself."""

from __future__ import annotations

import pytest

from ster import mcp_server as ms

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

COLUMNS = ["a", "b"]
ROWS = [["1", "2"], ["3", "4"]]
COUNTED = 99
COLUMNS_KEY, ITEMS_KEY, RESULT, ROWS_KEY, COUNT_KEY = (
    "columns",
    "items",
    "result",
    "result_rows",
    "row_count",
)


def test_a_result_that_is_not_an_object_is_recorded_as_it_is():
    assert ms._tool_result_payload([1, 2]) == {RESULT: [1, 2]}
    assert ms._tool_result_payload("text") == {RESULT: "text"}
    assert ms._tool_result_payload(None) == {RESULT: None}


def test_an_answer_with_rows_records_its_columns_rows_and_count():
    payload = ms._tool_result_payload({COLUMNS_KEY: COLUMNS, "rows": ROWS})

    assert payload == {COLUMNS_KEY: COLUMNS, ROWS_KEY: ROWS, COUNT_KEY: len(ROWS)}


def test_the_count_the_answer_gives_wins_over_the_rows_it_carries():
    payload = ms._tool_result_payload({COLUMNS_KEY: COLUMNS, "rows": ROWS, COUNT_KEY: COUNTED})

    assert payload[COUNT_KEY] == COUNTED
    assert payload[ROWS_KEY] == ROWS


def test_an_answer_with_columns_and_no_rows_records_the_columns_and_the_answer():
    answer = {COLUMNS_KEY: COLUMNS, "note": "n"}

    assert ms._tool_result_payload(answer) == {COLUMNS_KEY: COLUMNS, "result": answer}


def test_an_answer_with_rows_and_no_columns_records_no_columns():
    payload = ms._tool_result_payload({"rows": ROWS})

    assert payload == {ROWS_KEY: ROWS, COUNT_KEY: len(ROWS)}


def test_an_answer_with_a_list_of_items_records_them_as_rows():
    items = [{"id": 1}, {"id": 2}, {"id": 3}]

    assert ms._tool_result_payload({ITEMS_KEY: items}) == {
        ROWS_KEY: items,
        COUNT_KEY: len(items),
    }


def test_items_that_are_not_a_list_are_the_answer_itself():
    answer = {ITEMS_KEY: "not a list"}

    assert ms._tool_result_payload(answer) == {RESULT: answer}


def test_rows_win_over_items():
    payload = ms._tool_result_payload({"rows": ROWS, ITEMS_KEY: [1]})

    assert payload == {ROWS_KEY: ROWS, COUNT_KEY: len(ROWS)}


def test_any_other_answer_is_recorded_whole():
    answer = {"error": "x", "message": "y"}

    assert ms._tool_result_payload(answer) == {RESULT: answer}
