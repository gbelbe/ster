"""Which file a changed or new statement belongs to: by what it is about, not only by its exact value."""

from __future__ import annotations

from pathlib import Path

import pytest
from rdflib import Literal, URIRef
from rdflib.namespace import RDFS, XSD

from ster import store
from ster.provenance import literal_key, partition

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

NS = "https://example.org/k#"
HEAD = f"@prefix owl: <http://www.w3.org/2002/07/owl#> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n@prefix ex: <{NS}> .\n"
SHOP = URIRef(NS + "Shop")


def _session(tmp_path: Path):
    data = tmp_path / "data.ttl"
    vocab = tmp_path / "vocab.ttl"
    data.write_text(HEAD + 'ex:Shop a owl:Class ; rdfs:label "Shop"@en .\n', encoding="utf-8")
    vocab.write_text(
        HEAD + 'ex:Shop rdfs:label "Boutique"@fr ; ex:code "A-1" ; ex:sells ex:Paint .\n',
        encoding="utf-8",
    )
    return data, vocab, store.load(data, context=[vocab])


def _file_of(tmp_path: Path, triple: tuple):
    data, vocab, tax = _session(tmp_path)
    return store.provenance(tax).file_of(triple), data, vocab


def test_a_literal_is_keyed_by_subject_predicate_and_language() -> None:
    assert literal_key((SHOP, RDFS.label, Literal("x", lang="fr"))) == (
        str(SHOP),
        str(RDFS.label),
        "fr",
    )


def test_a_typed_literal_is_keyed_by_its_datatype() -> None:
    assert literal_key((SHOP, RDFS.label, Literal("3", datatype=XSD.integer))) == (
        str(SHOP),
        str(RDFS.label),
        str(XSD.integer),
    )


def test_a_plain_literal_has_no_language_and_no_datatype_in_its_key() -> None:
    assert literal_key((SHOP, RDFS.label, Literal("x")))[2] == ""


def test_a_statement_about_a_resource_has_no_key() -> None:
    assert literal_key((SHOP, RDFS.seeAlso, URIRef(NS + "Paint"))) is None


def test_a_changed_french_label_stays_with_the_file_that_gave_the_french_one(
    tmp_path: Path,
) -> None:
    owner, _data, vocab = _file_of(tmp_path, (SHOP, RDFS.label, Literal("Magasin", lang="fr")))

    assert owner == vocab


def test_a_new_german_label_has_no_supplier_so_it_goes_with_the_entity(tmp_path: Path) -> None:
    owner, data, _vocab = _file_of(tmp_path, (SHOP, RDFS.label, Literal("Laden", lang="de")))

    assert owner == data


def test_a_changed_plain_literal_stays_with_the_file_that_gave_one(tmp_path: Path) -> None:
    owner, _data, vocab = _file_of(tmp_path, (SHOP, URIRef(NS + "code"), Literal("B-2")))

    assert owner == vocab


def test_a_key_both_files_use_is_not_taken_from_the_editable_file(tmp_path: Path) -> None:
    data = tmp_path / "data.ttl"
    vocab = tmp_path / "vocab.ttl"
    data.write_text(HEAD + 'ex:Shop a owl:Class ; rdfs:label "Shop"@en .\n', encoding="utf-8")
    vocab.write_text(HEAD + 'ex:Shop rdfs:label "Store"@en .\n', encoding="utf-8")
    tax = store.load(data, context=[vocab])

    assert store.provenance(tax).file_of((SHOP, RDFS.label, Literal("Shop", lang="en"))) == data
    assert store.provenance(tax).file_of((SHOP, RDFS.label, Literal("Shop 2", lang="en"))) == data


def test_the_same_language_on_another_predicate_is_not_the_same_key(tmp_path: Path) -> None:
    owner, data, _vocab = _file_of(tmp_path, (SHOP, RDFS.comment, Literal("Boutique", lang="fr")))

    assert owner == data


def test_the_same_predicate_on_another_subject_is_not_the_same_key(tmp_path: Path) -> None:
    owner, data, _vocab = _file_of(
        tmp_path, (URIRef(NS + "Other"), RDFS.label, Literal("Boutique", lang="fr"))
    )

    assert owner == data


def test_a_new_resource_value_is_not_pulled_into_the_context_file_by_a_key(tmp_path: Path) -> None:
    owner, data, _vocab = _file_of(tmp_path, (SHOP, URIRef(NS + "sells"), URIRef(NS + "Soap")))

    assert owner == data


def test_the_exact_statement_a_context_file_gave_still_belongs_to_it(tmp_path: Path) -> None:
    owner, _data, vocab = _file_of(tmp_path, (SHOP, URIRef(NS + "sells"), URIRef(NS + "Paint")))

    assert owner == vocab


def test_partition_sorts_triples_by_file_and_keeps_only_the_three_terms(tmp_path: Path) -> None:
    data, vocab, tax = _session(tmp_path)
    fr = (SHOP, RDFS.label, Literal("Magasin", lang="fr"))
    en = (SHOP, RDFS.label, Literal("Shop", lang="en"))

    parts = partition(tax, [fr + (URIRef(NS + "ignored"),), en])

    assert parts == {vocab: {fr}, data: {en}}


def test_partition_of_nothing_is_empty(tmp_path: Path) -> None:
    _data, _vocab, tax = _session(tmp_path)

    assert partition(tax, []) == {}
