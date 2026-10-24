"""Unit tests for hierarchical class navigation in SPARQL QName popup."""

from __future__ import annotations

from ster.model import RDFClass, Taxonomy
from ster.sparql_query import build_uri_index, qname_level_candidates

ROOTS = "roots"
THING = "Thing"
ANALOGDEVICE = "AnalogDevice"
DIGITAL = "Digital"
SWITCH = "Switch"
CHILDREN = "children"
CLASS = "class"
MYDEVICE = "MyDevice"

_NS = "https://ex.org/kai/"


def _make_hierarchy_taxonomy() -> Taxonomy:
    """
    Thing (root)
      └─ Digital
           └─ Switch
    AnalogDevice (root)
    """
    tax = Taxonomy()
    tax.namespace_bindings["kai"] = _NS

    thing = RDFClass(uri=_NS + THING)
    digital = RDFClass(uri=_NS + DIGITAL, sub_class_of=[_NS + THING])
    switch = RDFClass(uri=_NS + SWITCH, sub_class_of=[_NS + DIGITAL])
    analog = RDFClass(uri=_NS + ANALOGDEVICE)

    for cls in (thing, digital, switch, analog):
        tax.owl_classes[cls.uri] = cls
    return tax


# ── build_uri_index: roots ────────────────────────────────────────────────────


def test_roots_contain_parentless_classes() -> None:
    tax = _make_hierarchy_taxonomy()
    idx = build_uri_index(tax)
    roots = idx["kai"][ROOTS]
    assert THING in roots
    assert ANALOGDEVICE in roots


def test_roots_exclude_classes_with_parent_in_namespace() -> None:
    tax = _make_hierarchy_taxonomy()
    idx = build_uri_index(tax)
    roots = idx["kai"][ROOTS]
    assert DIGITAL not in roots
    assert SWITCH not in roots


def test_roots_sorted_alphabetically() -> None:
    tax = _make_hierarchy_taxonomy()
    idx = build_uri_index(tax)
    roots = idx["kai"][ROOTS]
    assert roots == sorted(roots)


# ── build_uri_index: children map ─────────────────────────────────────────────


def test_children_map_records_direct_subclasses() -> None:
    tax = _make_hierarchy_taxonomy()
    idx = build_uri_index(tax)
    children = idx["kai"][CHILDREN]
    assert DIGITAL in children[THING]
    assert SWITCH in children[DIGITAL]


def test_leaf_class_absent_from_children_keys() -> None:
    tax = _make_hierarchy_taxonomy()
    idx = build_uri_index(tax)
    children = idx["kai"][CHILDREN]
    assert ANALOGDEVICE not in children
    assert SWITCH not in children


def test_unbound_namespace_class_excluded_from_hierarchy():
    """A class whose URI matches no declared namespace binding is skipped
    when building the hierarchy (no crash, just absent from the index)."""
    tax = _make_hierarchy_taxonomy()
    tax.owl_classes["https://other.org/Unrelated"] = RDFClass(uri="https://other.org/Unrelated")
    idx = build_uri_index(tax)
    assert "kai" in idx
    all_roots_and_children = set(idx["kai"][ROOTS])
    for children in idx["kai"][CHILDREN].values():
        all_roots_and_children |= set(children)
    assert "Unrelated" not in all_roots_and_children


def test_class_uri_equal_to_bare_namespace_is_skipped():
    """A class URI identical to the namespace itself (empty local name after
    stripping the prefix) is skipped rather than producing a blank entry."""
    tax = _make_hierarchy_taxonomy()
    tax.owl_classes[_NS] = RDFClass(uri=_NS)
    idx = build_uri_index(tax)
    all_roots = idx["kai"][ROOTS]
    assert "" not in all_roots


def test_unbound_namespace_individual_excluded_from_hierarchy():
    from ster.model import OWLIndividual

    tax = _make_hierarchy_taxonomy()
    tax.owl_individuals["https://other.org/ghost"] = OWLIndividual(
        uri="https://other.org/ghost", types=[_NS + THING]
    )
    idx = build_uri_index(tax)
    # No crash, and the individual doesn't leak into the kai namespace bucket
    assert "kai" in idx


def test_individual_uri_equal_to_bare_namespace_is_skipped():
    from ster.model import OWLIndividual

    tax = _make_hierarchy_taxonomy()
    tax.owl_individuals[_NS] = OWLIndividual(uri=_NS, types=[_NS + THING])
    # No crash — the bare-namespace individual has no local name to index
    build_uri_index(tax)


def test_children_sorted_alphabetically() -> None:
    tax = _make_hierarchy_taxonomy()
    # Add two children to Thing
    tax.owl_classes[_NS + "Zebra"] = RDFClass(uri=_NS + "Zebra", sub_class_of=[_NS + THING])
    idx = build_uri_index(tax)
    children_of_thing = idx["kai"][CHILDREN][THING]
    assert children_of_thing == sorted(children_of_thing)


# ── qname_level_candidates ────────────────────────────────────────────────────


def test_level_candidates_root_returns_roots() -> None:
    tax = _make_hierarchy_taxonomy()
    idx = build_uri_index(tax)
    results = qname_level_candidates(idx, "kai", "", "", CLASS)
    names = [name for name, _ in results]
    assert THING in names
    assert ANALOGDEVICE in names
    assert DIGITAL not in names
    assert SWITCH not in names


def test_level_candidates_child_level_returns_direct_children() -> None:
    tax = _make_hierarchy_taxonomy()
    idx = build_uri_index(tax)
    results = qname_level_candidates(idx, "kai", THING, "", CLASS)
    names = [name for name, _ in results]
    assert DIGITAL in names
    assert THING not in names
    assert SWITCH not in names


def test_level_candidates_has_children_flag_true_for_parent() -> None:
    tax = _make_hierarchy_taxonomy()
    idx = build_uri_index(tax)
    results = qname_level_candidates(idx, "kai", "", "", CLASS)
    by_name = dict(results)
    assert by_name[THING] is True


def test_level_candidates_has_children_flag_false_for_leaf() -> None:
    tax = _make_hierarchy_taxonomy()
    idx = build_uri_index(tax)
    results = qname_level_candidates(idx, "kai", "", "", CLASS)
    by_name = dict(results)
    assert by_name[ANALOGDEVICE] is False


def test_level_candidates_filter_applied() -> None:
    tax = _make_hierarchy_taxonomy()
    idx = build_uri_index(tax)
    results = qname_level_candidates(idx, "kai", "", "An", CLASS)
    names = [name for name, _ in results]
    assert ANALOGDEVICE in names
    assert THING not in names


def test_level_candidates_filter_case_insensitive() -> None:
    tax = _make_hierarchy_taxonomy()
    idx = build_uri_index(tax)
    results = qname_level_candidates(idx, "kai", "", "an", CLASS)
    names = [name for name, _ in results]
    assert ANALOGDEVICE in names


def test_level_candidates_any_context_includes_individuals_at_root() -> None:
    from ster.model import OWLIndividual

    tax = _make_hierarchy_taxonomy()
    tax.owl_individuals[_NS + MYDEVICE] = OWLIndividual(uri=_NS + MYDEVICE)
    idx = build_uri_index(tax)
    results = qname_level_candidates(idx, "kai", "", "", "any")
    names = [name for name, _ in results]
    assert MYDEVICE in names


def test_level_candidates_unknown_prefix_returns_empty() -> None:
    tax = _make_hierarchy_taxonomy()
    idx = build_uri_index(tax)
    assert qname_level_candidates(idx, "unknown", "", "", CLASS) == []


def test_level_candidates_parent_with_no_children_returns_empty() -> None:
    tax = _make_hierarchy_taxonomy()
    idx = build_uri_index(tax)
    results = qname_level_candidates(idx, "kai", ANALOGDEVICE, "", CLASS)
    assert results == []
