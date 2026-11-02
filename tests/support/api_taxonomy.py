"""The small animals-and-tools ontology the REST API's unit tests run against."""

from __future__ import annotations

from ster.model import Label, LabelType, OWLProperty, RDFClass, Taxonomy

NS = "https://example.org/onto#"
# Each class and the one it is a subclass of: animals on one side, tools on the other.
ANIMAL = "Animal"
TOOL = "Tool"
SUBCLASS_OF = {ANIMAL: None, "Dog": ANIMAL, "Cat": ANIMAL, TOOL: None, "Hammer": TOOL}


def uri(name: str) -> str:
    return NS + name


def _label(value: str) -> list[Label]:
    return [Label(lang="en", value=value, type=LabelType.PREF)]


def make_taxonomy() -> Taxonomy:
    taxonomy = Taxonomy()
    taxonomy.namespace_bindings[""] = NS
    for name, parent in SUBCLASS_OF.items():
        taxonomy.owl_classes[uri(name)] = RDFClass(
            uri=uri(name), labels=_label(name), sub_class_of=[uri(parent)] if parent else []
        )
    taxonomy.owl_properties[uri("uses")] = OWLProperty(
        uri=uri("uses"),
        prop_type="ObjectProperty",
        labels=_label("uses"),
        domains=[uri("Dog")],
        ranges=[uri("Hammer")],
    )
    return taxonomy
