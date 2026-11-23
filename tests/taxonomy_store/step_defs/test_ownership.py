"""BDD step definitions for tests/features/io/ownership.feature."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import rdflib
from pytest_bdd import given, parsers, scenarios, then, when
from rdflib import URIRef
from rdflib.namespace import RDFS

from ster import store
from ster.model import Label
from ster.provenance import partition
from ster.store import _load_save
from ster.store._to_graph import taxonomy_to_graph

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

scenarios("../../features/io/ownership.feature")
scenarios("../../features/io/multifile_save.feature")

NS = "https://example.org/o#"
HEAD = f"@prefix owl: <http://www.w3.org/2002/07/owl#> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n@prefix ex: <{NS}> .\n"
SECOND_FILE = 2  # the write that is made to fail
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


@given("both files are loaded with the data file editable")  # noqa: V103  # pytest-bdd step, collected by decorator
@when("both files are loaded with the data file editable")  # noqa: V103  # pytest-bdd step, collected by decorator
def load_both(ctx: dict[str, Any]) -> None:
    ctx["tax"] = store.load(ctx["data"], context=[ctx["vocab"]], unlock=_unlocked(ctx))


@given(parsers.parse("the vocabulary file also carries a header {header}"))  # noqa: V103  # pytest-bdd step, collected by decorator
def vocabulary_header(ctx: dict[str, Any], header: str) -> None:
    ctx["vocab"].write_text(
        ctx["vocab"].read_text(encoding="utf-8") + f"{header} .\n", encoding="utf-8"
    )
    ctx["tax"] = store.load(ctx["data"], context=[ctx["vocab"]], unlock=_unlocked(ctx))


@when(parsers.parse('the {language} label of "{name}" is changed to "{value}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def change_label(ctx: dict[str, Any], language: str, name: str, value: str) -> None:
    for label in ctx["tax"].owl_classes[NS + name].labels:
        if label.lang == LANGUAGE[language]:
            label.value = value


@when(parsers.parse('a German label "{value}" is added to "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def add_german(ctx: dict[str, Any], value: str, name: str) -> None:
    ctx["tax"].owl_classes[NS + name].labels.append(Label(lang="de", value=value))
    ctx["added"] = value


def _unlocked(ctx: dict[str, Any]) -> list[Path]:
    return [] if ctx.get("locked") else [ctx["vocab"]]


def _remember(ctx: dict[str, Any]) -> None:
    ctx["before"] = {name: ctx[name].read_bytes() for name in ("data", "vocab")}


@when("the data file is saved")  # noqa: V103  # pytest-bdd step, collected by decorator
def save_data(ctx: dict[str, Any]) -> None:
    if "before" not in ctx:
        _remember(ctx)
    try:
        store.save(ctx["tax"], ctx["data"])
        ctx["failed"] = False
    except OSError:
        ctx["failed"] = True


@when("the vocabulary file is saved")  # noqa: V103  # pytest-bdd step, collected by decorator
def save_vocab(ctx: dict[str, Any]) -> None:
    if "before" not in ctx:
        _remember(ctx)
    store.save(ctx["tax"], ctx["vocab"])


@when("the vocabulary file is replaced by a copy made now")  # noqa: V103  # pytest-bdd step, collected by decorator
def copy_vocab(ctx: dict[str, Any]) -> None:
    ctx["copy"] = ctx["vocab"].read_bytes()
    ctx["before"]["vocab"] = ctx["copy"]


@when("writing the second file will fail")  # noqa: V103  # pytest-bdd step, collected by decorator
def second_write_fails(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    real = _load_save._stage
    calls = []

    def stage(path: Path, data: str) -> Path:
        calls.append(path)
        if len(calls) == SECOND_FILE:
            raise OSError("disk full")
        return real(path, data)

    monkeypatch.setattr(_load_save, "_stage", stage)


def _graph(path: Path) -> rdflib.Graph:
    graph = rdflib.Graph()
    graph.parse(path)
    return graph


def _labels(ctx: dict[str, Any], which: str, name: str, language: str) -> set[str]:
    graph = _graph(ctx[which])
    return {
        str(v)
        for v in graph.objects(URIRef(NS + name), RDFS.label)
        if v.language == LANGUAGE[language]
    }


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


@then(parsers.parse('the {which} file has the {language} label "{value}" on "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def file_has_label(ctx: dict[str, Any], which: str, language: str, value: str, name: str) -> None:
    assert value in _labels(ctx, "data" if which == "data" else "vocab", name, language)


@then(parsers.parse('the {which} file no longer has the {language} label "{value}" on "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def file_lacks_label(ctx: dict[str, Any], which: str, language: str, value: str, name: str) -> None:
    assert value not in _labels(ctx, "data" if which == "data" else "vocab", name, language)


@then(parsers.parse('the data file has no {language} label on "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def data_has_no_label(ctx: dict[str, Any], language: str, name: str) -> None:
    assert _labels(ctx, "data", name, language) == set()


@then(parsers.parse('the data file does not mention "{text}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def data_lacks_text(ctx: dict[str, Any], text: str) -> None:
    assert text not in ctx["data"].read_text(encoding="utf-8")


@then(parsers.parse("the {which} file is byte-for-byte what it was"))  # noqa: V103  # pytest-bdd step, collected by decorator
def file_unchanged(ctx: dict[str, Any], which: str) -> None:
    name = "data" if which == "data" else "vocab"
    assert ctx[name].read_bytes() == ctx["before"][name]


@then("the vocabulary file is byte-for-byte what the copy was")  # noqa: V103  # pytest-bdd step, collected by decorator
def vocab_is_copy(ctx: dict[str, Any]) -> None:
    assert ctx["vocab"].read_bytes() == ctx["copy"]


@then(parsers.parse("the vocabulary file still carries the header {header}"))  # noqa: V103  # pytest-bdd step, collected by decorator
def vocab_has_header(ctx: dict[str, Any], header: str) -> None:
    subject = header.split()[0].removeprefix("ex:")
    assert (URIRef(NS + subject), rdflib.RDF.type, rdflib.OWL.Ontology) in _graph(ctx["vocab"])


@then("saving fails")  # noqa: V103  # pytest-bdd step, collected by decorator
def saving_failed(ctx: dict[str, Any]) -> None:
    assert ctx["failed"] is True


@then("no temporary file is left in the folder")  # noqa: V103  # pytest-bdd step, collected by decorator
def no_temp_files(ctx: dict[str, Any]) -> None:
    assert sorted(p.name for p in ctx["folder"].iterdir()) == ["data.ttl", "vocab.ttl"]


@given("the vocabulary file is locked")  # noqa: V103  # pytest-bdd step, collected by decorator
@when("the vocabulary file is locked")
def lock_vocabulary(ctx: dict[str, Any]) -> None:
    ctx["locked"] = True
    ctx["tax"] = store.load(ctx["data"], context=[ctx["vocab"]], unlock=_unlocked(ctx))


@then(parsers.parse('"{name}" is locked'))  # noqa: V103  # pytest-bdd step, collected by decorator
def entity_locked(ctx: dict[str, Any], name: str) -> None:
    assert ctx["tax"].is_locked(NS + name) is True


@then(parsers.parse('"{name}" is not locked'))  # noqa: V103  # pytest-bdd step, collected by decorator
def entity_not_locked(ctx: dict[str, Any], name: str) -> None:
    assert ctx["tax"].is_locked(NS + name) is False
