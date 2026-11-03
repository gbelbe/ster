"""Which tests answer their queries in-process instead of starting the SPARQL sandbox process.

A mutation campaign re-runs the marked tests once per mutant, so the ~0.3 s a sandbox process costs per
query is paid thousands of times. The saving is only safe where the sandbox is not what the test is about.
"""

from __future__ import annotations

from ster.sparql_query import _sandbox
from tests.support.marks import module_marks
from tests.support.query_sandbox import skips_the_sandbox


def test_a_mutation_marked_test_skips_the_sandbox() -> None:
    assert skips_the_sandbox(True, False) is True


def test_an_unmarked_test_keeps_the_real_sandbox() -> None:
    assert skips_the_sandbox(False, False) is False


def test_the_sandbox_tests_keep_the_real_sandbox_even_when_marked() -> None:
    assert skips_the_sandbox(True, True) is False


def test_this_unmarked_test_sees_the_real_sandbox_entry_point() -> None:
    assert _sandbox.run_with_timeout.__name__ == "run_with_timeout"


def test_the_sandbox_tests_carry_the_real_sandbox_marker() -> None:
    assert "real_sandbox" in module_marks("test_sparql_run.py")
