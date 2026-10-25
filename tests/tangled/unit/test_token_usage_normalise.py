"""The token usage a client reports in _meta: which spellings are accepted, what is refused, what is added."""

from __future__ import annotations

import pytest

from ster import mcp_server as ms

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

INPUT, OUTPUT, TOTAL = "input_tokens", "output_tokens", "total_tokens"
SOURCE, ESTIMATED = "source", "estimated"
PROVIDER, MODEL, SHORT_INPUT = "provider", "model", "input"
THREE, FOUR, SEVEN = 3, 4, 7


def normalised(value):
    return ms._normalise_token_usage(value)


@pytest.mark.parametrize("value", [None, [], "3", 3, (SHORT_INPUT, 1)])
def test_a_value_that_is_not_an_object_is_no_usage(value):
    assert normalised(value) is None


def test_an_object_with_no_count_is_no_usage_whatever_else_it_says():
    assert normalised({}) is None
    assert normalised({SOURCE: PROVIDER, MODEL: "m"}) is None


def test_the_three_counts_are_kept_under_their_full_names():
    usage = normalised({INPUT: THREE, OUTPUT: FOUR, TOTAL: SEVEN})

    assert usage == {INPUT: THREE, OUTPUT: FOUR, TOTAL: SEVEN, ESTIMATED: False, SOURCE: PROVIDER}


def test_the_short_names_are_accepted_for_the_full_ones():
    usage = normalised({SHORT_INPUT: THREE, "output": FOUR, "total": SEVEN})

    assert (usage[INPUT], usage[OUTPUT], usage[TOTAL]) == (THREE, FOUR, SEVEN)


def test_a_full_name_wins_over_its_short_name():
    assert normalised({INPUT: THREE, SHORT_INPUT: FOUR})[INPUT] == THREE


def test_one_count_is_enough_and_the_others_are_absent():
    usage = normalised({OUTPUT: FOUR})

    assert usage == {OUTPUT: FOUR, ESTIMATED: False, SOURCE: PROVIDER}


def test_a_zero_count_is_a_count():
    assert normalised({INPUT: 0})[INPUT] == 0


@pytest.mark.parametrize("bad", [-1, 1.5, "3", [3]])
def test_a_count_that_is_negative_or_not_an_integer_voids_the_whole_usage(bad):
    assert normalised({INPUT: THREE, OUTPUT: bad}) is None
    assert normalised({"total": bad}) is None


def test_a_count_that_is_null_is_ignored_not_refused():
    assert normalised({INPUT: None, OUTPUT: FOUR}) == {
        OUTPUT: FOUR,
        ESTIMATED: False,
        SOURCE: PROVIDER,
    }


def test_the_model_and_the_estimator_are_kept():
    usage = normalised({INPUT: 1, MODEL: "m", "estimator": "e", "ignored": "x"})

    assert usage[MODEL] == "m"
    assert usage["estimator"] == "e"
    assert "ignored" not in usage


def test_an_estimate_is_marked_as_one_and_its_source_defaults_to_estimated():
    usage = normalised({INPUT: 1, ESTIMATED: True})

    assert usage[ESTIMATED] is True
    assert usage[SOURCE] == ESTIMATED


def test_a_source_that_says_estimated_makes_the_usage_an_estimate():
    usage = normalised({INPUT: 1, SOURCE: ESTIMATED})

    assert usage[ESTIMATED] is True
    assert usage[SOURCE] == ESTIMATED


def test_a_source_the_client_gave_is_kept_even_for_an_estimate():
    usage = normalised({INPUT: 1, ESTIMATED: True, SOURCE: "tiktoken"})

    assert usage[SOURCE] == "tiktoken"
    assert usage[ESTIMATED] is True


def test_an_estimated_flag_that_is_not_a_boolean_is_made_one():
    assert normalised({INPUT: 1, ESTIMATED: 1})[ESTIMATED] is True
    assert normalised({INPUT: 1, ESTIMATED: 0})[ESTIMATED] is False
    assert normalised({INPUT: 1, ESTIMATED: ""})[SOURCE] == PROVIDER


def test_an_estimated_flag_wins_over_a_source_that_is_not_estimated():
    usage = normalised({INPUT: 1, ESTIMATED: False, SOURCE: ESTIMATED})

    assert usage[ESTIMATED] is False
