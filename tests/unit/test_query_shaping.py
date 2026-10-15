"""The pure parts of making a SPARQL answer small: windows, prefixes, top-N.

Nothing here knows a protocol or where the rows came from. A source that cannot say how many rows there are in
all (a live endpoint asked for a page) is a first-class case, not an afterthought.
"""

from __future__ import annotations

import pytest

from ster.query_shaping import (
    Page,
    Window,
    compress_uris,
    declare_prefixes,
    paged,
    slice_page,
    top_n,
    trim_page,
)

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it
NS = "https://example.org/zoo#"
PREFIXES = {"zoo": NS, "ex": "https://example.org/"}
MAXIMUM = 1000
LIMIT = 3
TOTAL = 10
ROWS = [[str(i)] for i in range(TOTAL)]
STARTED_AT = 7


# ── Window ────────────────────────────────────────────────────────────────────


def test_a_window_keeps_the_limit_and_offset_it_is_given():
    assert Window.of(25, 50, MAXIMUM) == Window(limit=25, offset=50)


@pytest.mark.parametrize(("asked", "kept"), [(0, 1), (-5, 1), (1, 1), (MAXIMUM + 1, MAXIMUM)])
def test_a_window_clamps_the_limit_to_one_and_the_maximum(asked, kept):
    assert Window.of(asked, 0, MAXIMUM).limit == kept


def test_a_window_never_starts_before_the_first_row():
    assert Window.of(10, -3, MAXIMUM).offset == 0


# ── slice_page: the rows are all here, the total is exact ─────────────────────


def test_slice_page_returns_the_window_and_the_exact_total():
    page = slice_page(ROWS, Window(LIMIT, 2))

    assert page == Page(rows=ROWS[2:5], total=10, has_more=True, offset=2)


def test_slice_page_on_the_last_rows_has_nothing_more():
    page = slice_page(ROWS, Window(LIMIT, 8))

    assert page.rows == ROWS[8:]
    assert page.has_more is False


def test_slice_page_exactly_filling_the_window_has_nothing_more():
    page = slice_page(ROWS, Window(len(ROWS), 0))

    assert page.rows == ROWS
    assert page.has_more is False


def test_slice_page_past_the_end_is_empty_but_still_counts():
    page = slice_page(ROWS, Window(LIMIT, 50))

    assert page == Page(rows=[], total=10, has_more=False, offset=50)


def test_slice_page_of_nothing_is_empty():
    assert slice_page([], Window(LIMIT, 0)) == Page(rows=[], total=0, has_more=False, offset=0)


# ── trim_page: the source already applied the window, asked for one row more ──


def test_trim_page_with_a_spare_row_says_there_is_more_and_drops_it():
    page = trim_page(ROWS[: LIMIT + 1], Window(LIMIT, 0))

    assert page == Page(rows=ROWS[:LIMIT], total=None, has_more=True, offset=0)


def test_trim_page_without_a_spare_row_says_it_is_the_end():
    page = trim_page(ROWS[:LIMIT], Window(LIMIT, 0))

    assert page.rows == ROWS[:LIMIT]
    assert page.has_more is False


def test_trim_page_keeps_a_total_the_source_did_report():
    page = trim_page(ROWS[: LIMIT + 1], Window(LIMIT, 0), total=TOTAL)

    assert page.total == TOTAL


def test_trim_page_remembers_where_the_window_started():
    assert trim_page([], Window(LIMIT, STARTED_AT)).offset == STARTED_AT


# ── compress_uris ─────────────────────────────────────────────────────────────


def test_a_uri_in_a_known_namespace_becomes_a_prefixed_name():
    rows, used = compress_uris([[NS + "Dog", "Dog"]], PREFIXES)

    assert rows == [["zoo:Dog", "Dog"]]
    assert used == {"zoo": NS}


def test_only_the_prefixes_that_were_used_are_reported():
    _rows, used = compress_uris([[NS + "Dog"]], PREFIXES)

    assert "ex" not in used


def test_a_uri_outside_every_known_namespace_stays_whole():
    other = "https://elsewhere.org/Cat"

    assert compress_uris([[other]], PREFIXES) == ([[other]], {})


def test_the_longest_matching_namespace_wins():
    nested = {"ex": "https://example.org/", "zoo": NS}

    rows, used = compress_uris([[NS + "Dog"]], nested)

    assert rows == [["zoo:Dog"]]
    assert used == {"zoo": NS}


@pytest.mark.parametrize("local", ["a/b", "a#b", "a b", "a(b)", "", "a,b", "é", "Café"])
def test_a_local_part_that_is_not_a_plain_name_keeps_the_uri_whole(local):
    cell = NS + local

    assert compress_uris([[cell]], PREFIXES) == ([[cell]], {})


def test_text_that_is_not_a_uri_is_left_alone():
    rows = [["zoo:Dog"], ["a literal"], ["42"]]

    assert compress_uris(rows, PREFIXES) == (rows, {})


def test_compressing_does_not_change_the_input():
    original = [[NS + "Dog"]]

    compress_uris(original, PREFIXES)

    assert original == [[NS + "Dog"]]


# ── declare_prefixes ──────────────────────────────────────────────────────────


def test_a_known_prefix_used_without_a_declaration_gets_one():
    out = declare_prefixes("SELECT ?s WHERE { ?s a zoo:Dog }", PREFIXES)

    assert out.startswith(f"PREFIX zoo: <{NS}>\n")
    assert out.endswith("SELECT ?s WHERE { ?s a zoo:Dog }")


def test_a_prefix_the_query_already_declares_is_not_declared_twice():
    query = f"PREFIX zoo: <{NS}>\nSELECT ?s WHERE {{ ?s a zoo:Dog }}"

    assert declare_prefixes(query, PREFIXES) == query


def test_a_prefix_nobody_knows_is_left_for_the_engine_to_report():
    query = "SELECT ?s WHERE { ?s a nope:Dog }"

    assert declare_prefixes(query, PREFIXES) == query


def test_a_prefix_inside_an_iri_is_not_a_use():
    query = "SELECT ?s WHERE { ?s ?p <https://example.org/zoo:Dog> }"

    assert declare_prefixes(query, PREFIXES) == query


def test_a_prefix_inside_a_string_literal_is_not_a_use():
    query = 'SELECT ?s WHERE { ?s ?p "see zoo:Dog" }'

    assert declare_prefixes(query, PREFIXES) == query


def test_several_missing_prefixes_are_each_declared_once():
    out = declare_prefixes("SELECT * WHERE { zoo:a ex:b zoo:c }", PREFIXES)

    assert out.count("PREFIX zoo:") == 1
    assert out.count("PREFIX ex:") == 1


def test_the_default_prefix_is_not_guessed():
    query = "SELECT * WHERE { :a :b :c }"

    assert declare_prefixes(query, {"": NS}) == query


# ── top_n ─────────────────────────────────────────────────────────────────────


def test_top_n_keeps_the_first_n_and_counts_the_rest():
    assert top_n(list("abcde"), 2) == (["a", "b"], 3)


def test_top_n_of_a_short_list_keeps_everything():
    assert top_n(["a"], 5) == (["a"], 0)


def test_top_n_with_no_limit_keeps_everything():
    assert top_n(list("abc"), None) == (list("abc"), 0)


def test_top_n_of_zero_keeps_nothing():
    assert top_n(list("abc"), 0) == ([], 3)


# ── paged: the keys that say how to ask for the rest ──────────────────────────

TRACE = {"run_id": "r"}
SHOWN = 25
THE_REST = 35


def _payload(rows: list[list[str]]) -> dict:
    return {
        "columns": ["s"],
        "rows": rows,
        "row_count": len(rows),
        "query_type": "SELECT",
        "trace": TRACE,
    }


def test_an_answer_that_fits_carries_no_paging_keys():
    rows = [["a"], ["b"]]

    out = paged(_payload(rows), Page(rows=rows, total=2, has_more=False, offset=0))

    assert out["rows"] == rows
    assert out["row_count"] == len(rows)
    assert not {"truncated", "next_offset", "offset", "truncation_hint"} & out.keys()


def test_a_cut_answer_says_how_many_matched_and_where_to_go_on():
    rows = [["x"]] * SHOWN
    total = SHOWN + THE_REST

    out = paged(_payload(rows), Page(rows=rows, total=total, has_more=True, offset=0))

    assert out["truncated"] is True
    assert out["row_count"] == total
    assert out["next_offset"] == SHOWN
    assert f"{total} rows matched" in out["truncation_hint"]
    assert f"offset={SHOWN}" in out["truncation_hint"]


def test_a_cut_answer_of_a_source_that_cannot_count_says_there_is_more():
    rows = [["x"]] * SHOWN

    out = paged(_payload(rows), Page(rows=rows, total=None, has_more=True, offset=0))

    assert out["truncated"] is True
    assert "row_count" not in out
    assert "More rows exist" in out["truncation_hint"]
    assert f"offset={SHOWN}" in out["truncation_hint"]


def test_a_later_page_says_where_it_starts_and_where_the_next_one_does():
    rows = [["x"]] * SHOWN

    out = paged(_payload(rows), Page(rows=rows, total=SHOWN * 3, has_more=True, offset=SHOWN))

    assert out["offset"] == SHOWN
    assert out["next_offset"] == SHOWN * 2
    assert f"showing {SHOWN + 1}-{SHOWN * 2}" in out["truncation_hint"]


def test_the_last_page_has_an_offset_but_no_next_one():
    rows = [["x"]] * 2

    out = paged(_payload(rows), Page(rows=rows, total=SHOWN + 2, has_more=False, offset=SHOWN))

    assert out["offset"] == SHOWN
    assert "truncated" not in out
    assert "next_offset" not in out


def test_the_rest_of_the_payload_travels_and_the_original_is_not_changed():
    base = _payload([["a"], ["b"]])

    out = paged(base, Page(rows=[["a"]], total=2, has_more=True, offset=0))

    assert out["trace"] == TRACE
    assert out["columns"] == ["s"]
    assert base["rows"] == [["a"], ["b"]]


# ── what the pure helpers promise exactly ─────────────────────────────────────


def test_the_longest_namespace_wins_even_when_a_shorter_one_would_also_make_a_valid_name():
    nested = {"ex": "https://example.org/", "zoo": "https://example.org/zoo-"}

    rows, used = compress_uris([["https://example.org/zoo-Dog"]], nested)

    assert rows == [["zoo:Dog"]]
    assert used == {"zoo": "https://example.org/zoo-"}


def test_the_hint_for_a_counted_answer_is_exactly_this():
    page = Page(rows=[["x"]] * SHOWN, total=SHOWN + THE_REST, has_more=True, offset=0)

    assert paged({}, page)["truncation_hint"] == (
        f"{SHOWN + THE_REST} rows matched; showing 1-{SHOWN}. Next page: offset={SHOWN}. "
        "Or filter, or aggregate (COUNT, GROUP BY)."
    )


def test_the_hint_for_an_answer_that_could_not_be_counted_is_exactly_this():
    page = Page(rows=[["x"]] * SHOWN, total=None, has_more=True, offset=SHOWN)

    assert paged({}, page)["truncation_hint"] == (
        f"More rows exist; showing {SHOWN + 1}-{SHOWN * 2}. Next page: offset={SHOWN * 2}. "
        "Or filter, or aggregate (COUNT, GROUP BY)."
    )


def test_a_prefix_declared_in_capitals_is_still_a_declaration():
    query = f"PREFIX Zoo: <{NS}>\nSELECT * WHERE {{ Zoo:a ?p ?o }}"

    assert declare_prefixes(query, {"Zoo": NS}) == query


def test_a_prefix_followed_by_a_name_that_is_not_ascii_is_a_use():
    out = declare_prefixes("SELECT * WHERE { zoo:Éléphant ?p ?o }", PREFIXES)

    assert out.startswith(f"PREFIX zoo: <{NS}>\n")
