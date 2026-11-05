"""Stand-ins for the core's driven ports that need no git, no file and no store: what a test uses instead of the real one.

``tests/taxonomy_core/test_driven_ports_contract.py`` runs the same assertions against each of these and its real
adapter, so a test that uses a fake says what the real one would.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import rdflib

from ster.model import Taxonomy
from ster.validator import ValidationIssue


class FakeActivity:
    """A :class:`~ster.core.ports.FileActivity` that knows the activity it was given and nothing else."""

    def __init__(self, known: dict[Path, dict[str, Any]] | None = None) -> None:
        self._known = known or {}

    def of(self, path: Path) -> dict[str, Any] | None:
        return self._known.get(path)


class FakeValidator:
    """A :class:`~ster.core.ports.Validator` that reports the issues it was given, whatever the taxonomy."""

    def __init__(self, issues: tuple[ValidationIssue, ...] = ()) -> None:
        self._issues = issues

    def check(self, taxonomy: Taxonomy) -> tuple[ValidationIssue, ...]:
        return self._issues


class FakeGraphs:
    """A :class:`~ster.core.ports.TaxonomyGraphs` that answers the graphs it was given."""

    def __init__(self, graph: rdflib.Graph, context: rdflib.Graph | None = None) -> None:
        self._graph = graph
        self._full = rdflib.Graph()
        for triple in graph:
            self._full.add(triple)
        for triple in context or ():
            self._full.add(triple)

    def graph(self, taxonomy: Taxonomy) -> rdflib.Graph:
        return self._graph

    def full_graph(self, taxonomy: Taxonomy) -> rdflib.Graph:
        return self._full
