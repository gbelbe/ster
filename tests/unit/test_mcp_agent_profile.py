"""What an MCP client is given: small answers, the way to ask for more, and a reminder that is not repeated.

The business layer (``sparql_payload``, REST) is unchanged by any of this; these tests hold the *profile* the MCP
adapter applies on top of it, for a model that pays for every token it reads.
"""

from __future__ import annotations

import json

import pytest
from rdflib.namespace import RDF as RDF_NAMESPACE
from rdflib.namespace import SKOS as SKOS_NAMESPACE

from ster import mcp_server as ms
from ster.model import Concept, Label, LabelType, Taxonomy

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

NS = "https://example.org/zoo#"
CONCEPTS = 30
EVERYTHING = "SELECT ?s ?p ?o WHERE { ?s ?p ?o } ORDER BY ?s ?p ?o"
RDF_TYPE = str(RDF_NAMESPACE.type)
SKOS = str(SKOS_NAMESPACE)
RDF = str(RDF_NAMESPACE)
DEFAULT_ROWS = 25
ASKED_FOR_MORE = 40
SECOND_SESSION_CAP = 2


@pytest.fixture
def zoo() -> Taxonomy:
    tax = Taxonomy()
    tax.ontology_uri = "https://example.org/zoo"
    for i in range(CONCEPTS):
        uri = f"{NS}C{i}"
        tax.concepts[uri] = Concept(
            uri=uri, labels=[Label(lang="en", value=f"C{i}", type=LabelType.PREF)]
        )
    return tax


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _fresh_reminders():
    ms._REMINDERS.clear()
    yield
    ms._REMINDERS.clear()


def _raw(zoo, tool: str, arguments: dict, meta: dict | None = None) -> str:
    params: dict = {"name": tool, "arguments": arguments}
    if meta:
        params["_meta"] = meta
    reply = ms.handle_message(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}, zoo
    )
    return reply["result"]["content"][0]["text"]


def _call(zoo, tool: str, arguments: dict | None = None, meta: dict | None = None) -> dict:
    return json.loads(_raw(zoo, tool, arguments or {}, meta))


# ── compact JSON ──────────────────────────────────────────────────────────────


def test_a_tool_result_is_compact_json_with_no_indentation():
    text = ms._text_result({"a": [1, 2], "b": {"c": "é"}})["content"][0]["text"]

    assert text == '{"a":[1,2],"b":{"c":"é"}}'


def test_a_real_answer_carries_no_newline_or_padding(zoo):
    text = _raw(zoo, "run_sparql", {"query": EVERYTHING})

    assert "\n" not in text
    assert text == json.dumps(json.loads(text), ensure_ascii=False, separators=(",", ":"))


# ── a first page of 25, and how to read on ────────────────────────────────────


def test_a_first_answer_is_a_page_of_twenty_five_rows_with_the_full_count(zoo):
    answer = _call(zoo, "run_sparql", {"query": EVERYTHING})

    assert len(answer["rows"]) == DEFAULT_ROWS
    assert answer["row_count"] > DEFAULT_ROWS
    assert answer["truncated"] is True
    assert answer["next_offset"] == DEFAULT_ROWS


def test_a_model_can_ask_for_more_rows_in_one_call(zoo):
    answer = _call(zoo, "run_sparql", {"query": EVERYTHING, "limit": ASKED_FOR_MORE})

    assert len(answer["rows"]) == ASKED_FOR_MORE


def test_a_model_reads_the_next_page_with_the_offset_it_was_given(zoo):
    first = _call(zoo, "run_sparql", {"query": EVERYTHING})
    second = _call(zoo, "run_sparql", {"query": EVERYTHING, "offset": first["next_offset"]})
    whole = _call(zoo, "run_sparql", {"query": EVERYTHING, "limit": first["row_count"]})

    assert second["offset"] == DEFAULT_ROWS
    assert len(first["rows"]) + len(second["rows"]) <= len(whole["rows"])
    assert second["rows"][0] == whole["rows"][DEFAULT_ROWS]


def test_a_small_answer_is_returned_whole_without_paging_keys(zoo):
    answer = _call(zoo, "run_sparql", {"query": "ASK { ?s ?p ?o }"})

    assert not {"truncated", "next_offset", "offset", "truncation_hint"} & answer.keys()


# ── URIs written short ────────────────────────────────────────────────────────


def test_a_known_namespace_is_written_as_a_prefixed_name_with_its_table(zoo):
    answer = _call(zoo, "run_sparql", {"query": "SELECT DISTINCT ?p WHERE { ?s ?p ?o }"})

    cells = [row[0] for row in answer["rows"]]
    assert "rdf:type" in cells
    assert RDF_TYPE not in cells
    assert answer["prefixes"]["rdf"] == RDF


def test_the_prefix_table_lists_only_what_the_rows_use(zoo):
    answer = _call(zoo, "run_sparql", {"query": "SELECT DISTINCT ?p WHERE { ?s ?p ?o }"})

    assert "owl" not in answer["prefixes"]


# ── an undeclared prefix is declared once, and says so ────────────────────────

UNDECLARED = "SELECT ?s WHERE { ?s rdf:type skos:Concept }"


def test_a_query_using_a_known_prefix_without_declaring_it_is_retried_with_it(zoo):
    answer = _call(zoo, "run_sparql", {"query": UNDECLARED})

    assert "error" not in answer
    assert answer["row_count"] == CONCEPTS
    assert answer["declared_prefixes"] == ["rdf", "skos"]


def test_a_query_with_a_prefix_nobody_knows_still_reports_the_engines_error(zoo):
    answer = _call(zoo, "run_sparql", {"query": "SELECT ?s WHERE { ?s nope:thing ?o }"})

    assert answer["error"] == "query_error"
    assert "declared_prefixes" not in answer


def test_a_query_that_declares_its_prefixes_is_not_touched(zoo):
    query = f"PREFIX skos: <{SKOS}>\nSELECT ?s WHERE {{ ?s a skos:Concept }}"

    answer = _call(zoo, "run_sparql", {"query": query})

    assert answer["row_count"] == CONCEPTS
    assert "declared_prefixes" not in answer


# ── get_vocabulary: the most used terms, and how to ask for more ──────────────


def test_the_vocabulary_lists_terms_as_name_and_count_without_their_full_uri(zoo):
    answer = _call(zoo, "get_vocabulary")

    name, count = answer["predicates"][0]
    assert isinstance(name, str)
    assert isinstance(count, int)
    assert "uri" not in json.dumps(answer["predicates"])


def test_a_model_can_ask_for_fewer_terms_and_is_told_how_many_were_left_out(zoo):
    everything = _call(zoo, "get_vocabulary", {"predicates": 1000, "types": 1000})
    answer = _call(zoo, "get_vocabulary", {"predicates": 1, "types": 1})

    assert len(answer["predicates"]) == 1
    assert answer["predicates_more"] == len(everything["predicates"]) - 1


def test_the_vocabulary_tool_advertises_how_to_ask_for_more():
    schema = next(t for t in ms.TOOLS if t["name"] == "get_vocabulary")["inputSchema"]

    assert {"predicates", "types"} <= schema["properties"].keys()


def test_the_run_sparql_tool_advertises_the_page_size_and_the_offset():
    tool = next(t for t in ms.TOOLS if t["name"] == "run_sparql")

    assert "offset" in tool["inputSchema"]["properties"]
    assert f"default {DEFAULT_ROWS}" in tool["inputSchema"]["properties"]["limit"]["description"]
    assert "next_offset" in tool["description"]


# ── the reminder about question metadata is not repeated ──────────────────────

SESSION = {"com.adeo/agent-session-id": "session-1"}
OTHER = {"com.adeo/agent-session-id": "session-2"}


def test_the_first_answer_of_a_session_carries_the_whole_reminder(zoo):
    answer = _call(zoo, "run_sparql", {"query": "ASK {}"}, SESSION)

    assert "agent_question_hint" in answer
    assert "warning" in answer


def test_later_answers_of_the_session_carry_only_a_short_flag_while_the_metadata_is_missing(zoo):
    _call(zoo, "run_sparql", {"query": "ASK {}"}, SESSION)

    answer = _call(zoo, "run_sparql", {"query": "ASK {}"}, SESSION)

    assert answer["agent_question_required"] is True
    assert answer["agent_session_question_required"] is True
    assert not {"agent_question_hint", "agent_session_question_hint", "warning"} & answer.keys()


def test_another_session_is_reminded_in_full_again(zoo):
    _call(zoo, "run_sparql", {"query": "ASK {}"}, SESSION)

    answer = _call(zoo, "run_sparql", {"query": "ASK {}"}, OTHER)

    assert "agent_question_hint" in answer


def test_a_call_that_cannot_be_tied_to_a_session_is_reminded_in_full_every_time(zoo):
    _call(zoo, "run_sparql", {"query": "ASK {}"})

    answer = _call(zoo, "run_sparql", {"query": "ASK {}"})

    assert "agent_question_hint" in answer


def test_once_the_metadata_is_given_nothing_is_flagged_at_all(zoo):
    _call(zoo, "run_sparql", {"query": "ASK {}"}, SESSION)
    given = {
        **SESSION,
        "com.adeo/agent-question": "a step",
        "com.adeo/agent-session-question": "a goal",
    }

    answer = _call(zoo, "run_sparql", {"query": "ASK {}"}, given)

    assert (
        not {"agent_question_required", "agent_session_question_required", "warning"}
        & answer.keys()
    )


def test_the_sessions_remembered_are_bounded_and_the_oldest_is_forgotten():
    reminders = ms._Reminders(capacity=SECOND_SESSION_CAP)

    assert reminders.first_time("a") is True
    assert reminders.first_time("a") is False
    reminders.first_time("b")
    reminders.first_time("c")  # pushes "a" out

    assert reminders.first_time("a") is True


def test_a_reminder_that_is_forgotten_is_sent_in_full_again(zoo, monkeypatch):
    monkeypatch.setattr(ms, "_REMINDERS", ms._Reminders(capacity=1))
    _call(zoo, "run_sparql", {"query": "ASK {}"}, SESSION)
    _call(zoo, "run_sparql", {"query": "ASK {}"}, OTHER)  # evicts session-1

    answer = _call(zoo, "run_sparql", {"query": "ASK {}"}, SESSION)

    assert "agent_question_hint" in answer


# ── the exact shapes the adapter hands over ───────────────────────────────────


def test_a_tool_result_is_one_text_block_and_says_whether_it_is_an_error():
    ok = ms._text_result({"a": 1})
    failed = ms._text_result({"a": 1}, is_error=True)

    assert ok == {"content": [{"type": "text", "text": '{"a":1}'}], "isError": False}
    assert failed["isError"] is True


def test_a_json_rpc_error_carries_its_version_id_code_and_message():
    assert ms._err(7, -32601, "no such method") == {
        "jsonrpc": "2.0",
        "id": 7,
        "error": {"code": -32601, "message": "no such method"},
    }


def test_the_prefix_table_is_the_vocabulary_namespaces_or_nothing(zoo, monkeypatch):
    assert ms._prefix_table(zoo)["rdf"] == RDF

    monkeypatch.setattr(ms.ctx, "vocabulary", lambda _tax: {"error": "no_source_file"})

    assert ms._prefix_table(zoo) == {}


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({"error": "query_error", "message": "error at 1:30: Prefix not found"}, True),
        ({"error": "query_error", "message": "Unknown namespace prefix 'x'"}, True),
        ({"error": "query_error", "message": "expected one of ["}, False),
        ({"error": "query_error"}, False),
        ({"error": "timeout", "message": "Prefix not found"}, False),
        ({"message": "Prefix not found"}, False),
    ],
)
def test_only_a_query_error_about_a_prefix_is_retried_with_declarations(payload, expected):
    assert ms._failed_on_a_prefix(payload) is expected


def test_the_run_is_handed_to_the_business_layer_with_everything_the_caller_gave(zoo, monkeypatch):
    seen: dict = {}

    def run_sparql(taxonomy, query, **options):
        seen.update(taxonomy=taxonomy, query=query, options=options)
        return {}

    monkeypatch.setattr(ms.ctx, "run_sparql", run_sparql)
    call = ms.CallContext(
        base_url="https://ster.local/",
        agent_session_id="s",
        agent_question="q",
        agent_session_question="g",
        token_usage={"total": 1},
        agent={"name": "claude"},
    )
    args = {
        "view": "timeline",
        "after": "2020",
        "before": "2021",
        "group": "kind",
        "lane": "year",
        "fold": "all",
    }

    ms._sparql(zoo, call, args, "ASK {}", ms.agent_view.Window(7, 3))

    assert seen["taxonomy"] is zoo
    assert seen["query"] == "ASK {}"
    assert seen["options"] == {
        "view": "timeline",
        "base": "https://ster.local/",
        "after": "2020",
        "before": "2021",
        "group": "kind",
        "lane": "year",
        "fold": "all",
        "limit": 7,
        "offset": 3,
        "agent_session_id": "s",
        "agent_question": "q",
        "token_usage": {"total": 1},
        "agent_session_question": "g",
        "agent": {"name": "claude"},
    }


def test_a_call_that_gives_nothing_extra_hands_over_nothing_extra(zoo, monkeypatch):
    seen: dict = {}
    monkeypatch.setattr(ms.ctx, "run_sparql", lambda _t, _q, **options: seen.update(options) or {})

    ms._sparql(zoo, ms.CallContext(), {}, "ASK {}", ms.agent_view.Window(1, 0))

    assert {key: value for key, value in seen.items() if value is not None} == {
        "limit": 1,
        "offset": 0,
    }


def test_a_session_remembered_up_to_the_capacity_is_not_forgotten_early():
    reminders = ms._Reminders(capacity=2)
    reminders.first_time("a")
    reminders.first_time("b")

    assert reminders.first_time("a") is False
    assert reminders.first_time("b") is False


# ── a view the query asked for: opened on this machine, or handed over as a link ──

VIEW_URL = "https://ster.local/map?q=x"


class Opener:
    """A browser opener that records what it was asked to open, and answers as told."""

    def __init__(self, opens: bool) -> None:
        self.opens = opens
        self.urls: list[str] = []

    def __call__(self, url: str) -> bool:
        self.urls.append(url)
        return self.opens


def _run_with_view(monkeypatch, zoo, *, call: ms.CallContext, args: dict | None = None) -> dict:
    """run_sparql whose answer carries a view_url and a stale view_hint, as a view query's does."""
    answer = {"columns": [], "rows": [], "view_url": VIEW_URL, "view_hint": "stale"}
    monkeypatch.setattr(ms, "_agent_answer", lambda _tax, _call, _args: dict(answer))
    return ms._tool_run_sparql(zoo, call, {"query": "ASK {}", **(args or {})})


def test_a_view_is_opened_on_the_callers_machine_and_the_hint_to_hand_it_over_goes(
    monkeypatch, zoo
):
    opener = Opener(opens=True)

    out = _run_with_view(monkeypatch, zoo, call=ms.CallContext(open_browser=opener))

    assert opener.urls == [VIEW_URL]
    assert out["opened"] is True
    assert "view_hint" not in out


def test_a_caller_that_asked_not_to_open_gets_the_link_and_nothing_is_opened(monkeypatch, zoo):
    opener = Opener(opens=True)

    out = _run_with_view(
        monkeypatch, zoo, call=ms.CallContext(open_browser=opener), args={"open": False}
    )

    assert opener.urls == []
    assert out["opened"] is False
    assert out["view_url"] == VIEW_URL


def test_a_caller_with_no_way_to_open_a_browser_is_told_it_was_not_opened(monkeypatch, zoo):
    out = _run_with_view(monkeypatch, zoo, call=ms.CallContext())

    assert out["opened"] is False


def test_a_browser_that_would_not_open_is_reported_as_not_opened(monkeypatch, zoo):
    opener = Opener(opens=False)

    out = _run_with_view(monkeypatch, zoo, call=ms.CallContext(open_browser=opener))

    assert opener.urls == [VIEW_URL]
    assert out["opened"] is False


def test_a_caller_that_draws_views_itself_is_told_how_when_nothing_was_opened(monkeypatch, zoo):
    out = _run_with_view(monkeypatch, zoo, call=ms.CallContext(inline_views=True))

    assert out["opened"] is False
    assert out["view_hint"] == ms.INLINE_HINT


def test_a_caller_that_does_not_draw_views_keeps_the_hint_it_was_given(monkeypatch, zoo):
    out = _run_with_view(monkeypatch, zoo, call=ms.CallContext())

    assert out["view_hint"] == "stale"


def test_an_answer_with_no_view_is_neither_opened_nor_marked(monkeypatch, zoo):
    opener = Opener(opens=True)
    monkeypatch.setattr(ms, "_agent_answer", lambda _tax, _call, _args: {"rows": []})

    out = ms._tool_run_sparql(zoo, ms.CallContext(open_browser=opener), {"query": "ASK {}"})

    assert opener.urls == []
    assert "opened" not in out
