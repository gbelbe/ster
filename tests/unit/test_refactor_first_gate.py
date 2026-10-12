"""Unit tests for the Refactor First rules (scripts/check_refactor_first.py): what a Tidy-Exempt waives, and what it does not."""

from __future__ import annotations

from collections import Counter

from scripts.check_refactor_first import check_files

DEAD, MAGIC = "CG002", "CG009"
PAIR = [("m.py", "m.py")]


def found(**per_file: dict[str, int]) -> dict[str, Counter[str]]:
    return {name.replace("_py", ".py"): Counter(c) for name, c in per_file.items() if c}


def test_a_new_file_with_a_finding_fails_even_when_exempt() -> None:
    assert check_files(PAIR, {}, found(m_py={DEAD: 1}), exempt=True)


def test_a_new_clean_file_passes() -> None:
    assert check_files(PAIR, {}, {}, exempt=False) == []


def test_a_heuristic_that_rises_in_an_old_file_fails_even_when_exempt() -> None:
    before, after = found(m_py={DEAD: 2}), found(m_py={DEAD: 3})
    assert check_files(PAIR, before, after, exempt=True)


def test_a_new_kind_of_finding_fails_even_if_the_total_went_down() -> None:
    before, after = found(m_py={DEAD: 3}), found(m_py={DEAD: 1, MAGIC: 1})
    assert check_files(PAIR, before, after, exempt=True)


def test_a_total_that_does_not_go_down_fails_without_an_exemption() -> None:
    same = found(m_py={DEAD: 2})
    assert check_files(PAIR, same, same, exempt=False)


def test_a_total_that_does_not_go_down_passes_with_an_exemption() -> None:
    same = found(m_py={DEAD: 2})
    assert check_files(PAIR, same, same, exempt=True) == []


def test_a_total_that_goes_down_passes() -> None:
    before, after = found(m_py={DEAD: 2, MAGIC: 1}), found(m_py={DEAD: 1})
    assert check_files(PAIR, before, after, exempt=False) == []


def test_a_renamed_file_is_compared_with_its_old_self() -> None:
    before, after = found(old_py={DEAD: 1}), found(new_py={DEAD: 1})
    assert check_files([("old.py", "new.py")], before, after, exempt=True) == []
