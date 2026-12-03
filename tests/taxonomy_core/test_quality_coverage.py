"""Coverage rules: each threshold on both sides of its boundary, each language rule, and nothing for an empty scope."""

from __future__ import annotations

import pytest

from ster.core import quality_coverage as qc
from ster.model import Concept, Definition, Label, LabelType, OWLProperty, RDFClass, Taxonomy

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it

EX = "http://example.org/"


def _concept(
    name: str, *, label: bool = True, definition: bool = False, lang: str = "en"
) -> Concept:
    labels = [Label(lang, name, LabelType.PREF)] if label else [Label(lang, name, LabelType.ALT)]
    defs = [Definition(lang, "d")] if definition else []
    return Concept(uri=EX + name, labels=labels, definitions=defs)


def _taxonomy(
    concepts: list[Concept] | None = None,
    classes: list[RDFClass] | None = None,
    properties: list[OWLProperty] | None = None,
) -> Taxonomy:
    tax = Taxonomy()
    tax.concepts = {c.uri: c for c in concepts or []}
    tax.owl_classes = {c.uri: c for c in classes or []}
    tax.owl_properties = {p.uri: p for p in properties or []}
    return tax


def _ids(issues: list[dict]) -> list[str]:
    return [i["check_id"] for i in issues]


def test_an_empty_ontology_has_nothing_to_cover() -> None:
    assert qc.issues_of(_taxonomy(), {"min_label_coverage": 1.0, "languages": []}) == []


@pytest.mark.parametrize(
    ("labelled", "threshold", "reported"),
    [
        (1, 0.5, False),
        (2, 0.5, False),
        (0, 0.5, True),
        (1, 0.51, True),
        (2, 1.0, False),
        (1, 1.0, True),
    ],
)
def test_label_coverage_is_reported_only_strictly_below_the_threshold(
    labelled: int, threshold: float, reported: bool
) -> None:
    # Two concepts, `labelled` of them with a prefLabel (an altLabel is not one).
    concepts = [_concept(name, label=i < labelled) for i, name in enumerate("ab")]
    issues = qc.issues_of(_taxonomy(concepts), {"min_label_coverage": threshold})
    found = [i for i in issues if i["check_id"] == qc.LABEL_COVERAGE]
    assert bool(found) is reported
    if reported:
        share = labelled / 2
        assert found == [
            {
                "severity": "warning",
                "check_id": "label-coverage",
                "message": f"Label coverage {share:.0%} is below threshold {threshold:.0%}",
                "subject": "",
            }
        ]


def test_definition_coverage_is_information_and_defaults_to_half() -> None:
    tax = _taxonomy([_concept("a", definition=True), _concept("b"), _concept("c")])
    [found] = [i for i in qc.issues_of(tax, {}) if i["check_id"] == qc.DEFINITION_COVERAGE]
    assert found["severity"] == "info"
    assert found["message"] == "Definition coverage 33% is below threshold 50%"
    tax = _taxonomy([_concept("a", definition=True), _concept("b")])
    assert qc.DEFINITION_COVERAGE not in _ids(qc.issues_of(tax, {}))  # exactly 50%: not below


def test_class_and_property_label_coverage() -> None:
    tax = _taxonomy(
        classes=[RDFClass(uri=EX + "C", labels=[Label("en", "C")]), RDFClass(uri=EX + "D")],
        properties=[
            OWLProperty(uri=EX + "p"),
            OWLProperty(uri=EX + "q", labels=[Label("en", "q")]),
        ],
    )
    issues = {i["check_id"]: i for i in qc.issues_of(tax, {})}
    assert (
        issues[qc.CLASS_LABEL_COVERAGE]["message"]
        == "Class label coverage 50% is below threshold 100%"
    )
    assert (
        issues[qc.PROPERTY_LABEL_COVERAGE]["message"]
        == "Property label coverage 50% is below threshold 100%"
    )
    assert issues[qc.CLASS_LABEL_COVERAGE]["severity"] == "warning"
    off = qc.issues_of(tax, {"min_class_label_coverage": 0.5, "min_property_label_coverage": 0.5})
    assert qc.CLASS_LABEL_COVERAGE not in _ids(off)
    assert qc.PROPERTY_LABEL_COVERAGE not in _ids(off)


def test_a_concept_without_a_preferred_label_in_a_required_language_is_named() -> None:
    tax = _taxonomy([_concept("a", lang="en"), _concept("b", lang="fr")])
    issues = [
        i
        for i in qc.issues_of(tax, {"languages": ["en", "fr"]})
        if i["check_id"] == qc.MISSING_LANGUAGE_LABEL
    ]
    assert sorted((i["subject"], i["message"]) for i in issues) == [
        (EX + "a", "Concept has no label in fr"),
        (EX + "b", "Concept has no label in en"),
    ]
    assert {i["severity"] for i in issues} == {"warning"}


def test_class_and_property_language_rules_read_their_own_lists() -> None:
    tax = _taxonomy(
        classes=[RDFClass(uri=EX + "C", labels=[Label("en", "C")])],
        properties=[OWLProperty(uri=EX + "p", labels=[Label("en", "p")])],
    )
    issues = qc.issues_of(
        tax, {"class_label_languages": ["fr"], "property_label_languages": ["en"]}
    )
    assert [
        (i["subject"], i["message"]) for i in issues if i["check_id"] == qc.MISSING_LANGUAGE_LABEL
    ] == [(EX + "C", "Class has no label in fr")]


def test_no_required_language_no_language_issue() -> None:
    tax = _taxonomy([_concept("a")], [RDFClass(uri=EX + "C")])
    assert qc.MISSING_LANGUAGE_LABEL not in _ids(qc.issues_of(tax, {}))
