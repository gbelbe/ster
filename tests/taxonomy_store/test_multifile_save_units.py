"""The small parts of a multi-file save: what counts as matchable, what the baseline becomes, how a file is written."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from rdflib import BNode, Literal, URIRef
from rdflib.namespace import RDFS

from ster import store
from ster.model import Label
from ster.store import _load_save

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

NS = "https://example.org/u#"
HEAD = f"@prefix owl: <http://www.w3.org/2002/07/owl#> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n@prefix ex: <{NS}> .\n"
SHOP = URIRef(NS + "Shop")
URI = URIRef(NS + "x")


def _session(tmp_path: Path):
    data, vocab = tmp_path / "data.ttl", tmp_path / "vocab.ttl"
    data.write_text(HEAD + 'ex:Shop a owl:Class ; rdfs:label "Shop"@en .\n', encoding="utf-8")
    vocab.write_text(HEAD + 'ex:Shop rdfs:label "Boutique"@fr .\n', encoding="utf-8")
    return data, vocab, store.load(data, context=[vocab], unlock=[vocab])


def _french(tax, value: str) -> None:
    for label in tax.owl_classes[str(SHOP)].labels:
        if label.lang == "fr":
            label.value = value


FRENCH_OLD = (SHOP, RDFS.label, Literal("Boutique", lang="fr"))
FRENCH_NEW = (SHOP, RDFS.label, Literal("Magasin", lang="fr"))
FRENCH_NEWER = (SHOP, RDFS.label, Literal("Épicerie", lang="fr"))


# ── what can be matched between two serialisations ───────────────────────────


@pytest.mark.parametrize(
    ("triple", "ground"),
    [
        ((URI, RDFS.label, Literal("a")), True),
        ((BNode(), RDFS.label, Literal("a")), False),
        ((URI, RDFS.label, BNode()), False),
        ((URI, BNode(), Literal("a")), False),
        ((URI, RDFS.label, Literal("a"), BNode()), True),  # only the first three terms count
    ],
)
def test_only_a_triple_without_a_blank_node_can_be_matched(triple: tuple, ground: bool) -> None:
    assert _load_save._is_ground(triple) is ground


# ── the baseline follows what was written ────────────────────────────────────


def test_the_baseline_at_load_is_what_the_context_file_owns(tmp_path: Path) -> None:
    _data, vocab, tax = _session(tmp_path)

    assert tax.context_baseline[vocab] == {FRENCH_OLD}


def test_after_a_save_the_baseline_swaps_the_old_statement_for_the_new_one(tmp_path: Path) -> None:
    data, vocab, tax = _session(tmp_path)
    _french(tax, "Magasin")

    store.save(tax, data)

    assert tax.context_baseline[vocab] == {FRENCH_NEW}


def test_a_second_change_is_diffed_from_the_first_save_not_from_the_load(tmp_path: Path) -> None:
    data, vocab, tax = _session(tmp_path)
    _french(tax, "Magasin")
    store.save(tax, data)
    _french(tax, "Épicerie")

    store.save(tax, data)

    assert tax.context_baseline[vocab] == {FRENCH_NEWER}
    assert "Épicerie" in vocab.read_text(encoding="utf-8")
    assert "Magasin" not in vocab.read_text(encoding="utf-8")


def test_a_save_that_changed_nothing_leaves_the_baseline_alone(tmp_path: Path) -> None:
    data, vocab, tax = _session(tmp_path)

    store.save(tax, data)

    assert tax.context_baseline[vocab] == {FRENCH_OLD}


def test_a_taxonomy_with_no_baseline_writes_no_context_file(tmp_path: Path) -> None:
    data, vocab, tax = _session(tmp_path)
    tax.context_baseline = {}
    _french(tax, "Magasin")
    before = vocab.read_bytes()

    store.save(tax, data)

    assert vocab.read_bytes() == before


def test_a_new_label_no_context_file_supplied_is_written_in_the_editable_file_only(
    tmp_path: Path,
) -> None:
    data, vocab, tax = _session(tmp_path)
    tax.owl_classes[str(SHOP)].labels.append(Label(lang="de", value="Laden"))

    store.save(tax, data)

    assert "Laden" in data.read_text(encoding="utf-8")
    assert "Laden" not in vocab.read_text(encoding="utf-8")
    assert tax.context_baseline[vocab] == {FRENCH_OLD}


def test_saving_to_a_new_path_writes_no_context_file(tmp_path: Path) -> None:
    _data, vocab, tax = _session(tmp_path)
    _french(tax, "Magasin")
    before = vocab.read_bytes()

    store.save(tax, tmp_path / "copy.ttl")

    assert vocab.read_bytes() == before


# ── writing a file ───────────────────────────────────────────────────────────


def test_a_file_is_written_whole_and_no_temp_file_stays(tmp_path: Path) -> None:
    target = tmp_path / "out.ttl"

    _load_save._atomic_write_text(target, "hello")

    assert target.read_text(encoding="utf-8") == "hello"
    assert [p.name for p in tmp_path.iterdir()] == ["out.ttl"]


def test_a_failed_replace_leaves_the_old_file_and_no_temp_file(tmp_path: Path, monkeypatch) -> None:
    target = tmp_path / "out.ttl"
    target.write_text("old", encoding="utf-8")

    def refuse(_source, _target):
        raise OSError("no")

    monkeypatch.setattr(os, "replace", refuse)

    with pytest.raises(OSError, match="no"):
        _load_save._atomic_write_text(target, "new")

    assert target.read_text(encoding="utf-8") == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["out.ttl"]


def test_a_failure_while_staging_leaves_no_temp_file(tmp_path: Path, monkeypatch) -> None:
    def refuse(_fd, _mode, **_kw):
        raise OSError("closed")

    monkeypatch.setattr(os, "fdopen", refuse)

    with pytest.raises(OSError, match="closed"):
        _load_save._stage(tmp_path / "out.ttl", "x")

    assert list(tmp_path.iterdir()) == []


def test_every_file_is_staged_before_any_is_replaced(tmp_path: Path, monkeypatch) -> None:
    first, second = tmp_path / "a.ttl", tmp_path / "b.ttl"
    first.write_text("old a", encoding="utf-8")
    second.write_text("old b", encoding="utf-8")
    real = _load_save._stage
    staged = []

    def stage(path, data):
        if staged:
            raise OSError("full")
        staged.append(path)
        return real(path, data)

    monkeypatch.setattr(_load_save, "_stage", stage)

    with pytest.raises(OSError):
        _load_save._commit([(first, "new a"), (second, "new b")])

    assert first.read_text(encoding="utf-8") == "old a"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.ttl", "b.ttl"]
