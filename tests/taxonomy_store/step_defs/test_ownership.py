"""BDD step definitions for tests/features/io/ownership.feature."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from rdflib import URIRef
from rdflib.namespace import RDFS

from ster import store
from ster.model import Label
from ster.provenance import partition
from ster.store._to_graph import taxonomy_to_graph

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

scenarios("../../features/io/ownership.feature")

NS = "https://example.org/o#"
HEAD = f"@prefix owl: <http://www.w3.org/2002/07/owl#> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n@prefix ex: <{NS}> .\n"
LANGUAGE = {"English": "en", "French": "fr", "German": "de"}


@pytest.fixture
def ctx(tmp_path: Path) -> dict[str, Any]:
    return {"folder": tmp_path}


@given(parsers.parse('a data file defining "{name}" with the English label "{label}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def data_file(ctx: dict[str, Any], name: str, label: str) -> None:
    ctx["data"] = ctx["folder"] / "data.ttl"
    ctx["data"].write_text(
        f'{HEAD}ex:{name} a owl:Class ; rdfs:label "{label}"@en .\n', encoding="utf-8"
    )


@given(  # noqa: V103  # pytest-bdd step, collected by decorator
    parsers.parse(
        'a vocabulary file giving "{name}" the French label "{label}" and defining "{other}"'
    )
)  # noqa: V103  # pytest-bdd step, collected by decorator
def vocabulary_file(ctx: dict[str, Any], name: str, label: str, other: str) -> None:
    ctx["vocab"] = ctx["folder"] / "vocab.ttl"
    ctx["vocab"].write_text(
        f'{HEAD}ex:{name} rdfs:label "{label}"@fr .\nex:{other} a owl:Class ; rdfs:label "{other}"@en .\n',
        encoding="utf-8",
    )


@when("both files are loaded with the data file editable")  # noqa: V103  # pytest-bdd step, collected by decorator
def load_both(ctx: dict[str, Any]) -> None:
    ctx["tax"] = store.load(ctx["data"], context=[ctx["vocab"]])


@when(parsers.parse('the French label of "{name}" is changed to "{value}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def change_french(ctx: dict[str, Any], name: str, value: str) -> None:
    labels = ctx["tax"].owl_classes[NS + name].labels
    for label in labels:
        if label.lang == "fr":
            label.value = value
    ctx["changed"] = value


@when(parsers.parse('a German label "{value}" is added to "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def add_german(ctx: dict[str, Any], value: str, name: str) -> None:
    ctx["tax"].owl_classes[NS + name].labels.append(Label(lang="de", value=value))
    ctx["added"] = value


def _owner(ctx: dict[str, Any], name: str, language: str) -> Path | None:
    graph = taxonomy_to_graph(ctx["tax"], include_context=True)
    wanted = [
        t
        for t in graph
        if t[0] == URIRef(NS + name) and t[1] == RDFS.label and t[2].language == language
    ]
    assert len(wanted) == 1, wanted
    return next(
        path for path, triples in partition(ctx["tax"], graph).items() if wanted[0] in triples
    )


@then(parsers.parse('the {language} label of "{name}" belongs to the {which} file'))  # noqa: V103  # pytest-bdd step, collected by decorator
def label_belongs(ctx: dict[str, Any], language: str, name: str, which: str) -> None:
    assert _owner(ctx, name, LANGUAGE[language]) == ctx["data" if which == "data" else "vocab"]


@then("the whole graph is sorted into the data file and the vocabulary file")  # noqa: V103  # pytest-bdd step, collected by decorator
def graph_sorted(ctx: dict[str, Any]) -> None:
    graph = taxonomy_to_graph(ctx["tax"], include_context=True)
    parts = partition(ctx["tax"], graph)
    assert set(parts) == {ctx["data"], ctx["vocab"]}
    assert sum(len(triples) for triples in parts.values()) == len(graph)
