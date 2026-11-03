"""The editor builds its graphs through the installed graph builder, and refuses when there is none."""

from __future__ import annotations

import pytest

from ster.model import Label, LabelType, RDFClass, Taxonomy
from ster.store.graphs import StoreGraphs
from ster.tui import graphs as front_end
from ster.tui import query

pytestmark = pytest.mark.tui  # noqa: V107  # pytest reads it

NS = "https://example.org/zoo#"
DOG = NS + "Dog"
NO_GRAPHS = "no graph builder"  # what the refusing builder says


def _taxonomy() -> Taxonomy:
    taxonomy = Taxonomy()
    taxonomy.namespace_bindings[""] = NS
    taxonomy.owl_classes[DOG] = RDFClass(
        uri=DOG, labels=[Label(lang="en", value="Dog", type=LabelType.PREF)]
    )
    return taxonomy


def test_with_nothing_installed_the_current_builder_refuses_to_build_the_graph() -> None:
    front_end.install(None)

    with pytest.raises(RuntimeError, match=NO_GRAPHS):
        front_end.current().graph(_taxonomy())


def test_with_nothing_installed_the_current_builder_refuses_to_build_the_full_graph() -> None:
    front_end.install(None)

    with pytest.raises(RuntimeError, match=NO_GRAPHS):
        front_end.current().full_graph(_taxonomy())


def test_the_installed_builder_is_the_one_the_front_end_gets() -> None:
    held = StoreGraphs()

    front_end.install(held)

    assert front_end.current() is held


def test_the_store_builder_describes_the_taxonomy_in_both_graphs() -> None:
    taxonomy = _taxonomy()
    builder = StoreGraphs()

    graph = builder.graph(taxonomy)
    full = builder.full_graph(taxonomy)

    assert any(str(s) == DOG for s in graph.subjects())
    assert any(str(s) == DOG for s in full.subjects())


def test_a_query_runs_against_the_graph_the_installed_builder_made() -> None:
    front_end.install(StoreGraphs())

    result = query.run(
        _taxonomy(), "SELECT ?c WHERE { ?c a <http://www.w3.org/2002/07/owl#Class> }"
    )

    assert [row[0] for row in result.rows] == [DOG]


def test_a_query_refuses_when_no_graph_builder_is_installed() -> None:
    front_end.install(None)

    with pytest.raises(RuntimeError, match=NO_GRAPHS):
        query.run(_taxonomy(), "SELECT * WHERE { ?s ?p ?o }")
