"""Where a context file's loose statements land on an entity, and in what shape.

``_promoted_value`` and its callers were exercised only through whole-file loads, whose
assertions never looked at the result, so mutmut found no test able to tell a changed
table entry from the original (0 of 32 mutants killed in ``_promoted_value``). These
pin each rule on its own.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from rdflib import XSD, BNode, Literal, URIRef

from ster.model import Concept, Definition, Label, OWLIndividual, RDFClass, Taxonomy
from ster.store import _load_save as ls

LABELS = "labels"
LITERAL_VALUES = "literal_values"
CTX_TTL = "ctx.ttl"
MARQUE = "Marque"
HTTPS_EXAMPLE_ORG_O = "https://example.org/o"
A_BRAND = "A brand"

pytestmark = pytest.mark.mutation

LABEL = "http://www.w3.org/2000/01/rdf-schema#label"
COMMENT = "http://www.w3.org/2000/01/rdf-schema#comment"
SEE_ALSO = "http://www.w3.org/2000/01/rdf-schema#seeAlso"
BRAND = "https://example.org/brand"
P = "https://example.org/p"


# ── the predicates the table keys on ────────────────────────────────────────


def test_the_label_and_comment_predicates_are_the_rdfs_ones():
    assert ls._RDFS_LABEL == LABEL
    assert ls._RDFS_COMMENT == COMMENT


# ── _promoted_value: one rule per case ──────────────────────────────────────


def test_a_uri_object_becomes_a_property_value_whatever_the_predicate():
    assert ls._promoted_value(P, URIRef(HTTPS_EXAMPLE_ORG_O)) == (
        "property_values",
        (P, HTTPS_EXAMPLE_ORG_O),
    )


def test_a_uri_object_of_rdfs_label_is_still_a_property_value_not_a_label():
    # the URIRef check comes first: only a *literal* label is a Label
    assert ls._promoted_value(LABEL, URIRef(HTTPS_EXAMPLE_ORG_O)) == (
        "property_values",
        (LABEL, HTTPS_EXAMPLE_ORG_O),
    )


def test_a_tagged_label_keeps_its_language():
    assert ls._promoted_value(LABEL, Literal(MARQUE, lang="fr")) == (
        LABELS,
        Label(lang="fr", value=MARQUE),
    )


def test_an_untagged_label_has_an_empty_language():
    attribute, value = ls._promoted_value(LABEL, Literal("Brand"))

    assert attribute == LABELS
    assert value == Label(lang="", value="Brand")
    assert value.lang == ""


def test_a_comment_becomes_a_definition_with_its_language():
    assert ls._promoted_value(COMMENT, Literal(A_BRAND, lang="en")) == (
        "comments",
        Definition(lang="en", value=A_BRAND),
    )


def test_an_untagged_comment_has_an_empty_language():
    assert ls._promoted_value(COMMENT, Literal(A_BRAND)) == (
        "comments",
        Definition(lang="", value=A_BRAND),
    )


def test_a_comment_with_a_language_keeps_it_in_the_definition():
    assert ls._promoted_value(COMMENT, Literal("x", lang="de"))[1].lang == "de"


def test_any_other_literal_is_a_literal_value_with_its_language():
    assert ls._promoted_value(P, Literal("chez nous", lang="fr")) == (
        LITERAL_VALUES,
        (P, "chez nous", "fr"),
    )


def test_an_untagged_literal_has_an_empty_language_in_the_triple():
    assert ls._promoted_value(P, Literal("plain")) == (LITERAL_VALUES, (P, "plain", ""))


def test_a_typed_literal_is_kept_as_its_lexical_text():
    assert ls._promoted_value(P, Literal(5, datatype=XSD.integer)) == (
        LITERAL_VALUES,
        (P, "5", ""),
    )


def test_a_literal_with_a_datatype_and_no_language_keeps_an_empty_language():
    assert ls._promoted_value(P, Literal("5", datatype=XSD.integer))[1][2] == ""


def test_an_object_with_no_language_at_all_has_an_empty_one():
    # a blank node is neither a URI nor a Literal: it has no .language attribute to read
    assert ls._promoted_value(P, BNode("b1")) == (LITERAL_VALUES, (P, "b1", ""))


def test_a_language_never_changes_which_list_a_plain_predicate_lands_in():
    # tagging a value must not turn it into a label or a comment
    assert ls._promoted_value(SEE_ALSO, Literal("x", lang="en"))[0] == LITERAL_VALUES


def test_a_predicate_that_merely_contains_label_is_not_a_label():
    assert ls._promoted_value(LABEL + "s", Literal("x"))[0] == LITERAL_VALUES
    assert ls._promoted_value(COMMENT + "s", Literal("x"))[0] == LITERAL_VALUES


# ── _can_hold ────────────────────────────────────────────────────────────────


def test_a_concept_cannot_hold_a_promoted_rdfs_label():
    # skos labels live there: an rdfs:label filed in them is written back as another statement
    assert ls._can_hold(Concept(uri=BRAND), LABELS) is False


def test_a_concept_can_hold_the_other_lists_it_has():
    assert ls._can_hold(Concept(uri=BRAND), "broader") is True


def test_an_individual_can_hold_labels():
    assert ls._can_hold(OWLIndividual(uri=BRAND), LABELS) is True


def test_an_attribute_the_entity_lacks_is_not_holdable():
    assert ls._can_hold(OWLIndividual(uri=BRAND), "no_such_list") is False


def test_an_attribute_that_is_not_a_list_is_not_holdable():
    assert ls._can_hold(OWLIndividual(uri=BRAND), "uri") is False


# ── _entity_holding ──────────────────────────────────────────────────────────


def test_an_unknown_uri_has_no_holder():
    assert ls._entity_holding(Taxonomy(), BRAND, LABELS) is None


def test_the_entity_registered_under_the_uri_is_found():
    taxonomy = Taxonomy()
    individual = taxonomy.owl_individuals[BRAND] = OWLIndividual(uri=BRAND)

    assert ls._entity_holding(taxonomy, BRAND, LABELS) is individual


def test_a_punned_uri_keeps_the_statement_on_the_first_entity_able_to_hold_it():
    taxonomy = Taxonomy()
    cls = taxonomy.owl_classes[BRAND] = RDFClass(uri=BRAND)
    taxonomy.owl_individuals[BRAND] = OWLIndividual(uri=BRAND)

    assert ls._entity_holding(taxonomy, BRAND, LABELS) is cls


def test_an_entity_that_cannot_hold_it_is_skipped_for_one_that_can():
    taxonomy = Taxonomy()
    taxonomy.concepts[BRAND] = Concept(uri=BRAND)
    individual = taxonomy.owl_individuals[BRAND] = OWLIndividual(uri=BRAND)

    assert ls._entity_holding(taxonomy, BRAND, LABELS) is individual


# ── _promote_one ─────────────────────────────────────────────────────────────


def test_a_triple_about_an_unknown_entity_is_not_promoted():
    taxonomy = Taxonomy()

    assert ls._promote_one(taxonomy, (URIRef(BRAND), URIRef(P), Literal("x"))) is False


def test_a_promoted_literal_lands_on_its_entity():
    taxonomy = Taxonomy()
    individual = taxonomy.owl_individuals[BRAND] = OWLIndividual(uri=BRAND)

    promoted = ls._promote_one(taxonomy, (URIRef(BRAND), URIRef(P), Literal("x", lang="en")))

    assert promoted is True
    assert individual.literal_values == [(P, "x", "en")]


def test_a_promoted_label_lands_in_labels():
    taxonomy = Taxonomy()
    individual = taxonomy.owl_individuals[BRAND] = OWLIndividual(uri=BRAND)

    ls._promote_one(taxonomy, (URIRef(BRAND), URIRef(LABEL), Literal(MARQUE, lang="fr")))

    assert individual.labels == [Label(lang="fr", value=MARQUE)]
    assert individual.literal_values == []


def test_promoting_the_same_statement_twice_adds_it_once():
    taxonomy = Taxonomy()
    individual = taxonomy.owl_individuals[BRAND] = OWLIndividual(uri=BRAND)
    triple = (URIRef(BRAND), URIRef(P), Literal("x"))

    assert ls._promote_one(taxonomy, triple) is True
    assert ls._promote_one(taxonomy, triple) is True
    assert individual.literal_values == [(P, "x", "")]


def test_a_second_different_value_is_added_beside_the_first():
    taxonomy = Taxonomy()
    individual = taxonomy.owl_individuals[BRAND] = OWLIndividual(uri=BRAND)

    ls._promote_one(taxonomy, (URIRef(BRAND), URIRef(P), Literal("a")))
    ls._promote_one(taxonomy, (URIRef(BRAND), URIRef(P), Literal("b")))

    assert individual.literal_values == [(P, "a", ""), (P, "b", "")]


def test_a_label_on_a_concept_is_left_alone_and_reported_unpromoted():
    taxonomy = Taxonomy()
    concept = taxonomy.concepts[BRAND] = Concept(uri=BRAND)

    promoted = ls._promote_one(taxonomy, (URIRef(BRAND), URIRef(LABEL), Literal("x")))

    assert promoted is False
    assert concept.labels == []


# ── _promote_residue ─────────────────────────────────────────────────────────


def test_residue_is_split_into_what_was_promoted_and_what_remains(tmp_path):
    taxonomy = Taxonomy()
    taxonomy.owl_individuals[BRAND] = OWLIndividual(uri=BRAND)
    kept = (URIRef(BRAND), URIRef(P), Literal("x"))
    orphan = (URIRef("https://example.org/ghost"), URIRef(P), Literal("y"))

    rest = ls._promote_residue(taxonomy, [kept, orphan], tmp_path / CTX_TTL)

    assert rest == [orphan]


def test_a_promotion_is_recorded_against_its_file_with_the_exact_terms(tmp_path):
    taxonomy = Taxonomy()
    taxonomy.owl_individuals[BRAND] = OWLIndividual(uri=BRAND)
    path = tmp_path / CTX_TTL
    tagged = Literal(MARQUE, lang="fr")
    triple = (URIRef(BRAND), URIRef(LABEL), tagged, "extra-ignored")

    ls._promote_residue(taxonomy, [triple], path)

    recorded = taxonomy.context_statements[path]
    assert recorded == [(URIRef(BRAND), URIRef(LABEL), tagged)]
    # verbatim terms, not their string forms: the writer strips these exact objects
    assert isinstance(recorded[0][2], Literal) and recorded[0][2].language == "fr"


def test_two_promotions_from_one_file_share_one_record(tmp_path):
    taxonomy = Taxonomy()
    taxonomy.owl_individuals[BRAND] = OWLIndividual(uri=BRAND)
    path = tmp_path / CTX_TTL

    ls._promote_residue(
        taxonomy,
        [(URIRef(BRAND), URIRef(P), Literal("a")), (URIRef(BRAND), URIRef(P), Literal("b"))],
        path,
    )

    assert len(taxonomy.context_statements[path]) == 2


def test_residue_with_nothing_to_promote_records_nothing(tmp_path):
    taxonomy = Taxonomy()
    triple = (URIRef(BRAND), URIRef(P), Literal("x"))

    rest = ls._promote_residue(taxonomy, [triple], Path(tmp_path / CTX_TTL))

    assert rest == [triple]
    assert taxonomy.context_statements == {}
