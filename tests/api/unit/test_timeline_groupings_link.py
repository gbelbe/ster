"""An agent can open the timeline already grouped, and can ask what it could group by.

The link carries `group`, `lane` and `fold` the way it already carries `after` and
`before`; the answer to a first call lists the groupings that exist for *its* entities
(`view_groupings`), so a second call names one instead of guessing at predicates.
"""

from __future__ import annotations

import textwrap
from urllib.parse import parse_qs, urlparse

from ster import store
from ster.mcp_server import TOOLS
from ster.view_payload import payload_with_view

BASE = "http://127.0.0.1:9123"
PRODUCT = "https://example.org/rm#product"
QUERY = "SELECT ?s WHERE { ?s <https://example.org/rm#due> ?d }"
_TTL = textwrap.dedent(
    """\
    @prefix ex: <https://example.org/rm#> .
    @prefix owl: <http://www.w3.org/2002/07/owl#> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
    ex:Story a owl:Class ; rdfs:label "Story" .
    ex:Checkout rdfs:label "Checkout" . ex:Search rdfs:label "Search" .
    ex:s1 a ex:Story ; ex:product ex:Checkout ; ex:status "open" ; ex:due "2026-03-01"^^xsd:date .
    ex:s2 a ex:Story ; ex:product ex:Search ; ex:status "done" ; ex:due "2026-08-01"^^xsd:date .
    """
)


def _tax(tmp_path):
    path = tmp_path / "roadmap.ttl"
    path.write_text(_TTL, encoding="utf-8")
    return store.load(path)


def _params(payload) -> dict[str, list[str]]:
    return parse_qs(urlparse(payload["view_url"]).query)


def test_the_link_carries_the_grouping_the_agent_asked_for(tmp_path):
    payload = payload_with_view(
        _tax(tmp_path),
        QUERY,
        "timeline",
        BASE,
        group="link:" + PRODUCT,
        lane="when:quarter",
        fold="all",
    )

    params = _params(payload)
    assert params["group"] == ["link:" + PRODUCT]
    assert params["lane"] == ["when:quarter"]
    assert params["fold"] == ["all"]
    assert "view_warning" not in payload


def test_a_link_with_no_grouping_stays_as_it_was(tmp_path):
    params = _params(payload_with_view(_tax(tmp_path), QUERY, "timeline", BASE))

    assert not {"group", "lane", "fold"} & set(params)


def test_the_answer_lists_what_this_result_could_be_grouped_by(tmp_path):
    payload = payload_with_view(_tax(tmp_path), QUERY, "timeline", BASE)

    offered = {g["by"]: g for g in payload["view_groupings"]}
    assert offered["link:" + PRODUCT]["label"] == "product"
    assert offered["value:https://example.org/rm#status"]["targets"] == 2
    assert "when:quarter" in offered


def test_a_misspelled_grouping_is_dropped_with_the_reason_and_the_link_still_works(tmp_path):
    payload = payload_with_view(
        _tax(tmp_path), QUERY, "timeline", BASE, group="by product", lane="class"
    )

    params = _params(payload)
    assert "group" not in params
    assert params["lane"] == ["class"]
    assert "group='by product'" in payload["view_warning"]
    assert "view_groupings" in payload["view_warning"]
    assert payload["view_url"] and payload["rows"]  # the query was not lost for a nicety


def test_grouping_options_never_change_a_non_timeline_view(tmp_path):
    payload = payload_with_view(_tax(tmp_path), QUERY, "map", BASE, group="class")

    assert "group=" not in (payload["view_url"] or "")
    assert "view_groupings" not in payload


def test_the_tool_that_returns_a_timeline_link_declares_the_options():
    for name in ("open_view",):
        tool = next(t for t in TOOLS if t["name"] == name)
        properties = tool["inputSchema"]["properties"]
        assert {"group", "lane", "fold"} <= set(properties), name
        assert "view_groupings" in properties["group"]["description"]
