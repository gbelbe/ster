"""The pure parts of making a SPARQL answer small: windows, prefixes, top-N.

Nothing here knows a protocol or where the rows came from. A source that cannot say how many rows there are in
all (a live endpoint asked for a page) is a first-class case, not an afterthought.
"""

from __future__ import annotations

import pytest

from ster.query_shaping import (
    TERM_CAP,
    Page,
    Term,
    Window,
    _end_of_group,
    closest,
    compress_uris,
    declare_prefixes,
    paged,
    query_form,
    query_terms,
    slice_page,
    top_n,
    trim_page,
    windowed,
)

HTTPS_EXAMPLE_ORG = "https://example.org/"
SELECT_S_WHERE_S_A_ZOO_DOG = "SELECT ?s WHERE { ?s a zoo:Dog }"
ROW_COUNT = "row_count"
SELECT = "SELECT"
TRUNCATED = "truncated"
NEXT_OFFSET = "next_offset"
ZOO_HASTAIL = "zoo:hasTail"
ASK_S_P_O = "ASK { ?s ?p ?o }"
ZOO_DOG_ = "zoo:Dog"
TRUNCATION_HINT = "truncation_hint"
OFFSET = "offset"
LIMIT_26 = " LIMIT 26"
LIMIT_10 = " LIMIT 10"

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it
NS = "https://example.org/zoo#"
ZOO_PREFIX = f"PREFIX zoo: <{NS}>"
PREFIXES = {"zoo": NS, "ex": HTTPS_EXAMPLE_ORG}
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

    assert rows == [[ZOO_DOG_, "Dog"]]
    assert used == {"zoo": NS}


def test_only_the_prefixes_that_were_used_are_reported():
    _rows, used = compress_uris([[NS + "Dog"]], PREFIXES)

    assert "ex" not in used


def test_a_uri_outside_every_known_namespace_stays_whole():
    other = "https://elsewhere.org/Cat"

    assert compress_uris([[other]], PREFIXES) == ([[other]], {})


def test_the_longest_matching_namespace_wins():
    nested = {"ex": HTTPS_EXAMPLE_ORG, "zoo": NS}

    rows, used = compress_uris([[NS + "Dog"]], nested)

    assert rows == [[ZOO_DOG_]]
    assert used == {"zoo": NS}


@pytest.mark.parametrize("local", ["a/b", "a#b", "a b", "a(b)", "", "a,b", "é", "Café"])
def test_a_local_part_that_is_not_a_plain_name_keeps_the_uri_whole(local):
    cell = NS + local

    assert compress_uris([[cell]], PREFIXES) == ([[cell]], {})


def test_text_that_is_not_a_uri_is_left_alone():
    rows = [[ZOO_DOG_], ["a literal"], ["42"]]

    assert compress_uris(rows, PREFIXES) == (rows, {})


def test_compressing_does_not_change_the_input():
    original = [[NS + "Dog"]]

    compress_uris(original, PREFIXES)

    assert original == [[NS + "Dog"]]


# ── declare_prefixes ──────────────────────────────────────────────────────────


def test_a_known_prefix_used_without_a_declaration_gets_one():
    out = declare_prefixes(SELECT_S_WHERE_S_A_ZOO_DOG, PREFIXES)

    assert out.startswith(f"{ZOO_PREFIX}\n")
    assert out.endswith(SELECT_S_WHERE_S_A_ZOO_DOG)


def test_a_prefix_the_query_already_declares_is_not_declared_twice():
    query = f"{ZOO_PREFIX}\nSELECT ?s WHERE {{ ?s a zoo:Dog }}"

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
        ROW_COUNT: len(rows),
        "query_type": SELECT,
        "trace": TRACE,
    }


def test_an_answer_that_fits_carries_no_paging_keys():
    rows = [["a"], ["b"]]

    out = paged(_payload(rows), Page(rows=rows, total=2, has_more=False, offset=0))

    assert out["rows"] == rows
    assert out[ROW_COUNT] == len(rows)
    assert not {TRUNCATED, NEXT_OFFSET, OFFSET, TRUNCATION_HINT} & out.keys()


def test_a_cut_answer_says_how_many_matched_and_where_to_go_on():
    rows = [["x"]] * SHOWN
    total = SHOWN + THE_REST

    out = paged(_payload(rows), Page(rows=rows, total=total, has_more=True, offset=0))

    assert out[TRUNCATED] is True
    assert out[ROW_COUNT] == total
    assert out[NEXT_OFFSET] == SHOWN
    assert f"{total} rows matched" in out[TRUNCATION_HINT]
    assert f"offset={SHOWN}" in out[TRUNCATION_HINT]


def test_a_cut_answer_of_a_source_that_cannot_count_says_there_is_more():
    rows = [["x"]] * SHOWN

    out = paged(_payload(rows), Page(rows=rows, total=None, has_more=True, offset=0))

    assert out[TRUNCATED] is True
    assert ROW_COUNT not in out
    assert "More rows exist" in out[TRUNCATION_HINT]
    assert f"offset={SHOWN}" in out[TRUNCATION_HINT]


def test_a_later_page_says_where_it_starts_and_where_the_next_one_does():
    rows = [["x"]] * SHOWN

    out = paged(_payload(rows), Page(rows=rows, total=SHOWN * 3, has_more=True, offset=SHOWN))

    assert out[OFFSET] == SHOWN
    assert out[NEXT_OFFSET] == SHOWN * 2
    assert f"showing {SHOWN + 1}-{SHOWN * 2}" in out[TRUNCATION_HINT]


def test_the_last_page_has_an_offset_but_no_next_one():
    rows = [["x"]] * 2

    out = paged(_payload(rows), Page(rows=rows, total=SHOWN + 2, has_more=False, offset=SHOWN))

    assert out[OFFSET] == SHOWN
    assert TRUNCATED not in out
    assert NEXT_OFFSET not in out


def test_the_rest_of_the_payload_travels_and_the_original_is_not_changed():
    base = _payload([["a"], ["b"]])

    out = paged(base, Page(rows=[["a"]], total=2, has_more=True, offset=0))

    assert out["trace"] == TRACE
    assert out["columns"] == ["s"]
    assert base["rows"] == [["a"], ["b"]]


# ── what the pure helpers promise exactly ─────────────────────────────────────


def test_the_longest_namespace_wins_even_when_a_shorter_one_would_also_make_a_valid_name():
    nested = {"ex": HTTPS_EXAMPLE_ORG, "zoo": "https://example.org/zoo-"}

    rows, used = compress_uris([["https://example.org/zoo-Dog"]], nested)

    assert rows == [[ZOO_DOG_]]
    assert used == {"zoo": "https://example.org/zoo-"}


def test_the_hint_for_a_counted_answer_is_exactly_this():
    page = Page(rows=[["x"]] * SHOWN, total=SHOWN + THE_REST, has_more=True, offset=0)

    assert paged({}, page)[TRUNCATION_HINT] == (
        f"{SHOWN + THE_REST} rows matched; showing 1-{SHOWN}. Next page: offset={SHOWN}. "
        "Or filter, or aggregate (COUNT, GROUP BY)."
    )


def test_the_hint_for_an_answer_that_could_not_be_counted_is_exactly_this():
    page = Page(rows=[["x"]] * SHOWN, total=None, has_more=True, offset=SHOWN)

    assert paged({}, page)[TRUNCATION_HINT] == (
        f"More rows exist; showing {SHOWN + 1}-{SHOWN * 2}. Next page: offset={SHOWN * 2}. "
        "Or filter, or aggregate (COUNT, GROUP BY)."
    )


def test_a_prefix_declared_in_capitals_is_still_a_declaration():
    query = f"PREFIX Zoo: <{NS}>\nSELECT * WHERE {{ Zoo:a ?p ?o }}"

    assert declare_prefixes(query, {"Zoo": NS}) == query


def test_a_prefix_followed_by_a_name_that_is_not_ascii_is_a_use():
    out = declare_prefixes("SELECT * WHERE { zoo:Éléphant ?p ?o }", PREFIXES)

    assert out.startswith(f"{ZOO_PREFIX}\n")


# ── query_terms: the names a query uses, as full IRIs ─────────────────────────

ZOO_DOG = NS + "Dog"


def test_a_prefixed_name_is_read_with_its_full_iri():
    terms = query_terms(SELECT_S_WHERE_S_A_ZOO_DOG, PREFIXES)

    assert terms == [Term(ZOO_DOG_, ZOO_DOG)]


def test_an_iri_between_brackets_is_a_term():
    terms = query_terms(f"SELECT ?s WHERE {{ ?s <{NS}hasTail> ?o }}", PREFIXES)

    assert terms == [Term(f"<{NS}hasTail>", NS + "hasTail")]


def test_a_prefix_the_query_declares_itself_is_used_to_expand():
    query = "PREFIX my: <https://mine.org/>\nSELECT ?s WHERE { ?s my:p ?o }"

    assert query_terms(query, PREFIXES) == [Term("my:p", "https://mine.org/p")]


def test_the_declaration_itself_is_not_a_term():
    query = f"{ZOO_PREFIX}\nSELECT ?s WHERE {{ ?s ?p ?o }}"

    assert query_terms(query, PREFIXES) == []


def test_a_prefix_nobody_knows_is_not_a_term():
    assert query_terms("SELECT ?s WHERE { ?s nope:p ?o }", PREFIXES) == []


def test_text_inside_a_string_literal_is_not_a_term():
    assert query_terms('SELECT ?s WHERE { ?s ?p "see zoo:Dog" }', PREFIXES) == []


def test_a_term_used_twice_is_listed_once_in_order_of_first_use():
    terms = query_terms("SELECT * WHERE { zoo:b zoo:a zoo:b . zoo:c zoo:a ?o }", PREFIXES)

    assert [t.text for t in terms] == ["zoo:b", "zoo:a", "zoo:c"]


def test_a_comment_is_not_read_for_terms():
    assert query_terms("SELECT ?s WHERE { ?s ?p ?o } # zoo:Dog", PREFIXES) == []


def test_no_more_than_the_cap_of_terms_are_returned():
    body = " ".join(f"zoo:t{i} ?p ?o ." for i in range(TERM_CAP + 5))

    assert len(query_terms(f"SELECT * WHERE {{ {body} }}", PREFIXES)) == TERM_CAP


# ── closest: the known name a typo most likely meant ──────────────────────────


def test_a_misspelt_name_gets_the_closest_known_one():
    assert closest("zoo:hasTial", [ZOO_HASTAIL, "zoo:eats"]) == ZOO_HASTAIL


def test_a_name_that_resembles_nothing_gets_no_suggestion():
    assert closest("zoo:qqqqq", [ZOO_HASTAIL, "zoo:eats"]) is None


def test_the_suggestion_is_the_best_of_several_close_ones():
    assert closest("zoo:hasTai", ["zoo:hasTails", ZOO_HASTAIL]) == ZOO_HASTAIL


def test_nothing_known_gives_no_suggestion():
    assert closest("zoo:p", []) is None


def test_a_name_only_two_thirds_alike_is_not_offered_as_what_was_meant():
    assert closest("zoo:partOf", ["zoo:hasPart"]) is None


# ── query_form: which kind of query this is ───────────────────────────────────


@pytest.mark.parametrize(
    ("query", "form"),
    [
        ("SELECT ?s WHERE { ?s ?p ?o }", SELECT),
        ("select ?s where { ?s ?p ?o }", SELECT),
        (ASK_S_P_O, "ASK"),
        ("CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }", "CONSTRUCT"),
        ("DESCRIBE <https://example.org/a>", "DESCRIBE"),
        (f"{ZOO_PREFIX}\nASK {{ zoo:a ?p ?o }}", "ASK"),
        ("# a SELECT in a comment\nASK { ?s ?p ?o }", "ASK"),
        ("", ""),
        ("INSERT DATA { <a> <b> <c> }", ""),
    ],
)
def test_the_kind_of_a_query_is_its_first_query_keyword(query, form):
    assert query_form(query) == form


def test_a_keyword_inside_an_iri_or_a_string_is_not_the_form():
    assert query_form('PREFIX x: <https://example.org/SELECT#> ASK { ?s ?p "SELECT" }') == "ASK"


# ── windowed: the page asked for, as a LIMIT and an OFFSET at the end of the query ──

LISTING = "SELECT ?s ?p ?o WHERE { ?s ?p ?o } ORDER BY ?s"
FIRST = Window(25, 0)
LATER_PAGE = Window(25, 25)
SMALL = Window(5, 0)


def test_a_query_without_limit_gets_one_row_more_than_the_page_so_that_more_is_known():
    assert windowed(LISTING, FIRST) == LISTING + LIMIT_26


def test_a_later_page_gets_an_offset_too():
    assert windowed(LISTING, LATER_PAGE) == LISTING + " LIMIT 26 OFFSET 25"


def test_the_order_by_is_kept_in_front_of_the_limit_so_that_pages_are_stable():
    out = windowed(LISTING, FIRST)

    assert out.index("ORDER BY") < out.index("LIMIT")


def test_a_limit_smaller_than_the_page_is_kept():
    assert windowed(LISTING + LIMIT_10, FIRST) == LISTING + LIMIT_10


def test_a_limit_larger_than_the_page_is_cut_to_the_page_and_a_spare_row():
    assert windowed(LISTING + " LIMIT 100", SMALL) == LISTING + " LIMIT 6"


def test_a_limit_of_the_exact_page_size_asks_for_no_spare_row():
    assert windowed(LISTING + " LIMIT 5", SMALL) == LISTING + " LIMIT 5"


def test_the_offset_the_query_wrote_is_added_to_the_page_s():
    assert windowed(LISTING + " OFFSET 7", LATER_PAGE) == LISTING + " LIMIT 26 OFFSET 32"


def test_a_limit_and_an_offset_in_either_order_are_both_understood():
    one = windowed(LISTING + " LIMIT 30 OFFSET 2", FIRST)
    other = windowed(LISTING + " OFFSET 2 LIMIT 30", FIRST)

    assert one == other == LISTING + " LIMIT 26 OFFSET 2"


def test_the_page_after_the_last_row_of_a_limited_query_asks_for_nothing_more():
    assert windowed(LISTING + " LIMIT 30", LATER_PAGE) == LISTING + " LIMIT 5 OFFSET 25"


def test_a_page_wholly_beyond_the_limit_asks_for_zero_rows():
    assert windowed(LISTING + LIMIT_10, LATER_PAGE) == LISTING + " LIMIT 0 OFFSET 25"


def test_the_word_limit_is_case_insensitive():
    assert windowed(LISTING + " limit 3", FIRST) == LISTING + " LIMIT 3"


def test_a_limit_in_a_string_an_iri_or_a_comment_is_not_the_queries_limit():
    query = 'SELECT ?s WHERE { ?s <https://example.org/LIMIT#9> "LIMIT 9" } # LIMIT 9'

    out = windowed(query, FIRST)

    assert out == 'SELECT ?s WHERE { ?s <https://example.org/LIMIT#9> "LIMIT 9" } LIMIT 26'


def test_a_limit_inside_a_subquery_is_left_alone_and_the_page_is_added_at_the_end():
    query = "SELECT ?s WHERE { { SELECT ?s WHERE { ?s ?p ?o } LIMIT 3 } }"

    assert windowed(query, FIRST) == query + LIMIT_26


def test_a_group_by_and_having_stay_in_front_of_the_limit():
    query = "SELECT ?p (COUNT(*) AS ?n) WHERE { ?s ?p ?o } GROUP BY ?p HAVING (COUNT(*) > 1)"

    assert windowed(query, FIRST) == query + LIMIT_26


def test_an_ask_is_left_as_it_is():
    assert windowed(ASK_S_P_O, FIRST) == ASK_S_P_O


def test_a_construct_is_left_as_it_is():
    query = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"

    assert windowed(query, FIRST) == query


def test_a_values_block_after_the_modifiers_cannot_be_windowed_safely():
    query = "SELECT ?s WHERE { ?s ?p ?o } VALUES ?s { <https://example.org/a> }"

    assert windowed(query, FIRST) is None


def test_a_query_with_no_group_to_end_cannot_be_windowed():
    assert windowed(SELECT, FIRST) is None


def test_the_end_of_the_first_group_is_the_end_of_the_first_group():
    assert _end_of_group("{a}{b}") == len("{a}") - 1
    assert _end_of_group("{a} {") is None


def test_a_limit_written_right_against_the_closing_brace_is_still_the_querys_limit():
    assert windowed("SELECT ?s WHERE {?s ?p ?o}LIMIT 5", Window(25, 0)) == (
        "SELECT ?s WHERE {?s ?p ?o} LIMIT 5"
    )


def test_a_hash_inside_a_string_after_the_group_does_not_start_a_comment():
    query = 'SELECT ?s WHERE { ?s ?p ?o } GROUP BY ?s HAVING (STR(?s) != "a#b") LIMIT 5 # note'

    assert windowed(query, Window(25, 0)) == (
        'SELECT ?s WHERE { ?s ?p ?o } GROUP BY ?s HAVING (STR(?s) != "a#b") LIMIT 5'
    )
