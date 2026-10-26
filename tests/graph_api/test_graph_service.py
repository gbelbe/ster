"""GraphService answers the read questions without a web framework, and refuses while the graph loads."""

from __future__ import annotations

from typing import Any, NamedTuple

import pytest
import rdflib

from ster.graph_api.errors import Refused
from ster.graph_api.service import GraphService, Readers
from ster.model import Label, LabelType, OWLIndividual, RDFClass, Taxonomy

NS = "https://example.org/onto#"
SECONDS_LEFT = 7
ANIMAL = NS + "Animal"
NOT_FOUND = 404
UNAVAILABLE = 503


def _taxonomy() -> Taxonomy:
    taxonomy = Taxonomy()
    taxonomy.namespace_bindings[""] = NS
    for name in ("Animal", "Dog", "Tool"):
        taxonomy.owl_classes[NS + name] = RDFClass(
            uri=NS + name, labels=[Label(lang="en", value=name, type=LabelType.PREF)]
        )
    taxonomy.owl_classes[NS + "Dog"].sub_class_of = [ANIMAL]  # noqa: V101  # class_out reads it
    taxonomy.owl_individuals[NS + "Fido"] = OWLIndividual(uri=NS + "Fido", types=[NS + "Dog"])
    taxonomy.owl_individuals[NS + "Saw"] = OWLIndividual(uri=NS + "Saw", types=[NS + "Tool"])
    return taxonomy


class _Knowledge:
    def __init__(self, taxonomy: Taxonomy) -> None:
        self.taxonomy = taxonomy

    def overview(self, lang: str) -> dict[str, Any]:
        return {"overview": lang, "classes": len(self.taxonomy.owl_classes)}

    def vocabulary(self) -> dict[str, Any]:
        return {"vocabulary": True}


class _Warmup:
    """A gauge that reports the graph as loading for *seconds* more, or as ready when None."""

    def __init__(self, seconds: int | None = None) -> None:
        self.seconds = seconds

    def status(self, taxonomy: Taxonomy) -> dict[str, Any]:
        return {"ready": self.seconds is None, "classes": len(taxonomy.owl_classes)}

    def loading_seconds(self, taxonomy: Taxonomy) -> int | None:
        return self.seconds

    def loading_message(self, seconds: int) -> str:
        return f"loading, {seconds}s to go"


class _World(NamedTuple):
    service: GraphService
    taxonomy: Taxonomy
    asked: list[tuple]  # what the query runner was given


def _service(warmup: _Warmup | None = None) -> _World:
    taxonomy = _taxonomy()
    asked: list[tuple] = []

    def run_query(taxonomy: Taxonomy, query: str, view: str | None, base_url: str, **options: Any):
        asked.append((taxonomy, query, view, base_url, options))
        return {"rows": []}

    readers = Readers(_Knowledge, run_query, warmup or _Warmup())
    return _World(GraphService(lambda: taxonomy, readers), taxonomy, asked)


def test_every_class_comes_back_with_its_children() -> None:
    service = _service().service

    classes = {each.uri: each for each in service.classes().classes}

    assert set(classes) == {ANIMAL, NS + "Dog", NS + "Tool"}
    assert classes[ANIMAL].child_classes == [NS + "Dog"]


def test_one_class_comes_back_alone() -> None:
    service = _service().service

    assert [each.uri for each in service.classes(NS + "Dog").classes] == [NS + "Dog"]


def test_a_class_that_does_not_exist_is_refused_as_not_found() -> None:
    service = _service().service

    with pytest.raises(Refused) as refused:
        service.classes(NS + "Ghost")

    assert (refused.value.status, refused.value.detail) == (NOT_FOUND, "Class not found")


def test_individuals_can_be_narrowed_to_a_type() -> None:
    service = _service().service

    assert [each.uri for each in service.individuals(NS + "Dog")] == [NS + "Fido"]
    assert {each.uri for each in service.individuals()} == {NS + "Fido", NS + "Saw"}


def test_the_overview_is_asked_in_the_language_given() -> None:
    service = _service().service

    assert service.overview("fr") == {"overview": "fr", "classes": 3}


def test_the_vocabulary_comes_from_the_knowledge() -> None:
    service = _service().service

    assert service.vocabulary() == {"vocabulary": True}


def test_while_the_graph_loads_the_overview_and_the_vocabulary_are_refused_with_a_retry_hint() -> (
    None
):
    service = _service(_Warmup(SECONDS_LEFT)).service

    for ask in (lambda: service.overview("en"), service.vocabulary):
        with pytest.raises(Refused) as refused:
            ask()
        assert refused.value.status == UNAVAILABLE
        assert refused.value.detail == "loading, 7s to go"
        assert refused.value.headers == {"Retry-After": "10"}


def test_the_warmup_status_answers_even_while_the_graph_loads() -> None:
    service = _service(_Warmup(SECONDS_LEFT)).service

    assert service.warmup_status() == {"ready": False, "classes": 3}


def test_a_query_is_run_on_the_session_taxonomy_with_the_options_given() -> None:
    world = _service()

    answer = world.service.run_query("SELECT 1", "map", "http://host/", limit=5, offset=2)

    assert answer == {"rows": []}
    assert world.asked == [
        (world.taxonomy, "SELECT 1", "map", "http://host/", {"limit": 5, "offset": 2})
    ]


def test_the_session_is_one_rdf_graph_of_its_taxonomy() -> None:
    world = _service()

    graph = world.service.graph()

    assert (rdflib.URIRef(NS + "Dog"), rdflib.RDF.type, rdflib.OWL.Class) in graph
    assert (
        rdflib.URIRef(NS + "Dog"),
        rdflib.RDFS.subClassOf,
        rdflib.URIRef(ANIMAL),
    ) in graph
