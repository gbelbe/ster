"""Mutation-marked tests answer SPARQL in-process, not in a sandbox process."""

from __future__ import annotations

import pytest


# Mutation campaigns re-run the same tests once per mutant, and every run_sparql there started a fresh
# sandbox process (~0.3 s). The sandbox is a deadline guard around the same oxigraph query, and
# run_query_on_taxonomy already answers in-process when it cannot start one, so the mutation-marked tests
# take that path. The sandbox itself keeps its real process in the modules marked real_sandbox and in the
# unmarked tests.
def skips_the_sandbox(has_mutation_marker: bool, about_the_sandbox: bool) -> bool:
    """Whether a test answers its queries in-process: it is mutation-marked and not about the sandbox."""
    return has_mutation_marker and not about_the_sandbox


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _mutation_tests_run_the_query_in_process(request, monkeypatch):
    marked = request.node.get_closest_marker("mutation") is not None
    if not skips_the_sandbox(marked, "real_sandbox" in request.keywords):
        return
    from ster.sparql_query import _sandbox

    def no_sandbox(_store, text, timeout):
        raise OSError("the sandbox is not started for mutation-marked tests")

    monkeypatch.setattr(_sandbox, "run_with_timeout", no_sandbox)
