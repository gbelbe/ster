"""Which other file defines an entity: the one question the screens and the API ask of the ownership tables."""

from __future__ import annotations

from pathlib import Path

from ster.model import Taxonomy

PARTS = Path("/work/parts.ttl")
ENTITY, OWN = "https://example.org/Gear", "https://example.org/Own"


def _taxonomy() -> Taxonomy:
    taxonomy = Taxonomy()
    taxonomy.context_source[ENTITY] = PARTS
    return taxonomy


def test_an_entity_a_context_file_defines_names_that_file() -> None:
    assert _taxonomy().context_file_of(ENTITY) == PARTS


def test_an_entity_the_editable_file_defines_names_no_other_file() -> None:
    assert _taxonomy().context_file_of(OWN) is None


def test_every_entity_a_context_file_defines_is_listed_with_its_file() -> None:
    assert _taxonomy().context_owners() == {ENTITY: PARTS}


def test_the_listed_owners_are_a_copy_that_cannot_change_the_model() -> None:
    taxonomy = _taxonomy()

    taxonomy.context_owners()[OWN] = PARTS

    assert taxonomy.context_file_of(OWN) is None


def test_an_entity_can_be_moved_to_another_file() -> None:
    taxonomy = _taxonomy()

    taxonomy.move_to_context_file(OWN, PARTS)

    assert taxonomy.context_file_of(OWN) == PARTS


def test_a_context_file_is_locked_until_it_is_unlocked() -> None:
    taxonomy = _taxonomy()
    assert taxonomy.is_unlocked(PARTS) is False
    assert taxonomy.is_locked(ENTITY) is True

    taxonomy.set_unlocked([PARTS])

    assert taxonomy.is_unlocked(PARTS) is True
    assert taxonomy.is_locked(ENTITY) is False


def test_setting_the_unlocked_files_replaces_the_earlier_choice() -> None:
    taxonomy = _taxonomy()
    other = Path("/work/places.ttl")
    taxonomy.set_unlocked([PARTS])

    taxonomy.set_unlocked([other])

    assert (taxonomy.is_unlocked(PARTS), taxonomy.is_unlocked(other)) == (False, True)
