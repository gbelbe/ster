"""choose_target, one rule at a time, with exact answers so a changed rule is noticed."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.edit_target import (
    ADD_UNDER,
    CREATE,
    EDIT,
    Ask,
    Choice,
    FileFacts,
    Intent,
    Refuse,
    choose_target,
)

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

A, B, C = Path("/p/a.ttl"), Path("/p/b.ttl"), Path("/p/c.ttl")
NOBODY = {}.get


def _facts(
    path: Path, *, writable: bool = True, namespaces: tuple[str, ...] = (), **counts: int
) -> FileFacts:
    return FileFacts(path, writable, namespaces, counts)


def _new(uri: str = "https://x/#T", kind: str = "class") -> Intent:
    return Intent(CREATE, new_uri=uri, entity_kind=kind)


# ── existing entities follow their file ──────────────────────────────────────


@pytest.mark.parametrize("kind", [EDIT, ADD_UNDER])
def test_an_existing_entity_is_edited_where_it_is_defined(kind: str) -> None:
    owners = {"u": B}

    assert choose_target(Intent(kind, subject="u"), [_facts(A), _facts(B)], owners.get) == Choice(B)


def test_the_owner_wins_over_the_last_edited_file() -> None:
    owners = {"u": B}

    assert choose_target(
        Intent(EDIT, subject="u"), [_facts(A), _facts(B)], owners.get, last_edited=A
    ) == Choice(B)


def test_a_read_only_owner_refuses_and_names_the_file() -> None:
    owners = {"u": B}

    decision = choose_target(
        Intent(EDIT, subject="u"), [_facts(A), _facts(B, writable=False)], owners.get
    )

    assert decision == Refuse("b.ttl is read-only, and it defines this.")


def test_an_owner_that_is_not_among_the_files_is_still_the_answer() -> None:
    owners = {"u": C}

    assert choose_target(Intent(EDIT, subject="u"), [_facts(A)], owners.get) == Choice(C)


def test_an_entity_nobody_defines_goes_to_the_first_writable_file() -> None:
    files = [_facts(A, writable=False), _facts(B), _facts(C)]

    assert choose_target(Intent(EDIT, subject="u"), files, NOBODY) == Choice(B)


def test_an_entity_nobody_defines_with_no_writable_file_is_refused() -> None:
    assert choose_target(Intent(EDIT, subject="u"), [_facts(A, writable=False)], NOBODY) == Refuse(
        "No open file can be written."
    )


# ── new entities go where they fit ───────────────────────────────────────────


def test_no_writable_file_refuses_a_new_entity() -> None:
    assert choose_target(_new(), [_facts(A, writable=False)], NOBODY) == Refuse(
        "No open file can be written."
    )


def test_a_single_writable_file_takes_a_new_entity_without_looking() -> None:
    files = [_facts(A, writable=False, namespaces=("https://x/",)), _facts(B)]

    assert choose_target(_new(), files, NOBODY) == Choice(B)


def test_the_namespace_of_the_new_uri_picks_the_file() -> None:
    files = [_facts(A, namespaces=("https://a/",)), _facts(B, namespaces=("https://x/",))]

    assert choose_target(_new("https://x/#T"), files, NOBODY) == Choice(B)


def test_a_uri_must_start_with_the_namespace_not_merely_contain_it() -> None:
    files = [_facts(A, namespaces=("x/",), **{"class": 3}), _facts(B, **{"class": 1})]

    assert choose_target(_new("https://x/#T"), files, NOBODY) == Choice(
        A
    )  # no match: falls to the counts


def test_the_longest_matching_namespace_wins() -> None:
    files = [_facts(A, namespaces=("https://x/",)), _facts(B, namespaces=("https://x/sub#",))]

    assert choose_target(_new("https://x/sub#T"), files, NOBODY) == Choice(B)


def test_a_file_with_two_namespaces_scores_by_the_longer_one_that_matches() -> None:
    files = [
        _facts(A, namespaces=("https://x/", "https://x/sub#")),
        _facts(B, namespaces=("https://x/su",)),
    ]

    assert choose_target(_new("https://x/sub#T"), files, NOBODY) == Choice(A)


def test_without_a_namespace_match_the_file_holding_most_of_the_kind_wins() -> None:
    files = [_facts(A, **{"property": 1}), _facts(B, **{"property": 5})]

    assert choose_target(_new(kind="property"), files, NOBODY) == Choice(B)


def test_the_counts_are_of_the_kind_being_created() -> None:
    files = [_facts(A, **{"class": 9, "property": 1}), _facts(B, **{"class": 1, "property": 2})]

    assert choose_target(_new(kind="property"), files, NOBODY) == Choice(B)


def test_a_namespace_match_beats_a_bigger_file() -> None:
    files = [_facts(A, namespaces=("https://x/",), **{"class": 1}), _facts(B, **{"class": 50})]

    assert choose_target(_new("https://x/#T"), files, NOBODY) == Choice(A)


def test_a_namespace_tie_goes_to_the_file_edited_last() -> None:
    files = [_facts(A, namespaces=("https://x/",)), _facts(B, namespaces=("https://x/",))]

    assert choose_target(_new("https://x/#T"), files, NOBODY, last_edited=B) == Choice(B)


def test_a_namespace_tie_offers_the_tied_files_when_the_last_edited_is_not_one() -> None:
    files = [
        _facts(A, namespaces=("https://x/",)),
        _facts(B, namespaces=("https://x/",)),
        _facts(C),
    ]

    assert choose_target(_new("https://x/#T"), files, NOBODY, last_edited=C) == Ask((A, B))


def test_a_count_tie_goes_to_the_file_edited_last() -> None:
    files = [_facts(A, **{"class": 2}), _facts(B, **{"class": 2})]

    assert choose_target(_new(), files, NOBODY, last_edited=A) == Choice(A)


def test_nothing_to_go_on_offers_every_writable_file() -> None:
    files = [_facts(A), _facts(B, writable=False), _facts(C)]

    assert choose_target(_new(), files, NOBODY) == Ask((A, C))


def test_nothing_to_go_on_goes_to_the_file_edited_last() -> None:
    assert choose_target(_new(), [_facts(A), _facts(B)], NOBODY, last_edited=B) == Choice(B)


def test_a_read_only_file_is_not_offered_even_when_it_was_edited_last() -> None:
    files = [_facts(A), _facts(B), _facts(C, writable=False)]

    assert choose_target(_new(), files, NOBODY, last_edited=C) == Ask((A, B))
