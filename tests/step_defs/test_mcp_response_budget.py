"""BDD step definitions for tests/features/mcp/mcp_response_budget.feature."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when
from rdflib.namespace import RDF as RDF_NAMESPACE

from ster import mcp_server as ms
from ster.api import SSEBroadcaster, create_app
from ster.model import Concept, Label, LabelType, Taxonomy

scenarios("../features/mcp/mcp_response_budget.feature")

NS = "https://example.org/zoo#"
CONCEPTS = 30
FIRST_PAGE = 25
EVERYTHING = "SELECT ?s ?p ?o WHERE { ?s ?p ?o } ORDER BY ?s ?p ?o"
PREDICATES_IN_USE = "SELECT DISTINCT ?p WHERE { ?s ?p ?o }"
UNDECLARED = "SELECT ?s WHERE { ?s rdf:type skos:Concept }"
UNKNOWN_PREFIX = "SELECT ?s WHERE { ?s nope:thing ?o }"
ASK_ANYTHING = "ASK { ?s ?p ?o }"
SESSION_META = {"com.adeo/agent-session-id": "bdd-session"}
PAGING_KEYS = {"truncated", "next_offset", "offset", "truncation_hint"}
TOKEN = "t"
LOCAL = {"Authorization": f"Bearer {TOKEN}", "Origin": "https://localhost:8000"}
RDF_TYPE = str(RDF_NAMESPACE.type)
SIZE_FRACTION = 4  # the default answer must be under 1/4 of the REST answer


@pytest.fixture
def ctx() -> dict[str, Any]:
    ms._REMINDERS.clear()
    yield {}
    ms._REMINDERS.clear()


def _call(
    ctx: dict[str, Any], tool: str, arguments: dict[str, Any], meta: dict | None = None
) -> dict:
    """A tool call through the wire layer; the decoded answer, with the raw text kept in ctx."""
    params: dict[str, Any] = {"name": tool, "arguments": arguments}
    if meta:
        params["_meta"] = meta
    reply = ms.handle_message(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}, ctx["taxonomy"]
    )
    assert reply is not None
    ctx["text"] = reply["result"]["content"][0]["text"]
    ctx["answer"] = json.loads(ctx["text"])
    return ctx["answer"]


def _sparql(ctx: dict[str, Any], query: str, **arguments: Any) -> dict:
    return _call(ctx, "run_sparql", {"query": query, **arguments})


def _rest(ctx: dict[str, Any], **body: Any) -> dict:
    app = create_app(ctx["taxonomy"], TOKEN, SSEBroadcaster(), lambda _t: None)
    response = TestClient(app).post(
        "/api/sparql_query", json={"query": EVERYTHING, **body}, headers=LOCAL
    )
    ctx["rest_text"] = json.dumps(response.json(), indent=2, ensure_ascii=False)
    return response.json()


# ── givens ────────────────────────────────────────────────────────────────────


@given(parsers.parse("a graph with {count:d} concepts"))  # noqa: V103
def graph(ctx: dict[str, Any], count: int) -> None:
    tax = Taxonomy()
    tax.ontology_uri = "https://example.org/zoo"
    for i in range(count):
        uri = f"{NS}C{i}"
        tax.concepts[uri] = Concept(
            uri=uri, labels=[Label(lang="en", value=f"C{i}", type=LabelType.PREF)]
        )
    ctx["taxonomy"] = tax


@given("an agent has run a query matching more than 25 rows")  # noqa: V103
def already_ran(ctx: dict[str, Any]) -> None:
    ctx["first"] = _sparql(ctx, EVERYTHING)


@given("an agent session that sends no question metadata")  # noqa: V103
def a_silent_session(ctx: dict[str, Any]) -> None:
    ctx["meta"] = SESSION_META


# ── whens ─────────────────────────────────────────────────────────────────────


@when("an agent runs a query matching more than 25 rows")  # noqa: V103
def long_query(ctx: dict[str, Any]) -> None:
    ctx["first"] = _sparql(ctx, EVERYTHING)


@when(parsers.parse("an agent runs a query matching more than 25 rows asking for {limit:d}"))  # noqa: V103
def long_query_asking(ctx: dict[str, Any], limit: int) -> None:
    _sparql(ctx, EVERYTHING, limit=limit)


@when("an agent asks whether anything is in the graph")  # noqa: V103
def ask(ctx: dict[str, Any]) -> None:
    _sparql(ctx, ASK_ANYTHING)


@when("the agent asks for the next page")  # noqa: V103
def next_page(ctx: dict[str, Any]) -> None:
    _sparql(ctx, EVERYTHING, offset=ctx["first"]["next_offset"])


@when("an agent lists the predicates in use")  # noqa: V103
def predicates(ctx: dict[str, Any]) -> None:
    _sparql(ctx, PREDICATES_IN_USE)


@when("an agent runs a query that uses rdf and skos without declaring them")  # noqa: V103
def undeclared(ctx: dict[str, Any]) -> None:
    _sparql(ctx, UNDECLARED)


@when("an agent runs a query that uses an unknown prefix")  # noqa: V103
def unknown_prefix(ctx: dict[str, Any]) -> None:
    _sparql(ctx, UNKNOWN_PREFIX)


@when("an agent asks for the vocabulary")  # noqa: V103
def vocabulary(ctx: dict[str, Any]) -> None:
    _call(ctx, "get_vocabulary", {})


@when(parsers.parse("an agent asks for the vocabulary with {count:d} predicate"))  # noqa: V103
def vocabulary_with(ctx: dict[str, Any], count: int) -> None:
    ctx["full_vocabulary"] = _call(ctx, "get_vocabulary", {"predicates": 1000})
    _call(ctx, "get_vocabulary", {"predicates": count})


@when("the agent runs two queries in that session")  # noqa: V103
def two_queries(ctx: dict[str, Any]) -> None:
    ctx["first"] = _call(ctx, "run_sparql", {"query": ASK_ANYTHING}, ctx["meta"])
    ctx["second"] = _call(ctx, "run_sparql", {"query": ASK_ANYTHING}, ctx["meta"])


@when("a page asks the REST API for every row")  # noqa: V103
def rest_everything(ctx: dict[str, Any]) -> None:
    ctx["rest"] = _rest(ctx)


# ── thens ─────────────────────────────────────────────────────────────────────


@then(parsers.parse("the answer holds {count:d} rows"))  # noqa: V103
def holds_rows(ctx: dict[str, Any], count: int) -> None:
    assert len(ctx["answer"]["rows"]) == count


@then("the answer says how many rows matched in all")  # noqa: V103
def says_total(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["row_count"] > FIRST_PAGE
    assert ctx["answer"]["truncated"] is True


@then(parsers.parse("the answer says the next page starts at row {row:d}"))  # noqa: V103
def says_next(ctx: dict[str, Any], row: int) -> None:
    assert ctx["answer"]["next_offset"] == row


@then("the answer carries no paging keys")  # noqa: V103
def no_paging(ctx: dict[str, Any]) -> None:
    assert not PAGING_KEYS & ctx["answer"].keys()


@then(parsers.parse("the answer starts at row {row:d}"))  # noqa: V103
def starts_at(ctx: dict[str, Any], row: int) -> None:
    assert ctx["answer"]["offset"] == row


@then("its first row is the 26th row of the whole answer")  # noqa: V103
def first_row_is_26th(ctx: dict[str, Any]) -> None:
    page = ctx["answer"]
    whole = _sparql(ctx, EVERYTHING, limit=ctx["first"]["row_count"])
    assert page["rows"][0] == whole["rows"][FIRST_PAGE]


@then("the rows write the rdf namespace as a prefix")  # noqa: V103
def rdf_is_short(ctx: dict[str, Any]) -> None:
    cells = [row[0] for row in ctx["answer"]["rows"]]
    assert "rdf:type" in cells
    assert RDF_TYPE not in cells


@then("the answer lists the prefixes it used and no others")  # noqa: V103
def only_used_prefixes(ctx: dict[str, Any]) -> None:
    cells = [row[0] for row in ctx["answer"]["rows"]]
    written = {cell.split(":")[0] for cell in cells if not cell.startswith("http")}
    assert set(ctx["answer"]["prefixes"]) == written


@then("the query is answered")  # noqa: V103
def answered(ctx: dict[str, Any]) -> None:
    assert "error" not in ctx["answer"]
    assert ctx["answer"]["row_count"] == CONCEPTS


@then("the answer lists the prefixes that were declared for it")  # noqa: V103
def declared(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["declared_prefixes"] == ["rdf", "skos"]


@then("the answer is the engine's error")  # noqa: V103
def engine_error(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["error"] == "query_error"


@then("no prefix was declared")  # noqa: V103
def none_declared(ctx: dict[str, Any]) -> None:
    assert "declared_prefixes" not in ctx["answer"]


@then("each predicate is a name and a count")  # noqa: V103
def name_and_count(ctx: dict[str, Any]) -> None:
    for entry in ctx["answer"]["predicates"]:
        name, count = entry
        assert isinstance(name, str)
        assert isinstance(count, int)


@then("no full URI is repeated beside the names")  # noqa: V103
def no_duplicate_uri(ctx: dict[str, Any]) -> None:
    assert not any(isinstance(entry, dict) for entry in ctx["answer"]["predicates"])


@then(parsers.parse("the answer holds {count:d} predicate"))  # noqa: V103
def holds_predicates(ctx: dict[str, Any], count: int) -> None:
    assert len(ctx["answer"]["predicates"]) == count


@then("the answer says how many predicates were left out")  # noqa: V103
def says_left_out(ctx: dict[str, Any]) -> None:
    left = len(ctx["full_vocabulary"]["predicates"]) - len(ctx["answer"]["predicates"])
    assert ctx["answer"]["predicates_more"] == left


@then("the first answer spells out what to send and where")  # noqa: V103
def spelled_out(ctx: dict[str, Any]) -> None:
    assert "agent_question_hint" in ctx["first"]
    assert "agent_session_question_hint" in ctx["first"]
    assert "warning" in ctx["first"]


@then("the second answer only flags that it is still missing")  # noqa: V103
def only_flagged(ctx: dict[str, Any]) -> None:
    second = ctx["second"]
    assert second["agent_question_required"] is True
    assert second["agent_session_question_required"] is True
    assert not {"agent_question_hint", "agent_session_question_hint", "warning"} & second.keys()


@then("the text of the answer has no indentation")  # noqa: V103
def compact(ctx: dict[str, Any]) -> None:
    text = ctx["text"]
    assert "\n" not in text
    assert text == json.dumps(json.loads(text), ensure_ascii=False, separators=(",", ":"))


@then("the text of the answer is under a quarter of the size of the REST answer")  # noqa: V103
def a_fraction_of_rest(ctx: dict[str, Any]) -> None:
    mcp_text = ctx["text"]
    _rest(ctx)
    assert len(mcp_text) * SIZE_FRACTION < len(ctx["rest_text"])


@then("it receives every row and no paging keys")  # noqa: V103
def rest_whole(ctx: dict[str, Any]) -> None:
    rest = ctx["rest"]
    assert len(rest["rows"]) == rest["row_count"] > FIRST_PAGE
    assert not PAGING_KEYS & rest.keys()


_REST_PAGE = (
    "asking the REST API for {limit:d} rows at offset {offset:d} "
    "gives rows {first:d} to {last:d} of the same answer"
)


@then(parsers.parse(_REST_PAGE))  # noqa: V103
def rest_paged(ctx: dict[str, Any], limit: int, offset: int, first: int, last: int) -> None:
    page = _rest(ctx, limit=limit, offset=offset)
    assert page["rows"] == ctx["rest"]["rows"][first - 1 : last]
