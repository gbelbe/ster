"""Coverage rules: how completely an ontology is labelled and defined, read from ster's own model.

turtle-lsp reports each thing that is missing, never how much of the ontology has it, and a threshold ("at least 50%
of the concepts have a definition") needs the total. ster has the whole model, so it counts. The rules are pure: a
:class:`~ster.model.Taxonomy` and the thresholds in, plain issue dicts out (``severity``, ``check_id``, ``message``,
``subject``), the shape every other finding has, so the TUI shows them beside turtle-lsp's.

A coverage rule has no subject: it speaks about the whole ontology. A language rule names the entity that lacks the
label.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from ..model import LabelType, Taxonomy

LABEL_COVERAGE = "label-coverage"
DEFINITION_COVERAGE = "definition-coverage"
CLASS_LABEL_COVERAGE = "class-label-coverage"
PROPERTY_LABEL_COVERAGE = "property-label-coverage"
MISSING_LANGUAGE_LABEL = "missing-language-label"

Issue = dict[str, str]


_WARNING = "warning"


def _issue(severity: str, check_id: str, message: str, subject: str = "") -> Issue:
    return {"severity": severity, "check_id": check_id, "message": message, "subject": subject}


def _share(entities: Iterable[Any], has: Callable[[Any], bool]) -> float | None:
    """The fraction of *entities* for which *has* holds; None when there are none (nothing to cover)."""
    items = list(entities)
    if not items:
        return None
    return sum(1 for item in items if has(item)) / len(items)


def _below(
    share: float | None, threshold: float, severity: str, check_id: str, what: str
) -> list[Issue]:
    """One issue when *share* is strictly below *threshold*, else none."""
    if share is None or share >= threshold:
        return []
    return [
        _issue(
            severity, check_id, f"{what} coverage {share:.0%} is below threshold {threshold:.0%}"
        )
    ]


def _has_pref_label(concept: Any) -> bool:
    return any(label.type == LabelType.PREF for label in concept.labels)


def _lacking_language(
    entities: dict[str, Any],
    languages: Iterable[str],
    has_label: Callable[[Any, str], bool],
    what: str,
) -> list[Issue]:
    issues = []
    for lang in languages:
        for uri, entity in entities.items():
            if not has_label(entity, lang):
                issues.append(
                    _issue(_WARNING, MISSING_LANGUAGE_LABEL, f"{what} has no label in {lang}", uri)
                )
    return issues


def _pref_in(concept: Any, lang: str) -> bool:
    return any(label.type == LabelType.PREF and label.lang == lang for label in concept.labels)


def _label_in(entity: Any, lang: str) -> bool:
    return any(label.lang == lang for label in entity.labels)


def issues_of(taxonomy: Taxonomy, quality: dict) -> list[Issue]:
    """The coverage issues of *taxonomy* under the thresholds and languages of *quality* (ster's quality config)."""
    concepts = taxonomy.concepts
    out: list[Issue] = []
    out += _below(
        _share(concepts.values(), _has_pref_label),
        quality.get("min_label_coverage", 1.0),
        _WARNING,
        LABEL_COVERAGE,
        "Label",
    )
    out += _below(
        _share(concepts.values(), lambda c: bool(c.definitions)),
        quality.get("min_definition_coverage", 0.5),
        "info",
        DEFINITION_COVERAGE,
        "Definition",
    )
    out += _below(
        _share(taxonomy.owl_classes.values(), lambda c: bool(c.labels)),
        quality.get("min_class_label_coverage", 1.0),
        _WARNING,
        CLASS_LABEL_COVERAGE,
        "Class label",
    )
    out += _below(
        _share(taxonomy.owl_properties.values(), lambda p: bool(p.labels)),
        quality.get("min_property_label_coverage", 1.0),
        _WARNING,
        PROPERTY_LABEL_COVERAGE,
        "Property label",
    )
    out += _lacking_language(concepts, quality.get("languages", []), _pref_in, "Concept")
    out += _lacking_language(
        taxonomy.owl_classes, quality.get("class_label_languages", []), _label_in, "Class"
    )
    out += _lacking_language(
        taxonomy.owl_properties, quality.get("property_label_languages", []), _label_in, "Property"
    )
    return out
