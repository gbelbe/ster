"""The hierarchy predicates of a vocabulary: a file tells them, an endpoint does not guess them.

An endpoint declares rdfs:subClassOf as a property of its own vocabulary whether or not any instance uses it, so
naming it as the hierarchy would be a guess. Until the hierarchy is read, a live vocabulary does not name one.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.store import load
from tests.support.mcp_calls import call_tool
from tests.unit.test_live_vocabulary import ANIMAL, KEEPER, KEPT_BY, RDFS_NS, _zoo

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

SUBCLASS_OF = f"{RDFS_NS}subClassOf"
FILE = (
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    "@prefix z: <https://example.org/zoo#> .\n"
    "z:Animal a owl:Class .\n"
    "z:Cat a owl:Class ; rdfs:subClassOf z:Animal .\n"
)


def test_a_live_vocabulary_does_not_name_a_hierarchy_it_did_not_read_regression(live_endpoint):
    # Root cause: rdfs:subClassOf is declared with a domain and a range by the RDFS vocabulary itself, so it was
    # listed as the hierarchy of an endpoint that holds no class hierarchy at all.
    links = [(KEPT_BY, ANIMAL, KEEPER), (SUBCLASS_OF, f"{RDFS_NS}Class", f"{RDFS_NS}Class")]
    _server, taxonomy = live_endpoint(_zoo(types=[ANIMAL], classes=[ANIMAL], links=links))

    answer = call_tool(taxonomy, "get_vocabulary")

    assert "hierarchy_predicates" not in answer
    assert answer["complete"] is True


def test_a_file_still_names_its_hierarchy_predicates(tmp_path: Path):
    path = tmp_path / "zoo.ttl"
    path.write_text(FILE)

    answer = call_tool(load(path), "get_vocabulary")

    assert answer["hierarchy_predicates"] == ["rdfs:subClassOf"]
