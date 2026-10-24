"""Helpers shared by the tests of live vocabulary (moved out of test_live_vocabulary.py, which other tests imported as a library)."""

from __future__ import annotations

import contextlib
import json
import threading
import time

TYPE_PROBE = "?s a <"

INFLIGHT = "inflight"

NS = "https://example.org/zoo#"


SKOS = "http://www.w3.org/2004/02/skos/core#"


CONCEPT = f"{SKOS}Concept"


SCHEME = f"{SKOS}ConceptScheme"


EATS, LIVES, LABEL = f"{NS}eats", f"{NS}lives", f"{SKOS}prefLabel"


DOMAIN = "http://www.w3.org/2000/01/rdf-schema#domain"


RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"


RDFS_NS = "http://www.w3.org/2000/01/rdf-schema#"


OWL_NS = "http://www.w3.org/2002/07/owl#"


XSD_NS = "http://www.w3.org/2001/XMLSchema#"


ANIMAL, KEEPER = f"{NS}Animal", f"{NS}Keeper"


META_TYPES = [f"{RDF_NS}Property", f"{OWL_NS}Class", f"{RDFS_NS}Datatype", f"{XSD_NS}string"]


KEPT_BY = f"{NS}keptBy"


LINKS = [(KEPT_BY, ANIMAL, KEEPER), (EATS, ANIMAL, f"{NS}Food")]


SLOW = 0.15


def _table(columns: list[str], rows: list[list[str]]) -> tuple[int, str, bytes]:
    body = {
        "head": {"vars": columns},
        "results": {
            "bindings": [
                {c: {"type": "uri", "value": v} for c, v in zip(columns, row, strict=True)}
                for row in rows
            ]
        },
    }
    return 200, "application/sparql-results+json", json.dumps(body).encode()


def _bindings(column: str, values: list[str]) -> tuple[int, str, bytes]:
    return _table([column], [[value] for value in values])


ONTOLOGY = "https://example.org/zoo"


RDFS_LABEL = "http://www.w3.org/2000/01/rdf-schema#label"


@contextlib.contextmanager
def _counted(tracker, lock):
    """Count the questions in flight in *tracker* (if any), and the most there were at once."""
    if tracker is None:
        yield
        return
    with lock:
        tracker[INFLIGHT] += 1
        tracker["peak"] = max(tracker["peak"], tracker[INFLIGHT])
    try:
        yield
    finally:
        with lock:
            tracker[INFLIGHT] -= 1


def _label_probe(query: str, labelled_by):
    """The one-row question "does anything carry this predicate?": answered for the predicates in *labelled_by*."""
    predicate = query.split("?s <")[1].split(">")[0]
    return _bindings("s", [f"{NS}x"] if predicate in labelled_by else [])


def _zoo_answers(types, links, classes, schemes, labelled_by):
    """The answer to one question, by what it asks about (the first rule that matches wins)."""
    classes_by_kind = (
        (f"?o a <{OWL_NS}Ontology>", lambda: _bindings("o", [ONTOLOGY])),
        (f"?scheme a <{SKOS}ConceptScheme>", lambda: _bindings("scheme", list(schemes))),
        (f"?c a <{OWL_NS}Class>", lambda: _bindings("c", list(classes))),
        (f"?c a <{RDFS_NS}Class>", lambda: _bindings("c", [])),
    )

    def answer(query: str):
        if "?s a ?t" in query:
            return _bindings("t", list(types))
        if "?s ?o" not in query and "LIMIT 1" in query and "?s <" in query:
            return _label_probe(query, labelled_by)
        if query.startswith(
            "SELECT ?p ?o WHERE"
        ):  # the triples of one entity: this endpoint holds none
            return _table(["p", "o"], [])
        for marker, reply in classes_by_kind:
            if marker in query:
                return reply()
        if "rdfs:domain" in query or DOMAIN in query:
            return _table(["p", "d", "r"], [list(link) for link in links])
        owner = next((each for each in types if f"{TYPE_PROBE}{each}>" in query), "")
        return _bindings("s", [f"{owner}/instance"])

    return answer


def _zoo(types=(CONCEPT, SCHEME), links=LINKS, classes=(), **options):
    """An endpoint with *types*, whose object properties are *links*, classes *classes* and schemes *schemes*; a
    question naming one of *failing* answers 500."""
    lock = threading.Lock()
    slow, failing, tracker = (
        options.get("slow", 0.0),
        options.get("failing", ()),
        options.get("tracker"),
    )
    answer = _zoo_answers(
        types, links, classes, options.get("schemes", ()), options.get("labelled_by", (RDFS_LABEL,))
    )

    def reply(query: str):
        with _counted(tracker, lock):
            time.sleep(slow)
            if any(f in query for f in failing):
                return 500, "text/plain", b"cannot unfold"
            return answer(query)

    return reply


def _sent(server) -> list[str]:
    return [r["query"] for r in server.requests]


def _asked_for_an_example(server) -> list[str]:
    return [q.split(TYPE_PROBE)[1].split(">")[0] for q in _sent(server) if TYPE_PROBE in q]
