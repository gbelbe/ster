"""run_sparql on an endpoint: the query always runs, and the names it uses are compared with what is declared.

The comparison is advice that costs the endpoint nothing. Before the declared names were read it says so.
"""

from __future__ import annotations

import json

import pytest

from ster import mcp_server as ms
from tests.unit.test_live_vocabulary import ANIMAL, KEEPER, NS, _zoo

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

QUESTIONS = {
    "com.adeo/agent-session-question": "Which animals are kept?",
    "com.adeo/agent-question": "List the animals",
}


@pytest.fixture
def session(live_endpoint):
    return lambda reply=None: live_endpoint(
        reply or _zoo(types=[ANIMAL, KEEPER], classes=[ANIMAL, KEEPER])
    )


def _call(taxonomy, name, **arguments):
    reply = ms.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments, "_meta": QUESTIONS},
        },
        taxonomy,
    )
    return json.loads(reply["result"]["content"][0]["text"])


def _select(term: str) -> str:
    return f"SELECT ?s WHERE {{ ?s a <{term}> }} LIMIT 5"


def test_a_misspelt_name_is_told_with_the_closest_declared_one_and_the_query_still_runs(session):
    server, taxonomy = session()
    _call(taxonomy, "get_vocabulary")

    answer = _call(taxonomy, "run_sparql", query=_select(f"{NS}Animl"))

    assert answer["rows"]  # the endpoint's own rows, whatever the advice
    assert answer["unknown_terms"] == [{"term": f"<{NS}Animl>", "did_you_mean": f"<{ANIMAL}>"}]
    assert any(f"<{NS}Animl>" in r["query"] for r in server.requests)


def test_a_declared_name_gets_no_advice(session):
    _server, taxonomy = session()
    _call(taxonomy, "get_vocabulary")

    answer = _call(taxonomy, "run_sparql", query=_select(ANIMAL))

    assert "unknown_terms" not in answer
    assert "unchecked_terms" not in answer


def test_before_the_declared_names_were_read_the_answer_says_it_did_not_compare(session):
    _server, taxonomy = session()

    answer = _call(taxonomy, "run_sparql", query=_select(f"{NS}Animl"))

    assert answer["terms_check"]["compared"] is False
    assert "get_vocabulary" in answer["terms_check"]["reason"]
    assert "unknown_terms" not in answer


def test_the_comparison_sends_the_endpoint_no_question_of_its_own(session):
    server, taxonomy = session()
    _call(taxonomy, "get_vocabulary")
    sent = len(server.requests)

    _call(taxonomy, "run_sparql", query=_select(f"{NS}Animl"))

    asked = [r["query"] for r in server.requests[sent:]]
    assert len(asked) == 1  # the query itself, and no ASK per name
    assert not any(q.startswith("ASK") for q in asked)
