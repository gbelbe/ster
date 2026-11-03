"""How the MCP handlers read the arguments of a call: the step question and the timeline's bounds."""

from __future__ import annotations

import pytest

from ster import mcp_server as ms
from ster.mcp_tools import QUESTION_MAX
from ster.model import Taxonomy

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

QUESTION = "question"


def test_a_question_is_returned_without_the_blanks_around_it():
    assert ms._question_argument({QUESTION: "  Count the epics \n"}) == "Count the epics"


def test_no_question_gives_none():
    assert ms._question_argument({}) is None


@pytest.mark.parametrize("value", [5, None, ["a"], {"a": 1}])
def test_a_question_that_is_not_text_gives_none(value):
    assert ms._question_argument({QUESTION: value}) is None


@pytest.mark.parametrize("value", ["", " ", "\n\t "])
def test_a_blank_question_gives_none(value):
    assert ms._question_argument({QUESTION: value}) is None


def test_a_question_of_the_longest_allowed_length_is_kept():
    value = "x" * QUESTION_MAX
    assert ms._question_argument({QUESTION: value}) == value


def test_a_question_one_character_too_long_gives_none():
    assert ms._question_argument({QUESTION: "x" * (QUESTION_MAX + 1)}) is None


def test_the_length_is_counted_before_the_blanks_are_removed():
    assert ms._question_argument({QUESTION: " " + "x" * QUESTION_MAX}) is None


@pytest.fixture
def seen(monkeypatch) -> list[tuple]:
    calls: list[tuple] = []
    monkeypatch.setattr(ms.ctx, "timeline", lambda *args: calls.append(args) or {"moments": []})
    return calls


def test_a_timeline_with_no_argument_asks_for_everything_up_to_two_hundred_moments(seen):
    taxonomy = Taxonomy()

    ms._tool_get_timeline(taxonomy, ms.CallContext(), {})

    assert seen == [(taxonomy, "", 200, None, None)]


def test_a_timeline_passes_the_uri_the_limit_and_the_bounds_on(seen):
    taxonomy = Taxonomy()
    args = {"uri": "https://example.org/a", "limit": "5", "after": "2020", "before": "2021-06"}

    answer = ms._tool_get_timeline(taxonomy, ms.CallContext(), args)

    assert seen == [(taxonomy, "https://example.org/a", 5, "2020", "2021-06")]
    assert answer == {"moments": []}
