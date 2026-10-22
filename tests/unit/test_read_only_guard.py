"""The guard that refuses a SPARQL update before anything parses it: what it ignores, and what it cannot be fooled by."""

from __future__ import annotations

import pytest

from ster import mcp_context as mc

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

QUERY = "query"


@pytest.mark.parametrize(
    QUERY,
    [
        "SELECT * WHERE { ?s ?p ?o } # DELETE everything",
        "SELECT * WHERE { ?s ?p ?o }\n# INSERT DATA {}\n",
        'SELECT * WHERE { ?s ?p "please DELETE this" }',
        "SELECT * WHERE { ?s ?p 'CLEAR the cache' }",
        "SELECT * WHERE { ?s <http://example.org/insert> ?o }",
        "SELECT * WHERE { ?s <http://example.org/DROP> <http://example.org/create> }",
    ],
)
def test_a_keyword_in_a_comment_a_string_or_a_uri_is_not_a_write(query):
    assert mc.is_read_only_sparql(query) is True


@pytest.mark.parametrize(
    QUERY,
    [
        "DELETE WHERE { ?s ?p ?o }",
        "insert data { <a:a> <a:b> <a:c> }",
        "SELECT * WHERE { ?s ?p ?o } ; CLEAR ALL",
        "DROP GRAPH <http://example.org/g>",
    ],
)
def test_an_update_form_is_a_write_whatever_its_case(query):
    assert mc.is_read_only_sparql(query) is False


@pytest.mark.parametrize(
    QUERY,
    [
        "DELETE# a comment\nWHERE { ?s ?p ?o }",
        'DELETE"a string"WHERE { ?s ?p ?o }',
        "DELETE<http://example.org/g>WHERE { ?s ?p ?o }",
        "INSERT'x'DATA { <a:a> <a:b> <a:c> }",
    ],
)
def test_what_is_dropped_leaves_a_space_so_it_cannot_glue_a_keyword_to_what_follows(query):
    assert mc.is_read_only_sparql(query) is False


def test_a_keyword_inside_a_longer_word_is_not_a_write():
    assert mc.is_read_only_sparql("SELECT ?created ?clearance WHERE { ?s ?p ?created }") is True
