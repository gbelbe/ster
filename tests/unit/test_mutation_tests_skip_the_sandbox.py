"""Which tests answer their queries in-process instead of starting the SPARQL sandbox process.

A mutation campaign re-runs the marked tests once per mutant, so the ~0.3 s a sandbox process costs per
query is paid thousands of times. The saving is only safe where the sandbox is not what the test is about.
"""

from __future__ import annotations

import pytest

from ster.sparql_query import _sandbox
from tests.conftest import skips_the_sandbox

SANDBOX_MODULE = "tests.unit.test_sparql_run"
OTHER_MODULE = "tests.unit.test_mcp_context"


def test_a_mutation_marked_test_skips_the_sandbox() -> None:
    assert skips_the_sandbox(True, OTHER_MODULE) is True


def test_an_unmarked_test_keeps_the_real_sandbox() -> None:
    assert skips_the_sandbox(False, OTHER_MODULE) is False


def test_the_sandbox_tests_keep_the_real_sandbox_even_when_marked() -> None:
    assert skips_the_sandbox(True, SANDBOX_MODULE) is False


def test_this_unmarked_test_sees_the_real_sandbox_entry_point() -> None:
    assert _sandbox.run_with_timeout.__name__ == "run_with_timeout"


@pytest.mark.parametrize("marked", [True, False])
def test_a_module_that_only_ends_like_the_sandbox_tests_is_not_one_of_them(marked: bool) -> None:
    assert skips_the_sandbox(marked, "tests.unit.test_sparql_run_extras") is marked
