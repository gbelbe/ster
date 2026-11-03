"""What a graph held here tells of its vocabulary: all of it, without an envelope, and no declared names to compare."""

from ster import mcp_context
from ster.knowledge import knowledge_of
from ster.model import Taxonomy


def test_a_graph_held_here_gives_its_bare_vocabulary_whole():
    taxonomy = Taxonomy()

    assert knowledge_of(taxonomy).bare_vocabulary() == mcp_context.vocabulary(taxonomy)


def test_a_graph_held_here_declares_no_names_of_its_own():
    assert knowledge_of(Taxonomy()).declared_names() is None
