"""The overview of a live session: what its endpoint declares, and no claim about what was not measured.

It is built from the same bounded questions as the vocabulary, so the figures an agent reads here and the names
it reads there are one reading of the endpoint, not two.
"""

from __future__ import annotations

import pytest

from ster import knowledge, live_facts, live_vocabulary
from ster.live_source import attach_live_endpoint
from ster.model import Taxonomy
from ster.sparql_endpoint import EndpointSource
from tests.support.live_vocabulary import ANIMAL, KEEPER, NS, ONTOLOGY, OWL_NS, _zoo

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

CLASSES = [ANIMAL, KEEPER]
SCHEMES = [f"{NS}Zoos"]
ALWAYS_UNMEASURED = {
    "counts.concepts",
    "counts.individuals",
    "counts.properties",
    "graph.triples",
    "graph.fingerprint",
}


@pytest.fixture
def overview(live_knowledge):
    def ask(reply=None, **zoo):
        server, live = live_knowledge(reply or _zoo(classes=CLASSES, schemes=SCHEMES, **zoo))
        return server, live.overview("en")

    return ask


def test_the_overview_of_a_live_session_says_it_is_live(overview):
    _server, answer = overview()

    assert answer["mode"] == "live"


def test_the_classes_and_the_schemes_are_counted_from_what_the_endpoint_declares(overview):
    _server, answer = overview()

    assert answer["counts"]["classes"] == len(CLASSES)
    assert answer["counts"]["schemes"] == len(SCHEMES)
    assert [scheme["uri"] for scheme in answer["schemes"]] == SCHEMES


def test_what_the_overview_does_not_measure_is_unknown_not_zero(overview):
    _server, answer = overview()

    for name in ("concepts", "individuals", "properties"):
        assert answer["counts"][name] is None
    assert answer["graph"] == {"triples": None, "fingerprint": None}
    assert set(answer["not_measured"]) >= ALWAYS_UNMEASURED


def test_the_ontology_is_the_first_one_declared(overview):
    _server, answer = overview()

    assert answer["ontology_uri"] == ONTOLOGY


def test_a_complete_reading_is_told_complete(overview):
    _server, answer = overview()

    assert answer["complete"] is True
    assert answer["schema"]["complete"] is True
    assert answer["schema"]["missing"] == []
    assert answer["schema"]["read"] == list(live_facts.PARTS)


def test_classes_that_could_not_be_read_are_unknown_not_zero_regression(overview):
    # Root cause: the count of a part that was not read was an empty count, and an agent read "no class".
    _server, answer = overview(failing=[f"?c a <{OWL_NS}Class>"])

    assert answer["counts"]["classes"] is None
    assert "counts.classes" in answer["not_measured"]
    assert answer["complete"] is False
    assert [part["part"] for part in answer["not_read"]] == ["the classes"]
    assert "cannot unfold" in answer["not_read"][0]["reason"]


def test_a_header_that_could_not_be_read_leaves_the_ontology_unknown(overview):
    _server, answer = overview(failing=[f"?o a <{OWL_NS}Ontology>"])

    assert answer["ontology_uri"] is None
    assert "ontology_uri" in answer["not_measured"]


def test_schemes_that_could_not_be_read_are_unknown_not_none(overview):
    _server, answer = overview(failing=["?scheme a <"])

    assert answer["counts"]["schemes"] is None
    assert answer["schemes"] == []
    assert "counts.schemes" in answer["not_measured"]


def test_the_unread_parts_make_the_message_say_a_zero_is_not_a_measure(overview):
    _server, answer = overview(failing=["?scheme a <"])

    assert "not a measure" in answer["schema"]["message"]


def test_a_count_that_reached_its_cap_is_told_at_least(overview):
    many = [f"{NS}C{i}" for i in range(live_vocabulary.CLASS_CAP)]

    _server, answer = overview(_zoo(classes=many))

    assert answer["counts"]["classes"] == live_vocabulary.CLASS_CAP
    assert answer["counts_at_least"] == ["classes"]


def test_the_overview_never_counts_or_constructs(overview):
    server, _answer = overview()

    sent = [r["query"] for r in server.requests]
    assert sent
    assert not any("COUNT" in q or "CONSTRUCT" in q.upper() for q in sent)


def test_an_endpoint_that_cannot_list_its_types_is_an_answer_not_an_exception(overview):
    _server, answer = overview((400, "text/plain", b"too heavy"))

    assert answer["error"] == "endpoint_error"
    assert "too heavy" in answer["message"]
    assert answer["mode"] == "live"


def test_a_second_overview_does_not_ask_the_endpoint_again(overview):
    server, _answer = overview()
    sent = len(server.requests)

    taxonomy = Taxonomy()
    attach_live_endpoint(taxonomy, EndpointSource(server.url))
    knowledge.knowledge_of(taxonomy).overview("en")

    assert len(server.requests) == sent
