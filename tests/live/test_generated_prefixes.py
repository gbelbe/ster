"""A prefix chosen by ster for a namespace nobody gave one: stable, valid, and never over a real one.

Only for the namespaces a vocabulary writes more than once; the name is ``ster_`` and the initials of the
namespace's last segment, so it says where it comes from and does not change when a reading is refreshed.
"""

from __future__ import annotations

import re

import pytest

from ster import generated_prefixes as gp

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

AO = "https://ontology.adeo.com/architecture-ontology/"
JIRA = f"{AO}jira#"
ZOO = "https://example.org/zoo#"


def _uses(namespace: str, count: int = 2) -> list[str]:
    return [f"{namespace}Thing{i}" for i in range(count)]


def test_a_namespace_with_no_prefix_gets_ster_and_the_initials_of_its_last_segment():
    assert gp.generated_prefixes(_uses(AO), {}) == {"ster_ao": AO}


def test_a_one_word_segment_is_kept_whole():
    made = gp.generated_prefixes([*_uses(JIRA), *_uses(ZOO)], {})

    assert made == {"ster_jira": JIRA, "ster_zoo": ZOO}


def test_a_namespace_used_once_gets_none():
    assert gp.generated_prefixes(_uses(AO, 1), {}) == {}


def test_a_namespace_that_already_has_a_prefix_gets_none():
    assert gp.generated_prefixes(_uses(AO), {"ao": AO}) == {}


def test_a_prefix_name_that_is_taken_gets_a_number():
    made = gp.generated_prefixes(_uses(AO), {"ster_ao": "https://other.org/"})

    assert made == {"ster_ao2": AO}


def test_two_namespaces_with_the_same_initials_are_numbered_by_use_then_by_name():
    first, second = "https://a.org/alpha-one/", "https://b.org/alpha-omega/"

    made = gp.generated_prefixes([*_uses(second, 3), *_uses(first, 2)], {})

    assert made == {"ster_ao": second, "ster_ao2": first}


def test_the_name_depends_only_on_the_namespace_regression():
    # Root cause avoided: a name taken from the order of the names would change when a reading is refreshed, and an
    # agent that wrote ster_ao: would find another meaning behind it.
    names = [*_uses(AO), *_uses(ZOO), *_uses(JIRA)]

    assert gp.generated_prefixes(names, {}) == gp.generated_prefixes(list(reversed(names)), {})


def test_only_web_addresses_are_given_a_prefix():
    assert gp.generated_prefixes(["urn:x:a", "urn:x:b", "_:b0", "_:b1"], {}) == {}


def test_a_generated_prefix_is_a_valid_sparql_prefix():
    made = gp.generated_prefixes(_uses("https://example.org/9 lives & more!/"), {})

    assert made
    assert all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", prefix) for prefix in made)


def test_the_namespace_of_a_name_is_what_comes_before_its_local_part():
    assert gp.namespace_of(f"{AO}Component") == AO
    assert gp.namespace_of(f"{JIRA}Component") == JIRA
    assert gp.namespace_of(f"{AO}data/0018d4") == f"{AO}data/"
