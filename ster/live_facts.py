"""What a live endpoint declared for itself, as plain values: the names it gave and what it could not be asked.

Kept apart from :mod:`ster.live_vocabulary`, which reads them, so the code that only checks a query against these
names (``ster.schema_check``) does not load the endpoint machinery that produced them.
"""

from __future__ import annotations

from dataclasses import dataclass, field

LINKS_PART = "the object properties"
CLASSES_PART = "the classes"
HEADER_PART = "the ontology header"
SCHEMES_PART = "the concept schemes"
LABELS_PART = "the label predicates"
PARTS = (
    "the types",
    HEADER_PART,
    SCHEMES_PART,
    CLASSES_PART,
    LINKS_PART,
    LABELS_PART,
)  # what is asked, in order


@dataclass(frozen=True)
class Link:
    """An object property and where it goes: from the instances of *domain* to those of *range*."""

    predicate: str
    domain: str
    range: str


@dataclass(frozen=True)
class Declared:
    """The names the endpoint declares for itself; each is None, not empty, when it could not be read."""

    predicates: list[str] | None = field(default_factory=list)  # the object properties
    classes: list[str] | None = field(default_factory=list)
    schemes: list[str] | None = field(default_factory=list)
    ontology: str | None = (
        None  # the first declared ontology; None when none is, or it could not be read
    )


@dataclass(frozen=True)
class LiveFacts:
    """The names a live endpoint gave, in the order it gave them, and what it could not be asked."""

    types: list[str]
    declared: Declared = field(default_factory=Declared)
    label_predicates: list[str] = field(
        default_factory=list
    )  # those of the standard ones a subject carries
    links: list[Link] = field(default_factory=list)
    examples: dict[str, str] = field(default_factory=dict)
    not_read: list[tuple[str, str]] = field(default_factory=list)
    prefixes: dict[str, str] = field(
        default_factory=dict
    )  # those the endpoint keeps: asked, never required

    @property
    def predicates(self) -> list[str] | None:
        return self.declared.predicates

    @property
    def classes(self) -> list[str] | None:
        return self.declared.classes

    @property
    def schemes(self) -> list[str] | None:
        return self.declared.schemes

    @property
    def ontology(self) -> str | None:
        return self.declared.ontology

    @property
    def read(self) -> list[str]:
        """The parts that answered, in the order they are asked."""
        unread = {part for part, _reason in self.not_read}
        return [part for part in PARTS if part not in unread]
