"""Resolving any entity to its moments — instants, and the spans a file declares.

The rule this module exists to enforce: a temporal datatype places a point, and
only a declared pair of predicates makes a span. Guessing an interval from two
dates sitting on the same entity is what these tests are here to prevent — on
the file this was built against it would have drawn five bars out of six wrong,
pairing each document's own date with the date it was read.
"""

from __future__ import annotations

import pytest
import rdflib

from ster.viz_timeline import time_shapes

TARGETS_PER_PREDICATE = 2

INSTANT = "instant"
CHECKOUT = "Checkout"
CLASS = "class"
WHEN_YEAR = "when:year"
WHEN_QUARTER = "when:quarter"
WHEN_MONTH = "when:month"
_2026_08_18 = "2026-08-18"
PREDICATE = "predicate"
_2025_01_01 = "2025-01-01"
SWIMLANELABEL = "swimlaneLabel"
STORY = "Story"
TARGETS = "targets"
GROUPLABEL = "groupLabel"

TWO = 2  # moments, or items, in the cases below that count them
FOUR = 4  # 2 products x 2 statuses
NS = "https://example.org/time#"

_PREFIXES = (
    "@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .\n"
    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    "@prefix owl:  <http://www.w3.org/2002/07/owl#> .\n"
    "@prefix prov: <http://www.w3.org/ns/prov#> .\n"
    "@prefix st:   <https://ster.dev/ns/time#> .\n"
    f"@prefix ex:   <{NS}> .\n"
)


def _graph(turtle: str) -> rdflib.Graph:
    graph = rdflib.Graph()
    graph.parse(data=_PREFIXES + turtle, format="turtle")
    return graph


def _node(local: str) -> rdflib.URIRef:
    return rdflib.URIRef(NS + local)


# ── detection is by datatype, never by predicate name ─────────────────────────


def test_a_date_on_any_predicate_is_a_moment() -> None:
    graph = _graph('ex:a ex:whenever "2026-08-18"^^xsd:date .')
    moments = time_shapes.moments_of(graph, _node("a"))
    assert [m.start for m in moments] == [_2026_08_18]
    assert moments[0].kind == INSTANT


def test_a_bare_year_is_placeable() -> None:
    graph = _graph('ex:a ex:signed "1977"^^xsd:gYear .')
    assert time_shapes.is_dated(graph, _node("a"))


def test_a_string_that_looks_like_a_date_is_not_one() -> None:
    graph = _graph('ex:a ex:when "2026-08-18" .')
    assert not time_shapes.is_dated(graph, _node("a"))
    assert not time_shapes.anything_dated(graph)


def test_a_duration_is_not_placeable_on_an_axis() -> None:
    graph = _graph('ex:a ex:lasts "P1M"^^xsd:duration .')
    assert not time_shapes.is_dated(graph, _node("a"))


# ── two dates are two instants until the file says otherwise ──────────────────


def test_two_unrelated_dates_stay_two_instants() -> None:
    """The bug this module was written to avoid: a document approved in 2022 and
    read in 2026 is not a four-year event."""
    graph = _graph(
        'ex:plu ex:approved "2022-02-01"^^xsd:date ;\n'
        '       prov:generatedAtTime "2026-09-15"^^xsd:date .'
    )
    moments = time_shapes.moments_of(graph, _node("plu"))
    assert len(moments) == TWO
    assert all(m.kind == INSTANT for m in moments)


def test_a_declared_pair_makes_one_interval() -> None:
    graph = _graph(
        "ex:Delay st:interval [ st:from ex:startsOn ; st:to ex:endsOn ] .\n"
        'ex:d a ex:Delay ; ex:startsOn "2026-08-18"^^xsd:date ;\n'
        '     ex:endsOn "2026-09-18"^^xsd:date .'
    )
    moments = time_shapes.moments_of(graph, _node("d"))
    assert len(moments) == 1
    assert (moments[0].start, moments[0].end) == (_2026_08_18, "2026-09-18")
    assert moments[0].kind == "interval"


def test_a_standard_pair_needs_no_declaration() -> None:
    graph = _graph(
        'ex:run prov:startedAtTime "2026-09-15T10:00:00"^^xsd:dateTime ;\n'
        '       prov:endedAtTime "2026-09-15T10:05:00"^^xsd:dateTime .'
    )
    moments = time_shapes.moments_of(graph, _node("run"))
    assert [m.kind for m in moments] == ["interval"]


def test_a_pair_pointing_at_itself_is_refused() -> None:
    """A zero-length bar is a date written twice, not a span the reader can see."""
    graph = _graph(
        "ex:Task st:interval [ st:from ex:due ; st:to ex:due ] .\n"
        'ex:t a ex:Task ; ex:due "2026-09-16"^^xsd:date .'
    )
    assert time_shapes.declared_pairs(graph) == frozenset()
    assert [m.kind for m in time_shapes.moments_of(graph, _node("t"))] == [INSTANT]


def test_a_half_stated_span_stays_an_instant() -> None:
    graph = _graph(
        "ex:Delay st:interval [ st:from ex:startsOn ; st:to ex:endsOn ] .\n"
        'ex:d a ex:Delay ; ex:startsOn "2026-08-18"^^xsd:date .'
    )
    assert [m.kind for m in time_shapes.moments_of(graph, _node("d"))] == [INSTANT]


# ── reach: a thing's dates include those of what points at it ─────────────────


def test_reach_is_inward_not_outward() -> None:
    graph = _graph(
        'ex:event ex:on "2026-08-18"^^xsd:date ; ex:of ex:procedure .\n'
        "ex:procedure ex:concerns ex:parcel .\n"
        'ex:parcel ex:surveyed "1810-01-01"^^xsd:date .'
    )
    reached = time_shapes.dated_from(graph, _node("procedure"))
    assert NS + "event" in reached
    # The parcel is downstream of the procedure, so its date is not the
    # procedure's — following links outward is how a selection ends up owning
    # every date in the file.
    assert NS + "parcel" not in reached


# ── lanes and items ───────────────────────────────────────────────────────────


def test_the_lane_is_the_most_specific_class() -> None:
    graph = _graph(
        "ex:Event a owl:Class ; rdfs:label 'Event' .\n"
        "ex:Deposit a owl:Class ; rdfs:subClassOf ex:Event ; rdfs:label 'Deposit' .\n"
        'ex:e a ex:Event, ex:Deposit ; ex:on "2026-08-18"^^xsd:date .'
    )
    assert time_shapes.lane_of(graph, _node("e")) == (NS + "Deposit", "Deposit")


def test_one_item_per_moment_not_per_entity() -> None:
    graph = _graph(
        'ex:doc rdfs:label "Notice" ; ex:issued "2026-02-01"^^xsd:date ;\n'
        '       prov:generatedAtTime "2026-09-15"^^xsd:date .'
    )
    items = time_shapes.timeline_items(graph, [NS + "doc"])
    assert len(items) == TWO
    assert {item["label"] for item in items} == {"Notice"}
    assert {item["id"] for item in items} == {NS + "doc#0", NS + "doc#1"}


def test_provenance_and_annotation_moments_are_marked_auxiliary() -> None:
    graph = _graph(
        "ex:annotated a owl:AnnotationProperty .\n"
        'ex:doc ex:published "2026-02-01"^^xsd:date ;\n'
        '       ex:annotated "2026-09-15"^^xsd:date ;\n'
        '       prov:generatedAtTime "2026-09-16"^^xsd:date .'
    )
    items = time_shapes.timeline_items(graph, [NS + "doc"])
    by_predicate = {item[PREDICATE]: item["auxiliary"] for item in items}
    assert by_predicate[NS + "published"] is False
    assert by_predicate[NS + "annotated"] is True
    assert by_predicate["http://www.w3.org/ns/prov#generatedAtTime"] is True


def test_only_prov_moments_are_marked_provenance() -> None:
    """An annotation is auxiliary too, but it is not provenance and is not coloured as such."""
    graph = _graph(
        "ex:annotated a owl:AnnotationProperty .\n"
        'ex:doc ex:published "2026-02-01"^^xsd:date ;\n'
        '       ex:annotated "2026-09-15"^^xsd:date ;\n'
        '       prov:generatedAtTime "2026-09-16"^^xsd:date .'
    )
    items = time_shapes.timeline_items(graph, [NS + "doc"])
    by_predicate = {item[PREDICATE]: item["provenance"] for item in items}
    assert by_predicate[NS + "published"] is False
    assert by_predicate[NS + "annotated"] is False
    assert by_predicate["http://www.w3.org/ns/prov#generatedAtTime"] is True


def test_items_are_ordered_and_span_covers_them() -> None:
    graph = _graph('ex:a ex:on "2026-08-18"^^xsd:date .\nex:b ex:on "1977"^^xsd:gYear .')
    items = time_shapes.timeline_items(graph, [NS + "a", NS + "b"])
    assert [item["start"] for item in items] == ["1977", _2026_08_18]
    assert time_shapes.span_of(items) == ("1977-01-01", _2026_08_18)


def test_an_unknown_uri_is_skipped_not_invented() -> None:
    graph = _graph('ex:a ex:on "2026-08-18"^^xsd:date .')
    assert time_shapes.timeline_items(graph, ["https://example.org/absent"]) == []


# ── after/before filter moments, not the entities a query already picked ──────


def test_after_drops_an_earlier_moment_and_keeps_a_later_one() -> None:
    graph = _graph('ex:old ex:on "1977-09-07"^^xsd:date .\nex:new ex:on "2026-08-18"^^xsd:date .')
    items = time_shapes.timeline_items(graph, [NS + "old", NS + "new"], after=_2025_01_01)
    assert [item["uri"] for item in items] == [NS + "new"]


def test_before_drops_a_later_moment_and_keeps_an_earlier_one() -> None:
    graph = _graph('ex:old ex:on "1977-09-07"^^xsd:date .\nex:new ex:on "2026-08-18"^^xsd:date .')
    items = time_shapes.timeline_items(graph, [NS + "old", NS + "new"], before="2000-01-01")
    assert [item["uri"] for item in items] == [NS + "old"]


def test_between_keeps_only_what_falls_inside_both_bounds() -> None:
    graph = _graph(
        'ex:early ex:on "2024-01-01"^^xsd:date .\n'
        'ex:mid ex:on "2025-06-01"^^xsd:date .\n'
        'ex:late ex:on "2027-01-01"^^xsd:date .'
    )
    items = time_shapes.timeline_items(
        graph, [NS + "early", NS + "mid", NS + "late"], after=_2025_01_01, before="2026-01-01"
    )
    assert [item["uri"] for item in items] == [NS + "mid"]


def test_an_entity_dated_twice_can_lose_only_its_earlier_moment() -> None:
    """The bug the range filter was built to fix: a document approved in 2022 and
    read again (by a fetch, or a re-run) in 2026 must not vanish, or reappear
    with its 1977-style stale moment, when the caller asks for "after 2025"."""
    graph = _graph(
        'ex:doc ex:approved "2022-02-01"^^xsd:date ;\n       ex:read "2026-09-15"^^xsd:date .'
    )
    items = time_shapes.timeline_items(graph, [NS + "doc"], after=_2025_01_01)
    assert [item[PREDICATE] for item in items] == [NS + "read"]


def test_an_interval_overlapping_the_bound_is_kept_whole() -> None:
    """A span is one moment, not two instants to test separately — it is kept
    (not clipped) the instant either of its ends touches the requested range."""
    graph = _graph(
        "ex:Delay st:interval [ st:from ex:startsOn ; st:to ex:endsOn ] .\n"
        'ex:d a ex:Delay ; ex:startsOn "2024-12-01"^^xsd:date ;\n'
        '     ex:endsOn "2025-01-15"^^xsd:date .'
    )
    items = time_shapes.timeline_items(graph, [NS + "d"], after=_2025_01_01)
    assert len(items) == 1
    assert (items[0]["start"], items[0]["end"]) == ("2024-12-01", "2025-01-15")


def test_an_interval_entirely_before_the_bound_is_dropped() -> None:
    graph = _graph(
        "ex:Delay st:interval [ st:from ex:startsOn ; st:to ex:endsOn ] .\n"
        'ex:d a ex:Delay ; ex:startsOn "2020-01-01"^^xsd:date ;\n'
        '     ex:endsOn "2020-02-01"^^xsd:date .'
    )
    assert time_shapes.timeline_items(graph, [NS + "d"], after=_2025_01_01) == []


def test_a_bound_of_a_bare_year_compares_against_full_dates_by_meaning() -> None:
    """ "2025" must mean the start of that year, not "shorter, therefore earlier"."""
    graph = _graph('ex:a ex:on "2025-01-01"^^xsd:date .\nex:b ex:on "2024-12-31"^^xsd:date .')
    items = time_shapes.timeline_items(graph, [NS + "a", NS + "b"], after="2025")
    assert [item["uri"] for item in items] == [NS + "a"]


# ── swimlanes: grouping by a link the file already has ────────────────────────

_ROADMAP = (
    "ex:Story a owl:Class ; rdfs:label 'Story' .\n"
    "ex:Checkout rdfs:label 'Checkout' . ex:Search rdfs:label 'Search' . ex:Admin rdfs:label 'Admin' .\n"
    'ex:s1 a ex:Story ; ex:product ex:Checkout ; ex:due "2026-03-01"^^xsd:date .\n'
    'ex:s2 a ex:Story ; ex:product ex:Checkout ; ex:due "2026-04-01"^^xsd:date .\n'
    'ex:s3 a ex:Story ; ex:product ex:Search ; ex:due "2026-05-01"^^xsd:date .\n'
    'ex:s4 a ex:Story ; ex:due "2026-06-01"^^xsd:date .\n'
)
_STORIES = [NS + f"s{i}" for i in (1, 2, 3, 4)]
_BY_PRODUCT = "link:" + NS + "product"


def test_items_carry_no_swimlane_unless_asked() -> None:
    items = time_shapes.timeline_items(_graph(_ROADMAP), _STORIES)

    assert {(i["swimlane"], i[SWIMLANELABEL]) for i in items} == {("", "")}


def test_grouping_by_a_link_puts_each_story_in_its_products_swimlane() -> None:
    items = time_shapes.timeline_items(_graph(_ROADMAP), _STORIES, group_by=_BY_PRODUCT)

    lane = {i["uri"]: i[SWIMLANELABEL] for i in items}
    assert lane[NS + "s1"] == lane[NS + "s2"] == CHECKOUT
    assert lane[NS + "s3"] == "Search"


def test_a_story_with_no_product_is_not_lost_it_gets_a_lane_that_says_so() -> None:
    items = time_shapes.timeline_items(_graph(_ROADMAP), _STORIES, group_by=_BY_PRODUCT)

    orphan = next(i for i in items if i["uri"] == NS + "s4")
    assert orphan[SWIMLANELABEL] == time_shapes.NO_SWIMLANE
    assert orphan["swimlane"] == ""


def test_the_class_lane_is_still_there_inside_a_swimlane() -> None:
    items = time_shapes.timeline_items(_graph(_ROADMAP), _STORIES, group_by=_BY_PRODUCT)

    assert {i[GROUPLABEL] for i in items} == {STORY}


def test_a_link_can_be_followed_backwards() -> None:
    graph = _graph(
        "ex:Checkout rdfs:label 'Checkout' ; ex:hasStory ex:s1, ex:s2 .\n"
        "ex:Search rdfs:label 'Search' ; ex:hasStory ex:s3 .\n"
        'ex:s1 ex:due "2026-03-01"^^xsd:date . ex:s2 ex:due "2026-04-01"^^xsd:date .\n'
        'ex:s3 ex:due "2026-05-01"^^xsd:date .'
    )

    items = time_shapes.timeline_items(
        graph, [NS + "s1", NS + "s2", NS + "s3"], group_by="inverse:" + NS + "hasStory"
    )

    assert {i["uri"]: i[SWIMLANELABEL] for i in items} == {
        NS + "s1": CHECKOUT,
        NS + "s2": CHECKOUT,
        NS + "s3": "Search",
    }


def test_a_story_in_two_products_appears_in_both_with_distinct_ids() -> None:
    graph = _graph(
        "ex:A rdfs:label 'A' . ex:B rdfs:label 'B' .\n"
        'ex:s ex:product ex:A, ex:B ; ex:due "2026-03-01"^^xsd:date .'
    )

    items = time_shapes.timeline_items(graph, [NS + "s"], group_by=_BY_PRODUCT)

    assert sorted(i[SWIMLANELABEL] for i in items) == ["A", "B"]
    assert len({i["id"] for i in items}) == TWO  # a click must still name one of them


def test_the_offered_groupings_are_the_links_that_make_a_usable_lane_set() -> None:
    found = time_shapes.groupings(_graph(_ROADMAP), _STORIES)

    product = next(g for g in found if g["by"] == _BY_PRODUCT)
    assert (product["kind"], product["label"], product[TARGETS], product["covers"]) == (
        "link",
        "product",
        2,
        3,
    )


def test_a_link_to_a_single_thing_is_not_offered_as_a_grouping() -> None:
    graph = _graph(
        "ex:P rdfs:label 'P' .\n"
        'ex:a ex:product ex:P ; ex:due "2026-03-01"^^xsd:date .\n'
        'ex:b ex:product ex:P ; ex:due "2026-04-01"^^xsd:date .'
    )

    assert [
        g for g in time_shapes.groupings(graph, [NS + "a", NS + "b"]) if g["kind"] == "link"
    ] == []


def test_a_link_unique_to_each_entity_is_not_offered_as_a_grouping() -> None:
    many = time_shapes.SWIMLANE_LIMIT + 1
    turtle = "".join(
        f'ex:e{i} ex:revision ex:r{i} ; ex:due "2026-03-01"^^xsd:date . ex:r{i} rdfs:label "r{i}" .\n'
        for i in range(many)
    )

    found = time_shapes.groupings(_graph(turtle), [NS + f"e{i}" for i in range(many)])
    assert [g for g in found if g["kind"] == "link"] == []


def test_type_and_provenance_links_are_never_offered() -> None:
    graph = _graph(
        "ex:Story a owl:Class . ex:Other a owl:Class .\n"
        "ex:agent1 rdfs:label 'a1' . ex:agent2 rdfs:label 'a2' .\n"
        'ex:x a ex:Story ; prov:wasAttributedTo ex:agent1 ; ex:due "2026-03-01"^^xsd:date .\n'
        'ex:y a ex:Other ; prov:wasAttributedTo ex:agent2 ; ex:due "2026-04-01"^^xsd:date .'
    )

    found = time_shapes.groupings(graph, [NS + "x", NS + "y"])
    assert [g for g in found if g["kind"] in ("link", "inverse")] == []


# ── the other dimensions: class, a property's value, a time bucket ────────────

_STATUS = "value:" + NS + "status"
_MIXED = (
    "ex:Story a owl:Class ; rdfs:label 'Story' . ex:Bug a owl:Class ; rdfs:label 'Bug' .\n"
    'ex:a a ex:Story ; ex:status "open" ; ex:due "2026-02-10"^^xsd:date .\n'
    'ex:b a ex:Story ; ex:status "done" ; ex:due "2026-05-20"^^xsd:date .\n'
    'ex:c a ex:Bug ; ex:status "open" ; ex:due "2027-01-05"^^xsd:date .\n'
)
_MIXED_URIS = [NS + "a", NS + "b", NS + "c"]


@pytest.mark.parametrize(
    "by",
    [
        CLASS,
        "none",
        WHEN_YEAR,
        WHEN_QUARTER,
        WHEN_MONTH,
        "link:https://example.org/p",
        "inverse:urn:x:p",
        "value:http://example.org/p",
    ],
)
def test_the_dimensions_a_url_may_name(by: str) -> None:
    assert time_shapes.is_dimension(by)


@pytest.mark.parametrize(
    "by",
    [
        "",
        "when:decade",
        "link:",
        "link:not a url",
        "javascript:alert(1)",
        "value:ftp://x",
        "^http://x",
    ],
)
def test_anything_else_is_not_a_dimension(by: str) -> None:
    assert not time_shapes.is_dimension(by)


def test_swimlanes_by_class() -> None:
    items = time_shapes.timeline_items(_graph(_MIXED), _MIXED_URIS, group_by=CLASS)

    assert {i["uri"]: i[SWIMLANELABEL] for i in items} == {
        NS + "a": STORY,
        NS + "b": STORY,
        NS + "c": "Bug",
    }


def test_swimlanes_by_a_literal_value() -> None:
    items = time_shapes.timeline_items(_graph(_MIXED), _MIXED_URIS, group_by=_STATUS)

    assert {i["uri"]: i[SWIMLANELABEL] for i in items} == {
        NS + "a": "open",
        NS + "b": "done",
        NS + "c": "open",
    }


def test_a_date_is_never_taken_for_a_category_value() -> None:
    items = time_shapes.timeline_items(_graph(_MIXED), _MIXED_URIS, group_by="value:" + NS + "due")

    assert {i[SWIMLANELABEL] for i in items} == {time_shapes.NO_SWIMLANE}


@pytest.mark.parametrize(
    ("unit", "labels"),
    [
        ("year", ["2026", "2026", "2027"]),
        ("quarter", ["2026-Q1", "2026-Q2", "2027-Q1"]),
        ("month", ["2026-02", "2026-05", "2027-01"]),
    ],
)
def test_swimlanes_by_the_time_of_the_moment(unit: str, labels: list[str]) -> None:
    items = time_shapes.timeline_items(_graph(_MIXED), _MIXED_URIS, group_by="when:" + unit)

    assert [i[SWIMLANELABEL] for i in items] == labels  # items come back in date order


def test_a_bare_year_stays_in_its_year_rather_than_gaining_a_month() -> None:
    graph = _graph('ex:y ex:due "2026"^^xsd:gYear .')

    items = time_shapes.timeline_items(graph, [NS + "y"], group_by=WHEN_QUARTER)

    assert items[0][SWIMLANELABEL] == "2026"


def test_the_lane_inside_a_swimlane_can_be_another_dimension() -> None:
    items = time_shapes.timeline_items(_graph(_MIXED), _MIXED_URIS, group_by=CLASS, lane_by=_STATUS)

    assert {(i[SWIMLANELABEL], i[GROUPLABEL]) for i in items} == {
        (STORY, "open"),
        (STORY, "done"),
        ("Bug", "open"),
    }


def test_the_lane_can_be_left_out() -> None:
    items = time_shapes.timeline_items(_graph(_MIXED), _MIXED_URIS, group_by=CLASS, lane_by="none")

    assert {i[GROUPLABEL] for i in items} == {""}


def test_two_dimensions_of_two_values_each_still_give_unique_ids() -> None:
    graph = _graph(
        "ex:A rdfs:label 'A' . ex:B rdfs:label 'B' .\n"
        'ex:s ex:product ex:A, ex:B ; ex:status "x", "y" ; ex:due "2026-03-01"^^xsd:date .'
    )

    items = time_shapes.timeline_items(graph, [NS + "s"], group_by=_BY_PRODUCT, lane_by=_STATUS)

    assert len(items) == FOUR  # 2 products x 2 statuses: in every one of them
    assert len({i["id"] for i in items}) == FOUR


def test_every_kind_of_dimension_is_discovered_from_the_data() -> None:
    items = time_shapes.timeline_items(_graph(_MIXED), _MIXED_URIS)

    found = {g["by"]: g for g in time_shapes.groupings(_graph(_MIXED), _MIXED_URIS, items)}

    assert {CLASS, _STATUS, WHEN_YEAR, WHEN_QUARTER, WHEN_MONTH} <= set(found)
    assert found[CLASS][TARGETS] == TARGETS_PER_PREDICATE
    assert found[_STATUS][TARGETS] == TARGETS_PER_PREDICATE


def test_a_time_grain_is_offered_only_when_the_dates_span_it() -> None:
    graph = _graph('ex:a ex:due "2026-02-10"^^xsd:date . ex:b ex:due "2026-02-20"^^xsd:date .')
    items = time_shapes.timeline_items(graph, [NS + "a", NS + "b"])

    offered = {g["by"] for g in time_shapes.groupings(graph, [NS + "a", NS + "b"], items)}

    assert not {WHEN_YEAR, WHEN_QUARTER, WHEN_MONTH} & offered  # one bucket is no grouping


def test_prose_properties_are_not_offered_as_categories() -> None:
    graph = _graph(
        'ex:a rdfs:label "Alpha" ; rdfs:comment "one" ; ex:due "2026-03-01"^^xsd:date .\n'
        'ex:b rdfs:label "Beta" ; rdfs:comment "two" ; ex:due "2026-04-01"^^xsd:date .'
    )

    found = time_shapes.groupings(graph, [NS + "a", NS + "b"])

    assert [g for g in found if g["kind"] == "value"] == []
