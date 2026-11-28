"""The SHACL shapes files of a project: what rules they hold, what each applies to, and where a new rule goes.

A project may keep shapes files anywhere under its folder. They are read after the ontology files are loaded,
so each shape is matched against the entities every loaded file defines. Pure functions over files and a graph:
the panel and the editor ask here and never read the shapes themselves.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from rdflib import RDF, RDFS, Graph, URIRef
from rdflib.namespace import OWL, SH

from ster.project import _git_root


@dataclass(frozen=True)
class ShapeTarget:
    """One shape and the class it is aimed at, as written in *file*."""

    file: Path
    shape: str
    target: str


@dataclass(frozen=True)
class ShapeUse:
    """A shape, and how many of the loaded entities it applies to (0 and not defined: it matches nothing)."""

    target: ShapeTarget
    entities: int
    defined: bool

    @property
    def matches_nothing(self) -> bool:
        return self.entities == 0 and not self.defined


def targets_in(shapes_file: Path) -> list[ShapeTarget]:
    """The ``sh:targetClass`` of every shape in *shapes_file*; none when the file cannot be read."""
    graph = Graph()
    try:
        graph.parse(shapes_file, format="turtle")
    except Exception:  # noqa: BLE001  # a shapes file that cannot be parsed has no shapes to report
        return []
    return [
        ShapeTarget(shapes_file, str(shape), str(target))
        for shape, target in sorted(graph.subject_objects(SH.targetClass))
        if isinstance(shape, URIRef) and isinstance(target, URIRef)
    ]


def uses_of(targets: Iterable[ShapeTarget], graph: Graph) -> list[ShapeUse]:
    """For each shape, the entities of *graph* it applies to: instances of its class or of a subclass of it."""
    return [_use_of(target, graph) for target in targets]


def _use_of(target: ShapeTarget, graph: Graph) -> ShapeUse:
    cls = URIRef(target.target)
    classes = {cls, *graph.transitive_subjects(RDFS.subClassOf, cls)}
    entities = {s for c in classes for s in graph.subjects(RDF.type, c)}
    defined = any((cls, RDF.type, kind) in graph for kind in (OWL.Class, RDFS.Class))
    return ShapeUse(target, len(entities), defined)


def _distance(entity_file: Path, shapes_file: Path) -> int:
    """How many folder steps lie between the two files' folders (0: the same folder)."""
    here, there = entity_file.parent.parts, shapes_file.parent.parts
    common = 0
    for a, b in zip(here, there, strict=False):
        if a != b:
            break
        common += 1
    return (len(here) - common) + (len(there) - common)


def nearest_shapes_files(entity_file: Path, shapes_files: Iterable[Path]) -> list[Path]:
    """The shapes files closest to *entity_file*'s folder; several when they are equally close, none without any."""
    ranked = sorted((_distance(entity_file, f), f) for f in shapes_files)
    if not ranked:
        return []
    best = ranked[0][0]
    return [f for distance, f in ranked if distance == best]


def project_root_of(path: Path) -> Path:
    """The folder a project's shapes files are searched in: the git root, else the folder of *path*."""
    return _git_root(path.parent) or path.parent
