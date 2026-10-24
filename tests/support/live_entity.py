"""Helpers shared by the tests of live entity (moved out of test_live_entity.py, which other tests imported as a library)."""

from __future__ import annotations

import re

from tests.support.fake_endpoint import layered
from tests.support.live_vocabulary import ANIMAL, KEEPER, NS, RDFS_LABEL, _table, _zoo

RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"


COMMENT = "http://www.w3.org/2000/01/rdf-schema#comment"


SUBCLASS = "http://www.w3.org/2000/01/rdf-schema#subClassOf"


OWL_CLASS = "http://www.w3.org/2002/07/owl#Class"


LION = f"{NS}data/lion"


KEPT_BY = f"{NS}keptBy"


TRIPLES = {
    LION: [
        (RDF_TYPE, ANIMAL),
        (RDFS_LABEL, "Leo"),
        (COMMENT, "A big cat"),
        (KEPT_BY, f"{NS}data/ann"),
        (f"{NS}weight", "190"),
        (f"{NS}weight", "191"),
    ],
    ANIMAL: [(RDF_TYPE, OWL_CLASS), (SUBCLASS, f"{NS}Being"), (RDFS_LABEL, "Animal")],
}


def _world(triples=TRIPLES, *, failure: tuple[int, bytes] | None = None):
    def about_one_entity(query: str):
        found = re.search(r"SELECT \?p \?o WHERE \{ <([^>]+)> \?p \?o \}", query)
        if not found:
            return None
        if failure:
            return failure[0], "text/plain", failure[1]
        return _table(["p", "o"], [list(pair) for pair in triples.get(found.group(1), [])])

    return layered(about_one_entity, _zoo(types=[ANIMAL, KEEPER], classes=[ANIMAL, KEEPER]))
