"""The run_sparql description tells an agent every query form it can run, for a file and for an endpoint alike.

Regression: the text said "SELECT or ASK", and an agent that wanted a graph view answered that the endpoint
"only accepts SELECT and ASK" and drew nothing, though a CONSTRUCT works on both.
"""

from __future__ import annotations

import pytest

from ster import mcp_server as ms
from ster import mcp_tools

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

FORMS = ("SELECT", "ASK", "CONSTRUCT", "DESCRIBE")
STALE = "(SELECT or ASK)"


def _description(tools) -> str:
    return next(t["description"] for t in tools if t["name"] == "run_sparql")


@pytest.mark.parametrize("form", FORMS)
def test_the_file_description_names_every_query_form(form):
    assert form in _description(ms.TOOLS)


@pytest.mark.parametrize("form", FORMS)
def test_the_endpoint_description_names_every_query_form(form):
    assert form in _description(mcp_tools.for_endpoint(ms.TOOLS))


def test_neither_description_limits_the_forms_to_select_and_ask():
    assert STALE not in _description(ms.TOOLS)
    assert STALE not in _description(mcp_tools.for_endpoint(ms.TOOLS))
