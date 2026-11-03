"""BDD step definitions for tests/features/viz/graph_tool.feature."""

from __future__ import annotations

from urllib.parse import urlsplit

from pytest_bdd import parsers, scenarios, then, when

from ster.result_profile import profile_of
from ster.viz_tool import ViewRequest
from tests.support.places_and_dates import NS

scenarios("../../features/viz/graph_tool.feature")

TOKEN = "test-token"
BASE = "https://ster.example.org"
GRAPH = "graph"
OFFER = "offer"
RESPONSE = "response"
CLIENT = "client"
PAYLOAD_ROUTE = "/views/graph/api/payload"
NANTES = NS + "Nantes"
BREST = NS + "Brest"
TRIPLE = ("triple",)
BREST_NEAR_NANTES = f"<{BREST}> <{NS}near> <{NANTES}>"
NANTES_NEAR_NANTES = f"<{NANTES}> <{NS}near> <{NANTES}>"


def _ask(ctx: dict, rows: list[list[str]], query_type: str) -> None:
    request = ViewRequest("CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }", BASE)
    ctx[OFFER] = ctx["registry"].offers(profile_of(TRIPLE, rows, query_type), request)[GRAPH]


@when("the viz tools are asked about the triples of a CONSTRUCT")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_construct(ctx: dict) -> None:
    _ask(ctx, [[BREST_NEAR_NANTES]], "CONSTRUCT")


@when("the viz tools are asked about the rows of a SELECT")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_select(ctx: dict) -> None:
    _ask(ctx, [["Leroy"], ["Brico"]], "SELECT")


@when("the client opens the graph page")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_open(ctx: dict) -> None:
    ctx[RESPONSE] = ctx[CLIENT].get("/views/graph/")


def _send(ctx: dict, triple: str, headers: dict[str, str]) -> None:
    body = {"rows": [[triple]], "query_type": "CONSTRUCT"}
    ctx[RESPONSE] = ctx[CLIENT].post(PAYLOAD_ROUTE, json=body, headers=headers)


@when("the client sends the graph a triple with the token")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_send_with_token(ctx: dict) -> None:
    _send(ctx, BREST_NEAR_NANTES, {"Authorization": f"Bearer {TOKEN}"})


@when("the client sends the graph a triple about the located place with the token")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_send_about_place(ctx: dict) -> None:
    _send(ctx, NANTES_NEAR_NANTES, {"Authorization": f"Bearer {TOKEN}"})


@when("the client sends the graph a triple without the token")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_send_without_token(ctx: dict) -> None:
    _send(ctx, BREST_NEAR_NANTES, {})


@then(parsers.parse('the graph tool offers a link under "{path}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def then_link(ctx: dict, path: str) -> None:
    assert urlsplit(ctx[OFFER].url).path == path


@then(parsers.parse('the page asks "{route}" for its nodes'))  # noqa: V103  # pytest-bdd step, collected by decorator
def then_payload_url(ctx: dict, route: str) -> None:
    assert f'data-payload-url="{route}"' in ctx[RESPONSE].text


@then(parsers.parse("the graph has {nodes:d} nodes and {edges:d} edge"))  # noqa: V103  # pytest-bdd step, collected by decorator
def then_shape(ctx: dict, nodes: int, edges: int) -> None:
    body = ctx[RESPONSE].json()
    assert (len(body["nodes"]), len(body["edges"])) == (nodes, edges)


@then(parsers.parse('the located place is called "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def then_named(ctx: dict, name: str) -> None:
    assert {n["id"]: n["label"] for n in ctx[RESPONSE].json()["nodes"]}[NANTES] == name
