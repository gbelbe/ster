"""Invalid IRIs in the model: each rule alone, where an IRI is found, and one finding per IRI."""

from __future__ import annotations

import pytest

from ster.core import iri_check
from ster.model import Concept, ConceptScheme, OWLIndividual, OWLProperty, RDFClass, Taxonomy

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it

OK = "http://example.org/ok"


@pytest.mark.parametrize(
    ("iri", "invalid"),
    [
        (OK, False),
        ("http://example.org/a#b", False),
        ("http://example.org/a%20b", False),
        ("http://example.org/Bad Thing", True),
        ("http://example.org/a\tb", True),
        ("http://example.org/<a>", True),
        ('http://example.org/"a"', True),
        ("http://example.org/{a}", True),
        ("http://example.org/a|b", True),
        ("http://example.org/a\\b", True),
        ("http://example.org/a^b", True),
        ("http://example.org/a`b", True),
        ("http://example.org/a#b#c", True),
        ("http://example.org/a%zz", True),
        ("http://example.org/a%2", True),
        ("http://example.org/a%", True),
    ],
)
def test_each_rule_alone(iri: str, invalid: bool) -> None:
    assert iri_check.is_invalid(iri) is invalid


def _taxonomy(**kinds: dict) -> Taxonomy:
    tax = Taxonomy()
    for name, value in kinds.items():
        setattr(tax, name, value)
    return tax


BAD = "http://example.org/x y"


@pytest.mark.parametrize(
    "tax",
    [
        _taxonomy(concepts={BAD: Concept(uri=BAD)}),
        _taxonomy(concepts={OK: Concept(uri=OK, broader=[BAD])}),
        _taxonomy(concepts={OK: Concept(uri=OK, narrower=[BAD])}),
        _taxonomy(concepts={OK: Concept(uri=OK, related=[BAD])}),
        _taxonomy(concepts={OK: Concept(uri=OK, broad_match=[BAD])}),
        _taxonomy(concepts={OK: Concept(uri=OK, narrow_match=[BAD])}),
        _taxonomy(concepts={OK: Concept(uri=OK, related_match=[BAD])}),
        _taxonomy(concepts={OK: Concept(uri=OK, exact_match=[BAD])}),
        _taxonomy(concepts={OK: Concept(uri=OK, close_match=[BAD])}),
        _taxonomy(concepts={OK: Concept(uri=OK, top_concept_of=BAD)}),
        _taxonomy(schemes={BAD: ConceptScheme(uri=BAD)}),
        _taxonomy(schemes={OK: ConceptScheme(uri=OK, top_concepts=[BAD])}),
        _taxonomy(owl_classes={BAD: RDFClass(uri=BAD)}),
        _taxonomy(owl_classes={OK: RDFClass(uri=OK, sub_class_of=[BAD])}),
        _taxonomy(owl_classes={OK: RDFClass(uri=OK, equivalent_class=[BAD])}),
        _taxonomy(owl_classes={OK: RDFClass(uri=OK, disjoint_with=[BAD])}),
        _taxonomy(owl_properties={BAD: OWLProperty(uri=BAD)}),
        _taxonomy(owl_properties={OK: OWLProperty(uri=OK, domains=[BAD])}),
        _taxonomy(owl_properties={OK: OWLProperty(uri=OK, ranges=[BAD])}),
        _taxonomy(owl_properties={OK: OWLProperty(uri=OK, sub_property_of=[BAD])}),
        _taxonomy(owl_properties={OK: OWLProperty(uri=OK, inverse_of=[BAD])}),
        _taxonomy(owl_individuals={BAD: OWLIndividual(uri=BAD)}),
        _taxonomy(owl_individuals={OK: OWLIndividual(uri=OK, types=[BAD])}),
    ],
)
def test_an_invalid_iri_is_found_wherever_the_model_holds_it(tax: Taxonomy) -> None:
    assert iri_check.issues_of(tax) == [
        {
            "severity": "error",
            "check_id": "invalid-iri",
            "message": f"Invalid IRI '{BAD}'",
            "subject": BAD,
        }
    ]


def test_an_iri_met_twice_is_reported_once() -> None:
    tax = _taxonomy(
        concepts={
            OK: Concept(uri=OK, broader=[BAD], related=[BAD]),
            "http://example.org/b": Concept(uri="http://example.org/b", broader=[BAD]),
        }
    )
    assert [i["subject"] for i in iri_check.issues_of(tax)] == [BAD]


def test_a_clean_model_has_no_issue() -> None:
    tax = _taxonomy(concepts={OK: Concept(uri=OK, broader=["http://example.org/b"])})
    assert iri_check.issues_of(tax) == []
    assert iri_check.issues_of(Taxonomy()) == []


FILE = "file:///Users/me/onto.owl#Person"


@pytest.mark.parametrize(
    "tax",
    [
        _taxonomy(concepts={FILE: Concept(uri=FILE)}),
        _taxonomy(schemes={FILE: ConceptScheme(uri=FILE)}),
        _taxonomy(owl_classes={FILE: RDFClass(uri=FILE)}),
        _taxonomy(owl_properties={FILE: OWLProperty(uri=FILE)}),
        _taxonomy(owl_individuals={FILE: OWLIndividual(uri=FILE)}),
    ],
)
def test_an_entity_named_by_a_file_iri_is_an_error(tax: Taxonomy) -> None:
    assert iri_check.file_scheme_issues_of(tax) == [
        {
            "severity": "error",
            "check_id": "file-scheme-iri",
            "message": f"Entity IRI uses the file: scheme: {FILE}",
            "subject": FILE,
        }
    ]


def test_a_file_iri_that_is_only_pointed_at_is_not_an_entity() -> None:
    tax = _taxonomy(concepts={OK: Concept(uri=OK, broader=[FILE])})
    assert iri_check.file_scheme_issues_of(tax) == []


def test_other_schemes_and_a_clean_model_have_no_file_iri_issue() -> None:
    tax = _taxonomy(concepts={OK: Concept(uri=OK), "urn:x:y": Concept(uri="urn:x:y")})
    assert iri_check.file_scheme_issues_of(tax) == []
    assert iri_check.file_scheme_issues_of(Taxonomy()) == []


def test_the_same_file_iri_is_reported_once() -> None:
    tax = _taxonomy(concepts={FILE: Concept(uri=FILE)}, owl_classes={FILE: RDFClass(uri=FILE)})
    assert len(iri_check.file_scheme_issues_of(tax)) == 1


LAST_CONTROL = 0x1F
CODE_POINTS = 0x110000  # every character Unicode has, up to U+10FFFF


def test_the_illegal_characters_are_the_control_characters_and_every_space() -> None:
    # Regression: "any space" was once written as \s beside a control-character range; the class now names every
    # space, and this pins that it says the same as the plain rule for every character there is.
    named = set('<>"{}|\\^`\x7f')

    def illegal(char: str) -> bool:
        return char.isspace() or ord(char) <= LAST_CONTROL or char in named

    different = [
        hex(code)
        for code in range(CODE_POINTS)
        if illegal(chr(code)) != bool(iri_check._ILLEGAL.search(chr(code)))
    ]
    assert different == []
