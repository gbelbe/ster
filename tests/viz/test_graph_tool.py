"""The graph tool: it passes the conformance suite, says what it offers and why it refuses, and shapes triples."""

from __future__ import annotations

import pytest
import rdflib

from ster.result_profile import profile_of
from ster.viz_graph.payload import LABEL, NODES, graph_from_rows, no_graph, split_triple
from ster.viz_graph.tool import DEFAULT_QUERY, QUERY_ERROR, GraphTool
from ster.viz_kit.testing import VizToolConformance
from ster.viz_tool import ApiRequest, DataAccess, PageRequest, ViewRefused, ViewRequest

BASE = "https://ster.example.org"
SPARQL = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
EX = "https://example.org/"
KNOWS = f"<{EX}a> <{EX}knows> <{EX}b>"
LABELLED = f'<{EX}a> <http://www.w3.org/2000/01/rdf-schema#label> "Alpha"@en'
UNPROCESSABLE = 422
CONSTRUCT = "CONSTRUCT"
TRIPLE_COLUMN = ("triple",)
QUERY_TYPE = "query_type"  # the body key that says what form the rows came from
ROWS = "rows"
TRIPLES_GIVEN = 2  # the knows triple and the label triple


class TestGraph(VizToolConformance):
    tool = "graph"


class _Data:
    def __init__(self, turtle: str = "") -> None:
        self._graph = (
            rdflib.Graph().parse(data=turtle, format="turtle") if turtle else rdflib.Graph()
        )

    def graph(self) -> rdflib.Graph:
        return self._graph


def _offer(query_type: str, rows: list[list[str]]):
    profile = profile_of(TRIPLE_COLUMN, rows, query_type)
    return GraphTool().offer(profile, ViewRequest(SPARQL, BASE))


def _payload(body: dict, data: DataAccess | None = None):
    return GraphTool._payload(ApiRequest(body), data or _Data())


def test_a_construct_with_triples_is_offered_a_graph_of_them() -> None:
    offer = _offer(CONSTRUCT, [[KNOWS], [LABELLED]])

    assert offer.count == TRIPLES_GIVEN
    assert offer.url.startswith(f"{BASE}/views/graph/?q=CONSTRUCT")


def test_a_select_is_refused_with_what_would_fix_it() -> None:
    offer = _offer("SELECT", [["a"]])

    assert offer.url is None
    assert "CONSTRUCT or DESCRIBE" in offer.reason


def test_a_construct_that_returned_nothing_is_refused_with_why() -> None:
    offer = _offer(CONSTRUCT, [])

    assert offer.url is None
    assert "no triples" in offer.reason


def test_the_page_is_primed_with_the_query_it_was_given() -> None:
    page = GraphTool._page(PageRequest({"q": SPARQL}))

    assert f">{SPARQL}</textarea>" in page


def test_without_a_query_the_page_starts_from_the_default_one() -> None:
    assert DEFAULT_QUERY in GraphTool._page(PageRequest({}))


def test_an_embedded_page_marks_its_body() -> None:
    assert '<body class="embed">' in GraphTool._page(PageRequest({}, embed=True))


def test_a_query_with_markup_cannot_break_out_of_its_box() -> None:
    page = GraphTool._page(PageRequest({"q": "</textarea><script>alert(1)</script>"}))

    assert "</textarea><script>alert" not in page


def test_the_payload_has_a_node_for_each_end_of_a_link_and_an_edge_naming_the_relation() -> None:
    payload = _payload({ROWS: [[KNOWS]], QUERY_TYPE: CONSTRUCT})

    assert [n["id"] for n in payload[NODES]] == [f"{EX}a", f"{EX}b"]
    assert [(e["source"], e["target"], e[LABEL]) for e in payload["edges"]] == [
        (f"{EX}a", f"{EX}b", "knows")
    ]


def test_a_label_in_the_triples_names_its_node() -> None:
    payload = _payload({ROWS: [[KNOWS], [LABELLED]], QUERY_TYPE: CONSTRUCT})

    assert {n["id"]: n[LABEL] for n in payload[NODES]}[f"{EX}a"] == "Alpha"


def test_a_node_the_query_did_not_name_is_named_from_the_graph() -> None:
    data = _Data(f'<{EX}b> <http://www.w3.org/2000/01/rdf-schema#label> "Beta" .')

    payload = _payload({ROWS: [[KNOWS]], QUERY_TYPE: CONSTRUCT}, data)

    assert {n["id"]: n[LABEL] for n in payload[NODES]}[f"{EX}b"] == "Beta"


def test_an_individual_says_what_kind_of_thing_it_is() -> None:
    data = _Data(
        f'<{EX}a> a <{EX}Shop> . <{EX}Shop> <http://www.w3.org/2000/01/rdf-schema#label> "Shop" .'
    )

    payload = _payload({ROWS: [[KNOWS]], QUERY_TYPE: CONSTRUCT}, data)

    assert {n["id"]: n.get("kind") for n in payload[NODES]}[f"{EX}a"] == "Shop"


def test_a_cut_short_result_says_so() -> None:
    payload = _payload({ROWS: [[KNOWS]], QUERY_TYPE: CONSTRUCT, "truncated": True})

    assert payload["truncated"] is True


def test_rows_that_are_not_triples_draw_nothing_and_say_why() -> None:
    payload = _payload({ROWS: [["a"]], QUERY_TYPE: "SELECT"})

    assert (payload[NODES], payload["code"]) == ([], QUERY_ERROR)


@pytest.mark.parametrize(ROWS, ["x", [1], None])
def test_the_data_route_refuses_rows_it_cannot_read_as_unprocessable(rows) -> None:
    with pytest.raises(ViewRefused) as refused:
        _payload({ROWS: rows, QUERY_TYPE: CONSTRUCT})

    assert refused.value.status == UNPROCESSABLE


@pytest.mark.parametrize(
    "line", ["", "<a> <b>", "_:x <p> <o>", f"<{EX}s> _:p <{EX}o>", f"<{EX}s> <{EX}p> _:o"]
)
def test_a_line_that_is_not_a_drawable_triple_is_skipped(line: str) -> None:
    assert split_triple(line) is None
    assert graph_from_rows([[line]], rdflib.Graph())[NODES] == []


def test_no_graph_carries_the_reason_and_its_code() -> None:
    assert no_graph("why", "code")["error"] == "why"
