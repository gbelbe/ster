"""Unit tests for ster.store._comments: the comments of a Turtle file survive a save."""

from __future__ import annotations

import pytest
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import RDFS

from ster.store import _comments as c

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

EX = "http://e.org/"
HEAD = f"@prefix ex: <{EX}> .\n@prefix rdfs: <{RDFS}> .\n"


def graph_of(text: str) -> Graph:
    return Graph().parse(data=text, format="turtle")


def carried(old: str, new: str) -> str:
    return c.carry_comments(old, new, graph_of(new))


@pytest.mark.parametrize(
    "text",
    [
        "",
        "# only a note\n",
        HEAD + '\n# a\nex:A a ex:T ; rdfs:label "x # not a comment" . # t\n\n# end\n',
        HEAD + 'ex:A rdfs:label """multi\n# line. """ .\nex:B ex:p <http://e.org/#frag> .\n',
        "PREFIX ex: <http://e.org/>\nBASE <http://e.org/>\nex:A ex:p [ ex:q 1.5 ] .",
        "ex:A ex:p ( 1 2 ) ; ex:q ex:b.c . ex:D ex:p 1 .",
    ],
)
def test_split_gives_the_text_back(text: str) -> None:
    units, tail = c.split(text)
    assert "".join(u.text for u in units) + tail == text


def test_split_separates_directives_statements_and_comments() -> None:
    units, tail = c.split(HEAD + "\n# note\nex:A a ex:T . # t\n# end\n")
    assert [u.is_directive for u in units] == [True, True, False]
    assert units[2].lead == "\n\n# note\n"
    assert units[2].body == "ex:A a ex:T ."
    assert units[2].trail == " # t"
    assert tail == "\n# end\n"


def test_a_full_stop_inside_a_name_or_number_does_not_end_a_statement() -> None:
    units, _ = c.split('ex:A ex:p ex:b.c , 1.5 , "x. y" .\nex:B ex:p 2 .\n')
    assert [u.body for u in units] == ['ex:A ex:p ex:b.c , 1.5 , "x. y" .', "ex:B ex:p 2 ."]


def test_sparql_style_directives_end_after_their_iri() -> None:
    units, _ = c.split("PREFIX ex: <http://e.org/>\nex:A ex:p 1 .\n")
    assert [(u.body, u.is_directive) for u in units] == [
        ("PREFIX ex: <http://e.org/>", True),
        ("ex:A ex:p 1 .", False),
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [("ex:A ex:p 1 .", False), ("# n\nex:A ex:p 1 .", True), ('ex:A ex:p "#x" , <a#b> .', False)],
)
def test_has_comments_ignores_hashes_in_strings_and_iris(text: str, expected: bool) -> None:
    assert c.has_comments(text) is expected


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("ex:A ex:p 1 .", EX + "A"),
        ("<http://o.org/x> ex:p 1 .", "http://o.org/x"),
        ("<rel> ex:p 1 .", "http://base.org/rel"),
        ("ex:a\\.b ex:p 1 .", EX + "a.b"),
        ("[ ex:p 1 ] ex:q 2 .", None),
        ("_:b ex:p 1 .", None),
        ("nope:A ex:p 1 .", None),
    ],
)
def test_subject_of_a_statement(body: str, expected: str | None) -> None:
    unit = c.Unit("", body, "", False)
    assert c._subject(unit, {"ex": EX}, "http://base.org/") == expected


def test_unchanged_text_is_returned_as_written() -> None:
    old = HEAD + "\n# a\nex:A a ex:T . # t\n\nex:B a ex:T .\n# end\n"
    new = graph_of(old).serialize(format="turtle")
    assert carried(old, new) == old


def test_a_changed_statement_keeps_the_comments_above_it_and_loses_the_one_after_it() -> None:
    old = HEAD + '\n# about A\nex:A rdfs:label "a" . # old\n\n# about B\nex:B a ex:T .\n'
    new = HEAD + '\nex:A rdfs:label "z" .\n\nex:B a ex:T .\n'
    assert (
        carried(old, new)
        == HEAD + '\n# about A\nex:A rdfs:label "z" .\n\n# about B\nex:B a ex:T .\n'
    )


def test_a_removed_statement_takes_its_comments_with_it() -> None:
    old = HEAD + "\n# about A\nex:A a ex:T .\n\n# about B\nex:B a ex:T .\n# end\n"
    new = HEAD + "\nex:B a ex:T .\n"
    assert carried(old, new) == HEAD[:-1] + "\n\n# about B\nex:B a ex:T .\n# end\n"


def test_a_new_statement_goes_after_the_old_ones_and_before_the_closing_comments() -> None:
    old = HEAD + "# a\nex:A a ex:T .\n# end\n"
    new = HEAD + "\nex:A a ex:T .\n\nex:N a ex:T .\n"
    assert carried(old, new) == HEAD + "# a\nex:A a ex:T .\n\nex:N a ex:T .\n# end\n"


def test_a_prefix_only_the_new_text_has_is_declared_after_the_old_ones() -> None:
    old = HEAD + "# a\nex:A a ex:T .\n"
    new = HEAD + "@prefix zz: <http://z.org/> .\n\nex:A a ex:T ;\n    zz:p 1 .\n"
    assert (
        carried(old, new)
        == HEAD[:-1] + "\n@prefix zz: <http://z.org/> .\n# a\nex:A a ex:T ;\n    zz:p 1 .\n"
    )


def test_a_prefix_that_means_another_namespace_gives_up_on_the_comments() -> None:
    old = HEAD + "# a\nex:A a ex:T .\n"
    new = "@prefix ex: <http://other.org/> .\n\nex:A a ex:T .\n"
    assert carried(old, new) == new


def test_text_without_comments_is_returned_as_the_new_text() -> None:
    old = HEAD + "ex:A a ex:T .\n"
    new = HEAD + '\nex:A a ex:T ;\n    rdfs:label "x" .\n'
    assert carried(old, new) == new


def test_an_unreadable_old_file_gives_up_on_the_comments() -> None:
    old = "# note\nex:A a ex:T ."  # ex: is not declared
    new = HEAD + "\nex:A a ex:T .\n"
    assert carried(old, new) == new


def test_a_blank_node_value_is_compared_by_shape() -> None:
    old = HEAD + "# a\nex:A ex:p [ ex:q 1 ] .\n"
    new = graph_of(HEAD + "ex:A ex:p [ ex:q 1 ] .\n").serialize(format="turtle")
    assert carried(old, new) == old
    changed = graph_of(HEAD + "ex:A ex:p [ ex:q 2 ] .\n").serialize(format="turtle")
    assert "# a\nex:A" in carried(old, changed)
    assert "ex:q 2" in carried(old, changed)


def test_the_closure_of_a_subject_follows_blank_nodes() -> None:
    graph = graph_of(HEAD + "ex:A ex:p [ ex:q [ ex:r 1 ] ] .")
    assert len(c._closure(graph, URIRef(EX + "A"))) == 3  # noqa: PLR2004


def test_two_statements_about_one_subject_become_one_when_it_changes() -> None:
    old = HEAD + '# 1\nex:A a ex:T .\n# 2\nex:A rdfs:label "a" .\n'
    graph = Graph().parse(data=old, format="turtle")
    graph.add((URIRef(EX + "A"), RDFS.comment, Literal("c")))
    out = c.carry_comments(old, graph.serialize(format="turtle"), graph)
    assert out.count("ex:A") == 1
    assert "# 1\nex:A" in out
    assert "# 2" not in out
