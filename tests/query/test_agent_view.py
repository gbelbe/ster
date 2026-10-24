"""What a model is given of a SPARQL answer and of the vocabulary: the policy, not the cutting.

``query_shaping`` knows how to cut; this module decides how much, so the numbers live in one place and a new
audience (a different model, a bigger budget) is a different set of numbers, not a different code path.
"""

from __future__ import annotations

import pytest

from ster import agent_view
from ster.query_shaping import Window

LABEL = "label"
CONCEPT = "concept"
PREFIXES_ = "prefixes"
PREFIXED = "prefixed"
SHAPE = "shape"
NAMESPACES = "namespaces"
PREDICATES_ = "predicates"
TYPES_ = "types"
PREDICATES_MORE = "predicates_more"
NOT_READ = "not_read"
CLASSES = "classes"
LINKS = "links"
SKOS_PREFLABEL = "skos:prefLabel"
ZOO_DOG = "zoo:Dog"
ZOO_CAT = "zoo:Cat"
RESULTS = "results"
HTTPS_EXAMPLE_ORG_ZOO_CAT = "https://example.org/zoo#Cat"

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

NS = "https://example.org/zoo#"
SKOS = "https://www.w3.org/2004/02/skos/core#"
DC = "https://purl.org/dc/terms/"
PREFIXES = {"zoo": NS, "ex": "https://example.org/"}
TRACE = {"run_id": "r", "enabled": True}
SHOWN = 25
PREDICATES = 30
TYPES = 15
BIG = 100
ASK_TOO_MUCH = 10**6
LATER = 50
MANY_PREDICATES = 10
MANY_TYPES = 6
KEPT_PREDICATES = 4
KEPT_TYPES = 2


def _payload(rows: list[list[str]]) -> dict:
    return {"columns": ["s"], "rows": rows, "trace": TRACE}


# ── the numbers ───────────────────────────────────────────────────────────────


def test_a_model_is_given_twenty_five_rows_thirty_predicates_and_fifteen_types():
    assert agent_view.AGENT_ROW_LIMIT == SHOWN
    assert agent_view.AGENT_PREDICATES == PREDICATES
    assert agent_view.AGENT_TYPES == TYPES


def test_with_nothing_asked_the_window_is_the_default_page():
    assert agent_view.agent_window(None, None) == Window(agent_view.AGENT_ROW_LIMIT, 0)


def test_a_model_may_ask_for_more_rows_up_to_the_maximum():
    assert agent_view.agent_window(BIG, 0).limit == BIG
    assert agent_view.agent_window(ASK_TOO_MUCH, 0).limit == agent_view.AGENT_ROW_LIMIT_MAX


def test_a_model_may_ask_for_a_later_page():
    assert agent_view.agent_window(None, LATER) == Window(agent_view.AGENT_ROW_LIMIT, LATER)


# ── shape_answer ──────────────────────────────────────────────────────────────


def test_the_uris_of_an_answer_are_written_as_prefixed_names_with_the_table_used():
    out = agent_view.shape_answer(_payload([[NS + "Dog"], [NS + "Cat"]]), PREFIXES)

    assert out["rows"] == [[ZOO_DOG], [ZOO_CAT]]
    assert out[PREFIXES_] == {"zoo": NS}


def test_an_answer_without_known_prefixes_has_no_prefix_table():
    rows = [["https://elsewhere.org/Dog"]]

    out = agent_view.shape_answer(_payload(rows), PREFIXES)

    assert out["rows"] == rows
    assert PREFIXES_ not in out


def test_the_paging_keys_and_the_rest_of_the_payload_travel_with_the_answer():
    base = {**_payload([[NS + "Dog"]]), "truncated": True, "next_offset": SHOWN, "view_url": "u"}

    out = agent_view.shape_answer(base, PREFIXES)

    assert out["truncated"] is True
    assert out["next_offset"] == SHOWN
    assert out["view_url"] == "u"
    assert out["trace"] == TRACE


def test_shaping_an_answer_does_not_change_the_payload_it_was_given():
    base = _payload([[NS + "Dog"]])

    agent_view.shape_answer(base, PREFIXES)

    assert base["rows"] == [[NS + "Dog"]]
    assert PREFIXES_ not in base


# ── shape_vocabulary ──────────────────────────────────────────────────────────


def _entry(name: str) -> dict:
    return {"uri": f"{NS}{name}", PREFIXED: f"zoo:{name}"}


def _vocabulary(predicates: int = 3, types: int = 2) -> dict:
    return {
        SHAPE: "skos",
        NAMESPACES: {
            "zoo": NS,
            "skos": "https://www.w3.org/2004/02/skos/core#",
            "ex": "https://example.org/",
        },
        PREDICATES_: [_entry(f"p{i}") for i in range(predicates)],
        "label_predicates": [SKOS_PREFLABEL],
        "hierarchy_predicates": ["skos:broader"],
        TYPES_: [_entry(f"T{i}") for i in range(types)],
        "languages": ["en", "fr"],
    }


def test_a_vocabulary_that_fits_keeps_every_term_as_a_name():
    out = agent_view.shape_vocabulary(_vocabulary(3, 2), predicates=5, types=5)

    assert out[PREDICATES_] == ["zoo:p0", "zoo:p1", "zoo:p2"]
    assert out[TYPES_] == ["zoo:T0", "zoo:T1"]
    assert PREDICATES_MORE not in out
    assert "types_more" not in out


def test_a_long_vocabulary_is_cut_to_the_most_relevant_and_says_how_many_are_left():
    out = agent_view.shape_vocabulary(
        _vocabulary(MANY_PREDICATES, MANY_TYPES), predicates=KEPT_PREDICATES, types=KEPT_TYPES
    )

    assert out[PREDICATES_] == ["zoo:p0", "zoo:p1", "zoo:p2", "zoo:p3"]
    assert out[PREDICATES_MORE] == MANY_PREDICATES - KEPT_PREDICATES
    assert len(out[TYPES_]) == KEPT_TYPES
    assert out["types_more"] == MANY_TYPES - KEPT_TYPES


def test_no_limit_keeps_the_whole_vocabulary():
    out = agent_view.shape_vocabulary(
        _vocabulary(MANY_PREDICATES, MANY_TYPES), predicates=None, types=None
    )

    assert len(out[PREDICATES_]) == MANY_PREDICATES
    assert len(out[TYPES_]) == MANY_TYPES


def test_only_the_namespaces_of_the_terms_still_shown_are_kept():
    out = agent_view.shape_vocabulary(_vocabulary(3, 2), predicates=5, types=5)

    # zoo is used by the shown terms and skos by the label and hierarchy predicates; ex by nothing
    assert set(out[NAMESPACES]) == {"zoo", "skos"}


def test_the_rest_of_the_vocabulary_is_kept_as_it_is():
    out = agent_view.shape_vocabulary(_vocabulary(), predicates=5, types=5)

    assert out[SHAPE] == "skos"
    assert out["label_predicates"] == [SKOS_PREFLABEL]
    assert out["hierarchy_predicates"] == ["skos:broader"]
    assert out["languages"] == ["en", "fr"]


def test_a_term_with_no_bound_prefix_needs_no_namespace():
    vocab = _vocabulary(0, 0)
    vocab[PREDICATES_] = [{"uri": "https://x.org/a", PREFIXED: "<https://x.org/a>"}]

    out = agent_view.shape_vocabulary(vocab, predicates=5, types=5)

    assert out[PREDICATES_] == ["<https://x.org/a>"]
    assert "zoo" not in out[NAMESPACES]


def test_a_failed_vocabulary_is_passed_on_untouched():
    failure = {"error": "no_source_file", "message": "nothing to read"}

    assert agent_view.shape_vocabulary(failure, predicates=5, types=5) == failure


def test_shaping_a_vocabulary_does_not_change_the_one_it_was_given():
    vocab = _vocabulary(MANY_PREDICATES, MANY_TYPES)

    agent_view.shape_vocabulary(vocab, predicates=KEPT_TYPES, types=KEPT_TYPES)

    assert len(vocab[PREDICATES_]) == MANY_PREDICATES
    assert "uri" in vocab[PREDICATES_][0]


@pytest.mark.parametrize("count", [0, 1])
def test_a_vocabulary_can_be_cut_to_nothing_or_one(count):
    out = agent_view.shape_vocabulary(_vocabulary(3, 3), predicates=count, types=count)

    assert len(out[PREDICATES_]) == count
    assert out[PREDICATES_MORE] == 3 - count


# ── which namespaces a shaped vocabulary still needs ──────────────────────────


def _bare_vocabulary(**keys) -> dict:
    return {
        SHAPE: "skos",
        NAMESPACES: {"zoo": NS, "skos": SKOS, "dc": DC},
        PREDICATES_: [],
        TYPES_: [],
        **keys,
    }


def test_a_namespace_only_the_label_predicates_write_is_kept():
    out = agent_view.shape_vocabulary(_bare_vocabulary(label_predicates=[SKOS_PREFLABEL]), 5, 5)

    assert set(out[NAMESPACES]) == {"skos"}


def test_a_namespace_only_the_hierarchy_predicates_write_is_kept():
    out = agent_view.shape_vocabulary(_bare_vocabulary(hierarchy_predicates=["dc:isPartOf"]), 5, 5)

    assert set(out[NAMESPACES]) == {"dc"}


def test_a_vocabulary_without_label_or_hierarchy_predicates_keeps_only_what_its_terms_write():
    vocabulary = _bare_vocabulary(predicates=[{PREFIXED: "zoo:p"}])

    out = agent_view.shape_vocabulary(vocabulary, 5, 5)

    assert set(out[NAMESPACES]) == {"zoo"}


@pytest.mark.parametrize(
    ("name", "prefix"),
    [(ZOO_DOG, "zoo"), ("a:b:c", "a"), ("<https://x.org/a:b>", None), ("<zoo:Dog>", None)],
)
def test_the_prefix_a_term_is_written_with(name, prefix):
    assert agent_view._prefix_of(name) == prefix


# ── which prefixes a session still has to be told ─────────────────────────────

OTHER_NS = "https://example.org/other#"


def test_a_session_that_was_told_nothing_is_sent_every_prefix():
    used = {"zoo": NS, "dc": DC}

    assert agent_view.unsent_prefixes(used, {}) == used


def test_only_the_prefixes_not_yet_sent_are_sent():
    assert agent_view.unsent_prefixes({"zoo": NS, "dc": DC}, {"zoo": NS}) == {"dc": DC}


def test_nothing_is_sent_when_everything_was():
    assert agent_view.unsent_prefixes({"zoo": NS}, {"zoo": NS, "dc": DC}) == {}


def test_a_prefix_bound_to_another_namespace_than_before_is_sent_again():
    assert agent_view.unsent_prefixes({"zoo": OTHER_NS}, {"zoo": NS}) == {"zoo": OTHER_NS}


# ── search hits ───────────────────────────────────────────────────────────────

DOG = {"uri": NS + "Dog", LABEL: "Dog", "kind": CONCEPT}
CAT = {"uri": NS + "Cat", LABEL: "Cat", "kind": CONCEPT}
STRANGER = {"uri": "https://elsewhere.org/Fish", LABEL: "Fish", "kind": "class"}


def test_hits_have_their_uris_written_as_prefixed_names_with_the_table_used():
    out = agent_view.shape_hits([DOG, CAT], {"zoo": NS, "dc": DC})

    assert [hit["uri"] for hit in out[RESULTS]] == [ZOO_DOG, ZOO_CAT]
    assert out[PREFIXES_] == {"zoo": NS}


def test_hits_keep_their_other_fields_and_their_order():
    out = agent_view.shape_hits([CAT, DOG], {"zoo": NS})

    assert out[RESULTS] == [
        {"uri": ZOO_CAT, LABEL: "Cat", "kind": CONCEPT},
        {"uri": ZOO_DOG, LABEL: "Dog", "kind": CONCEPT},
    ]


def test_a_hit_outside_every_known_namespace_stays_whole():
    out = agent_view.shape_hits([STRANGER], {"zoo": NS})

    assert out[RESULTS] == [STRANGER]
    assert PREFIXES_ not in out


def test_no_hit_is_an_empty_list_and_no_table():
    assert agent_view.shape_hits([], {"zoo": NS}) == {RESULTS: []}


def test_shaping_hits_does_not_change_the_hits_it_was_given():
    hits = [dict(DOG)]

    agent_view.shape_hits(hits, {"zoo": NS})

    assert hits == [DOG]


def test_unread_predicates_reach_the_agent_as_unknown_not_as_none_regression():
    # Root cause: a predicate list that could not be read was an empty list, read as "this graph has none".
    vocabulary = {
        PREDICATES_: None,
        TYPES_: [{"uri": "https://example.org/T", PREFIXED: "<https://example.org/T>"}],
        NAMESPACES: {},
        NOT_READ: [{"part": "the object properties", "reason": "timed out"}],
    }

    shaped = agent_view.shape_vocabulary(vocabulary, predicates=None, types=None)

    assert shaped[PREDICATES_] is None
    assert shaped[NOT_READ] == vocabulary[NOT_READ]
    assert PREDICATES_MORE not in shaped


MANY = 100


def _vocabulary_with(**sections) -> dict:
    return {
        PREDICATES_: [],
        TYPES_: [],
        NAMESPACES: {},
        CLASSES: [],
        LINKS: [],
        "attributes": [],
        **sections,
    }


def test_the_links_the_attributes_and_the_classes_are_cut_and_say_how_many_were_left_out_regression():
    # Root cause: the sections added for an endpoint were not capped; a real one gave 379 links and 58 classes,
    # 93,000 characters in one answer, in the context of a model that was only meant to orient itself.
    link = {"predicate": "p", "from": "A", "to": "B"}
    shaped = agent_view.shape_vocabulary(
        _vocabulary_with(
            links=[link] * MANY,
            attributes=[link] * MANY,
            classes=[{"uri": "u", PREFIXED: "c"}] * MANY,
        ),
        predicates=None,
        types=None,
    )

    assert len(shaped[LINKS]) == agent_view.AGENT_LINKS
    assert len(shaped["attributes"]) == agent_view.AGENT_ATTRIBUTES
    assert len(shaped[CLASSES]) == agent_view.AGENT_CLASSES
    assert shaped["links_more"] == MANY - agent_view.AGENT_LINKS
    assert shaped["attributes_more"] == MANY - agent_view.AGENT_ATTRIBUTES
    assert shaped["classes_more"] == MANY - agent_view.AGENT_CLASSES


def test_the_classes_are_told_as_names_like_the_types():
    shaped = agent_view.shape_vocabulary(
        _vocabulary_with(classes=[{"uri": "https://x/A", PREFIXED: "x:A"}]),
        predicates=None,
        types=None,
    )

    assert shaped[CLASSES] == ["x:A"]


def test_a_section_within_its_cap_has_no_more_marker():
    shaped = agent_view.shape_vocabulary(
        _vocabulary_with(links=[{"predicate": "p", "from": "A", "to": "B"}]),
        predicates=None,
        types=None,
    )

    assert "links_more" not in shaped
    assert len(shaped[LINKS]) == 1


def test_a_section_that_could_not_be_read_stays_unknown_not_empty():
    shaped = agent_view.shape_vocabulary(
        _vocabulary_with(classes=None), predicates=None, types=None
    )

    assert shaped[CLASSES] is None


def test_a_vocabulary_without_these_sections_is_shaped_as_before():
    shaped = agent_view.shape_vocabulary(
        {PREDICATES_: [], TYPES_: [], NAMESPACES: {}}, predicates=None, types=None
    )

    assert set(shaped) == {PREDICATES_, TYPES_, NAMESPACES}


def test_the_type_of_a_hit_is_written_short_like_its_address():
    prefixes = {"z": "https://example.org/zoo#"}
    hits = [
        {
            "uri": HTTPS_EXAMPLE_ORG_ZOO_CAT,
            "type": "https://example.org/zoo#Animal",
            TYPES_: ["https://example.org/zoo#Animal", "https://example.org/zoo#Pet"],
            LABEL: "Cat",
        }
    ]

    shaped = agent_view.shape_hits(hits, prefixes)

    assert shaped[RESULTS] == [
        {"uri": "z:Cat", "type": "z:Animal", TYPES_: ["z:Animal", "z:Pet"], LABEL: "Cat"}
    ]
    assert shaped[PREFIXES_] == prefixes


def test_a_hit_without_a_type_is_shaped_as_before():
    shaped = agent_view.shape_hits([{"uri": HTTPS_EXAMPLE_ORG_ZOO_CAT}], {})

    assert shaped == {RESULTS: [{"uri": HTTPS_EXAMPLE_ORG_ZOO_CAT}]}
