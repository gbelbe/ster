"""BDD step definitions for tests/features/mcp/live_knowledge_polish.feature."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from ster import live_search
from ster.store import load
from tests.support.mcp_calls import call_tool
from tests.unit.test_knowledge_contract import TTL
from tests.unit.test_live_entity import LION, TRIPLES
from tests.unit.test_live_entity import _world as entity_world
from tests.unit.test_live_search import _world as search_world
from tests.unit.test_live_vocabulary import ANIMAL, KEEPER, KEPT_BY, RDFS_NS, _zoo

scenarios("../features/mcp/live_knowledge_polish.feature")

SUBCLASS_OF = f"{RDFS_NS}subClassOf"
ZOO = "ster_zoo"


@pytest.fixture
def ctx(live_endpoint) -> dict[str, Any]:
    """What a scenario holds: ``start(reply)`` opens a live session on an endpoint answering *reply*."""
    state: dict[str, Any] = {}

    def start(reply: Any) -> None:
        state["server"], state["taxonomy"] = live_endpoint(reply)

    state["start"] = start
    return state


def _start(ctx: dict[str, Any], reply: Any) -> None:
    ctx["start"](reply)


def _tool(ctx: dict[str, Any], name: str, **arguments: Any) -> dict[str, Any]:
    return call_tool(ctx["taxonomy"], name, **arguments)


# ── the entity sheet ───────────────────────────────────────────────────────


@given('a live session and an endpoint holding the animal "Leo"')  # noqa: V103
def holds_leo(ctx: dict[str, Any]) -> None:
    _start(ctx, entity_world())


@when("an agent asks for the entity of that animal")  # noqa: V103
def ask_leo(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(ctx, "get_entity", uri=LION)


@when('an agent asks for the entity named "ster_zoo:Animal"')  # noqa: V103
def ask_by_short_name(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(ctx, "get_entity", uri="ster_zoo:Animal")


@then("its types and its predicates are written with the prefixes")  # noqa: V103
def written_short(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["types"] == [f"{ZOO}:Animal"]
    assert f"{ZOO}:keptBy" in ctx["answer"]["properties"]


@then("the address of the entity itself stays whole")  # noqa: V103
def address_whole(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["uri"] == LION


@then("the sheet is the one of the class Animal")  # noqa: V103
def sheet_of_animal(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["uri"] == ANIMAL
    assert ctx["answer"]["kind"] == "class"


@given("the same small ontology held in a file and at an endpoint")  # noqa: V103
def same_ontology(ctx: dict[str, Any], tmp_path: Path) -> None:
    path = tmp_path / "zoo.ttl"
    path.write_text(TTL + 'z:leo a z:Animal ; z:keptBy z:ann ; z:note "n" .\n')
    ctx["file"] = load(path)
    _start(ctx, _zoo(types=[ANIMAL, KEEPER], classes=[ANIMAL, KEEPER]))


@when("an agent asks the file for the entity Animal")  # noqa: V103
def ask_file_entity(ctx: dict[str, Any]) -> None:
    ctx["answer"] = call_tool(ctx["file"], "get_entity", uri=ANIMAL)


@then("its predicates are whole addresses and no prefix table is added")  # noqa: V103
def file_not_rewritten(ctx: dict[str, Any]) -> None:
    assert all(key.startswith("http") for key in ctx["answer"]["properties"])
    assert "prefixes" not in ctx["answer"]


# ── the type of a hit ──────────────────────────────────────────────────────


@given('a live session and an endpoint holding an Animal labelled "Leo the Lion"')  # noqa: V103
def holds_a_lion(ctx: dict[str, Any]) -> None:
    _start(ctx, search_world())


@given("a live session whose question about the types of the hits fails")  # noqa: V103
def types_fail(ctx: dict[str, Any]) -> None:
    _start(ctx, search_world(type_failure=True))


@when('an agent searches for "lion"')  # noqa: V103
def search_lion(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(ctx, "search_entities", query="lion")


@when('an agent searches for "lion" among the instances of Animal')  # noqa: V103
def search_lion_within(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(ctx, "search_entities", query="lion", within=ANIMAL)


@then("the hit says its type is Animal")  # noqa: V103
def hit_type(ctx: dict[str, Any]) -> None:
    [hit, *_] = ctx["answer"]["results"]
    assert hit["type"] == f"{ZOO}:Animal"


@then("no question about the types of the hits reached the endpoint")  # noqa: V103
def no_type_question(ctx: dict[str, Any]) -> None:
    assert not [r for r in ctx["server"].requests if "VALUES ?s" in r["query"]]


@then("the hit is given without a type")  # noqa: V103
def hit_untyped(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["results"]
    assert all("type" not in hit for hit in ctx["answer"]["results"])


@then("the answer says the types of the hits were not read, with the endpoint's message")  # noqa: V103
def types_not_read(ctx: dict[str, Any]) -> None:
    [missing] = ctx["answer"]["not_read"]
    assert missing["part"] == live_search.TYPES_PART
    assert "cannot unfold types" in missing["reason"]


@given('a live session and an endpoint whose first Animal is the animal "Leo"')  # noqa: V103
def first_animal_is_leo(ctx: dict[str, Any]) -> None:
    ctx["example"] = f"{ANIMAL}/instance"
    _start(ctx, entity_world({ctx["example"]: TRIPLES[LION]}))


# ── the vocabulary of one type ─────────────────────────────────────────────


@given("a live session and an endpoint with an object property from Animal to Keeper")  # noqa: V103
def a_link(ctx: dict[str, Any]) -> None:
    _start(ctx, _zoo(types=[ANIMAL, KEEPER], links=[(KEPT_BY, ANIMAL, KEEPER)]))


@when("an agent asks for the vocabulary of the type Keeper")  # noqa: V103
def ask_keeper(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(ctx, "get_vocabulary", of="Keeper")


@when("an agent asks for the vocabulary of the type Animal")  # noqa: V103
def ask_animal(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(ctx, "get_vocabulary", of="Animal")


@when('an agent asks for the vocabulary of the type "Animl"')  # noqa: V103
def ask_misspelt(ctx: dict[str, Any]) -> None:
    ctx["answer"] = _tool(ctx, "get_vocabulary", of="Animl")


@then("the property is told as reaching Keeper")  # noqa: V103
def reaches_keeper(ctx: dict[str, Any]) -> None:
    assert [row["predicate"] for row in ctx["answer"]["links_to"]] == [f"{ZOO}:keptBy"]


@then("the example and the predicates it carries are told")  # noqa: V103
def example_and_in_use(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["example"] == ctx["example"]
    assert f"{ZOO}:keptBy" in ctx["answer"]["in_use"]


@then("the answer is an unknown type, with Animal as the closest name")  # noqa: V103
def unknown_type(ctx: dict[str, Any]) -> None:
    assert ctx["answer"]["error"] == "unknown_type"
    assert ctx["answer"]["did_you_mean"] == f"{ZOO}:Animal"


@when("an agent asks both for the vocabulary of the type Animal")  # noqa: V103
def ask_both(ctx: dict[str, Any]) -> None:
    ctx["answers"] = [
        _tool(ctx, "get_vocabulary", of="Animal"),
        call_tool(ctx["file"], "get_vocabulary", of="Animal"),
    ]


@then("both answers carry the same fields")  # noqa: V103
def same_fields(ctx: dict[str, Any]) -> None:
    live, file = ctx["answers"]
    assert set(live) == set(file)
    assert (live["mode"], file["mode"]) == ("live", "file")


# ── the hierarchy ──────────────────────────────────────────────────────────


@given("a live session whose endpoint declares rdfs:subClassOf as a property")  # noqa: V103
def declares_subclass(ctx: dict[str, Any]) -> None:
    links = [(KEPT_BY, ANIMAL, KEEPER), (SUBCLASS_OF, f"{RDFS_NS}Class", f"{RDFS_NS}Class")]
    _start(ctx, _zoo(types=[ANIMAL], classes=[ANIMAL], links=links))


@when("an agent asks for the vocabulary of a live session")  # noqa: V103
def ask_vocabulary(ctx: dict[str, Any]) -> None:
    ctx["answer"] = json.loads(json.dumps(_tool(ctx, "get_vocabulary")))


@then("no hierarchy predicate is named")  # noqa: V103
def no_hierarchy(ctx: dict[str, Any]) -> None:
    assert "hierarchy_predicates" not in ctx["answer"]
