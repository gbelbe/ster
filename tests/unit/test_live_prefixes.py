"""An endpoint that keeps no prefixes: its own ontology is written with a prefix ster chose, and says so.

The prefixes the endpoint keeps come first and are never replaced; a namespace written more than once without one
gets ``ster_`` and its initials; the queries an agent writes with it run, with the prefix declared for it.
"""

from __future__ import annotations

import json

import pytest

from tests.support.mcp_calls import call_tool
from tests.unit.test_live_vocabulary import ANIMAL, KEEPER, KEPT_BY, NS, _zoo

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

NAMESPACES_BODY = json.dumps(
    {
        "head": {"vars": ["prefix", "namespace"]},
        "results": {
            "bindings": [
                {"prefix": {"value": "zoo"}, "namespace": {"value": NS}},
            ]
        },
    }
).encode()


@pytest.fixture
def session(live_endpoint):
    def start(namespaces: bool = False):
        server, taxonomy = live_endpoint(
            _zoo(
                types=[ANIMAL, KEEPER], classes=[ANIMAL, KEEPER], links=[(KEPT_BY, ANIMAL, KEEPER)]
            )
        )
        if namespaces:
            server.get_reply = (200, "application/sparql-results+json", NAMESPACES_BODY)
        return server, taxonomy

    return start


def test_a_namespace_written_more_than_once_gets_a_ster_prefix_in_the_vocabulary(session):
    _server, taxonomy = session()

    answer = call_tool(taxonomy, "get_vocabulary")

    assert "ster_zoo:Animal" in answer["types"]
    assert "ster_zoo:Animal" in answer["classes"]
    assert answer["links"][0] == {
        "predicate": "ster_zoo:keptBy",
        "from": "ster_zoo:Animal",
        "to": "ster_zoo:Keeper",
    }


def test_the_table_of_prefixes_holds_the_generated_one_and_says_it_was_chosen_here(session):
    _server, taxonomy = session()

    answer = call_tool(taxonomy, "get_vocabulary")

    assert answer["namespaces"]["ster_zoo"] == NS
    assert answer["generated_prefixes"] == {"ster_zoo": NS}


def test_a_prefix_the_endpoint_keeps_is_used_and_nothing_is_generated(session):
    _server, taxonomy = session(namespaces=True)

    answer = call_tool(taxonomy, "get_vocabulary")

    assert "zoo:Animal" in answer["types"]
    assert "generated_prefixes" not in answer
    assert answer["namespaces"]["zoo"] == NS


def test_the_namespaces_of_the_endpoint_are_asked_once_and_with_a_get(session):
    server, taxonomy = session()
    call_tool(taxonomy, "get_vocabulary")
    call_tool(taxonomy, "get_vocabulary")

    assert [get["path"].rsplit("/", 1)[-1] for get in server.gets] == ["namespaces"]


def test_a_query_written_with_a_generated_prefix_runs_with_the_prefix_declared_for_it(session):
    server, taxonomy = session()
    call_tool(taxonomy, "get_vocabulary")

    answer = call_tool(
        taxonomy, "run_sparql", query="SELECT ?s WHERE { ?s a ster_zoo:Animal } LIMIT 3"
    )

    assert "error" not in answer
    assert answer["declared_prefixes"] == ["ster_zoo"]
    sent = [r["query"] for r in server.requests if "a ster_zoo:Animal" in r["query"]]
    assert sent[-1].startswith(f"PREFIX ster_zoo: <{NS}>")


def test_the_hits_of_a_search_are_written_with_the_generated_prefix(session):
    _server, taxonomy = session()
    call_tool(taxonomy, "get_vocabulary")

    answer = call_tool(taxonomy, "search_entities", query="anim")

    assert [hit["uri"] for hit in answer["results"]] == ["ster_zoo:Animal"]
    assert answer["prefixes"] == {"ster_zoo": NS}


def test_a_file_is_not_given_prefixes_it_did_not_write(tmp_path):
    from ster import knowledge  # noqa: PLC0415
    from ster.store import load  # noqa: PLC0415

    path = tmp_path / "zoo.ttl"
    path.write_text(
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
        "@prefix z: <https://example.org/zoo#> .\n"
        "z:Animal a owl:Class . z:Keeper a owl:Class .\n"
    )

    answer = knowledge.knowledge_of(load(path)).vocabulary()

    assert "generated_prefixes" not in answer
    assert not any(prefix.startswith("ster_") for prefix in answer["namespaces"])
