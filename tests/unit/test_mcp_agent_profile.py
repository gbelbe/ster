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
from ster.viz_registry import VizRegistry

VIZ = VizRegistry(())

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
    ms._SENT_PREFIXES.clear()
    yield
    ms._REMINDERS.clear()
    ms._SENT_PREFIXES.clear()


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


def test_the_vocabulary_lists_terms_as_names_without_count_or_full_uri(zoo):
    answer = _call(zoo, "get_vocabulary")

    assert all(isinstance(name, str) for name in answer["predicates"] + answer["types"])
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
        viz=VIZ,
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
        "viz": VIZ,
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

    out = _run_with_view(
        monkeypatch, zoo, call=ms.CallContext(views=ms.HttpViewOpener(open_browser=opener))
    )

    assert opener.urls == [VIEW_URL]
    assert out["opened"] is True
    assert "view_hint" not in out


def test_a_caller_that_asked_not_to_open_gets_the_link_and_nothing_is_opened(monkeypatch, zoo):
    opener = Opener(opens=True)

    out = _run_with_view(
        monkeypatch,
        zoo,
        call=ms.CallContext(views=ms.HttpViewOpener(open_browser=opener)),
        args={"open": False},
    )

    assert opener.urls == []
    assert out["opened"] is False
    assert out["view_url"] == VIEW_URL


def test_a_caller_with_no_way_to_open_a_browser_is_told_it_was_not_opened(monkeypatch, zoo):
    out = _run_with_view(monkeypatch, zoo, call=ms.CallContext())

    assert out["opened"] is False


def test_a_browser_that_would_not_open_is_reported_as_not_opened(monkeypatch, zoo):
    opener = Opener(opens=False)

    out = _run_with_view(
        monkeypatch, zoo, call=ms.CallContext(views=ms.HttpViewOpener(open_browser=opener))
    )

    assert opener.urls == [VIEW_URL]
    assert out["opened"] is False


def test_a_caller_that_draws_views_itself_is_told_how_when_nothing_was_opened(monkeypatch, zoo):
    out = _run_with_view(
        monkeypatch, zoo, call=ms.CallContext(views=ms.HttpViewOpener(inline=True))
    )

    assert out["opened"] is False
    assert out["view_hint"] == ms.INLINE_HINT


def test_a_caller_that_does_not_draw_views_keeps_the_hint_it_was_given(monkeypatch, zoo):
    out = _run_with_view(monkeypatch, zoo, call=ms.CallContext())

    assert out["view_hint"] == "stale"


def test_an_answer_with_no_view_is_neither_opened_nor_marked(monkeypatch, zoo):
    opener = Opener(opens=True)
    monkeypatch.setattr(ms, "_agent_answer", lambda _tax, _call, _args: {"rows": []})

    out = ms._tool_run_sparql(
        zoo, ms.CallContext(views=ms.HttpViewOpener(open_browser=opener)), {"query": "ASK {}"}
    )

    assert opener.urls == []
    assert "opened" not in out


# ── the prefix table is told to a session once, then only what is new ─────────

PROPERTIES_OF_CONCEPTS = "SELECT DISTINCT ?p WHERE { ?s ?p ?o }"


def test_the_second_answer_of_a_session_does_not_repeat_the_prefix_table(zoo):
    first = _call(zoo, "run_sparql", {"query": PROPERTIES_OF_CONCEPTS}, SESSION)
    second = _call(zoo, "run_sparql", {"query": PROPERTIES_OF_CONCEPTS}, SESSION)

    assert "rdf" in first["prefixes"]
    assert "prefixes" not in second
    assert "rdf:type" in [row[0] for row in second["rows"]]


def test_a_prefix_met_for_the_first_time_later_in_the_session_is_sent_alone(zoo):
    _call(zoo, "run_sparql", {"query": PROPERTIES_OF_CONCEPTS}, SESSION)  # tells rdf, skos
    third_query = "SELECT DISTINCT ?type WHERE { ?s a ?type }"

    third = _call(zoo, "run_sparql", {"query": third_query}, SESSION)

    assert set(third.get("prefixes", {})) <= {"skos", "owl"}
    assert "rdf" not in third.get("prefixes", {})


def test_a_call_that_cannot_be_tied_to_a_session_is_sent_the_table_every_time(zoo):
    _call(zoo, "run_sparql", {"query": PROPERTIES_OF_CONCEPTS})

    again = _call(zoo, "run_sparql", {"query": PROPERTIES_OF_CONCEPTS})

    assert "rdf" in again["prefixes"]


def test_another_session_is_sent_the_table_again(zoo):
    _call(zoo, "run_sparql", {"query": PROPERTIES_OF_CONCEPTS}, SESSION)

    other = _call(zoo, "run_sparql", {"query": PROPERTIES_OF_CONCEPTS}, OTHER)

    assert "rdf" in other["prefixes"]


def test_the_prefixes_a_session_was_told_are_remembered_up_to_the_capacity():
    memory = ms._SentPrefixes(capacity=SECOND_SESSION_CAP)

    assert memory.unsent("a", {"p": "n"}) == {"p": "n"}
    assert memory.unsent("a", {"p": "n"}) == {}
    memory.unsent("b", {"p": "n"})
    memory.unsent("c", {"p": "n"})  # pushes "a" out

    assert memory.unsent("a", {"p": "n"}) == {"p": "n"}


def test_a_session_still_in_the_memory_keeps_what_it_was_told_when_others_arrive():
    memory = ms._SentPrefixes(capacity=SECOND_SESSION_CAP)
    memory.unsent("a", {"p": "n"})
    memory.unsent("b", {"p": "n"})

    assert memory.unsent("a", {"p": "n"}) == {}
    assert memory.unsent("b", {"p": "n"}) == {}


def test_without_a_session_the_memory_sends_everything_and_keeps_nothing():
    memory = ms._SentPrefixes(capacity=SECOND_SESSION_CAP)

    assert memory.unsent(None, {"p": "n"}) == {"p": "n"}
    assert memory.unsent(None, {"p": "n"}) == {"p": "n"}


# ── a query that finds nothing is told which of its names the graph has never heard of ──

SKOS_PREFIX = f"PREFIX skos: <{SKOS}>\n"
MISSPELT = SKOS_PREFIX + "SELECT ?s ?l WHERE { ?s skos:prefLable ?l }"
GOOD_QUERY_NO_MATCH = (
    SKOS_PREFIX + 'SELECT ?s WHERE { ?s skos:prefLabel ?l FILTER(?l = "no such label") }'
)
SUBJECT_AND_MISSING_PREDICATE = SKOS_PREFIX + f"SELECT ?o WHERE {{ <{NS}C1> skos:broader ?o }}"


def test_a_query_with_a_misspelt_predicate_that_finds_nothing_is_told_so_and_what_was_meant(zoo):
    answer = _call(zoo, "run_sparql", {"query": MISSPELT})

    assert answer["rows"] == []
    assert answer["unknown_terms"] == [{"term": "skos:prefLable", "did_you_mean": "skos:prefLabel"}]


def test_a_query_that_finds_rows_is_not_checked(zoo):
    answer = _call(zoo, "run_sparql", {"query": "SELECT ?s ?l WHERE { ?s skos:prefLabel ?l }"})

    assert answer["rows"]
    assert "unknown_terms" not in answer


def test_a_query_whose_names_all_exist_is_not_blamed_for_finding_nothing(zoo):
    answer = _call(zoo, "run_sparql", {"query": GOOD_QUERY_NO_MATCH})

    assert answer["rows"] == []
    assert "unknown_terms" not in answer


def test_a_name_that_is_only_a_subject_is_not_reported_while_a_missing_predicate_is(zoo):
    answer = _call(zoo, "run_sparql", {"query": SUBJECT_AND_MISSING_PREDICATE})

    assert [entry["term"] for entry in answer["unknown_terms"]] == ["skos:broader"]


def test_an_ask_is_never_checked(zoo):
    answer = _call(zoo, "run_sparql", {"query": "ASK { ?s skos:prefLable ?l }"})

    assert "unknown_terms" not in answer


def test_a_query_the_engine_refused_is_not_checked(zoo):
    answer = _call(zoo, "run_sparql", {"query": "SELECT ?s WHERE {{{ skos:prefLable"})

    assert answer["error"] == "query_error"
    assert "unknown_terms" not in answer


def test_the_check_only_advises_and_leaves_the_rest_of_the_answer_as_it_was(zoo):
    answer = _call(zoo, "run_sparql", {"query": MISSPELT})

    assert answer["columns"] == ["s", "l"]
    assert answer["row_count"] == 0
    assert "error" not in answer


def test_checking_the_names_leaves_one_trace_not_one_per_name(zoo, tmp_path):
    from ster.query_trace import configure

    configure(True, str(tmp_path))
    try:
        _call(zoo, "run_sparql", {"query": MISSPELT})
    finally:
        configure(False)

    assert len(list(tmp_path.rglob("*.jsonl"))) == 1


# ── search_entities: names written short, the table told once ─────────────────

BOUND_ZOO = f"""@prefix zoo: <{NS}> .
@prefix skos: <{SKOS}> .
zoo:Dog a skos:Concept ; skos:prefLabel "Dog"@en .
zoo:Doe a skos:Concept ; skos:prefLabel "Doe"@en .
"""


@pytest.fixture
def bound_zoo(tmp_path):
    """A graph read from a file that binds the zoo prefix, so its URIs can be written short."""
    from ster import store

    path = tmp_path / "zoo.ttl"
    path.write_text(BOUND_ZOO, encoding="utf-8")
    return store.load(path)


def test_search_hits_come_with_their_uris_written_short_and_the_table(bound_zoo):
    answer = _call(bound_zoo, "search_entities", {"query": "do"})

    assert sorted(hit["uri"] for hit in answer["results"]) == ["zoo:Doe", "zoo:Dog"]
    assert answer["prefixes"] == {"zoo": NS}
    assert {hit["label"] for hit in answer["results"]} == {"Dog", "Doe"}


def test_the_table_is_not_repeated_to_a_session_that_has_it(bound_zoo):
    _call(bound_zoo, "search_entities", {"query": "do"}, SESSION)

    again = _call(bound_zoo, "search_entities", {"query": "dog"}, SESSION)

    assert [hit["uri"] for hit in again["results"]] == ["zoo:Dog"]
    assert "prefixes" not in again


def test_a_search_that_finds_nothing_is_an_empty_list(bound_zoo):
    answer = _call(bound_zoo, "search_entities", {"query": "zebra"})

    assert answer["results"] == []
    assert "prefixes" not in answer


def test_a_prefix_told_by_a_query_is_not_told_again_by_a_search(bound_zoo):
    _call(bound_zoo, "run_sparql", {"query": "SELECT ?s WHERE { ?s a skos:Concept }"}, SESSION)

    found = _call(bound_zoo, "search_entities", {"query": "dog"}, SESSION)

    assert "prefixes" not in found or "zoo" in found["prefixes"]


# ── what a model reads before it has asked anything ───────────────────────────

TOOLS_LIST_CHAR_BUDGET = (
    7200  # was about 10,000 characters (2,350 tokens) before the descriptions were cut
)
TIMELINE_PARAMETERS = ("after", "before", "group", "lane", "fold")


def _tool_named(name: str) -> dict:
    return next(tool for tool in ms.TOOLS if tool["name"] == name)


def test_the_tool_list_a_model_reads_at_the_start_of_a_session_stays_within_its_budget():
    size = len(json.dumps(ms.TOOLS, ensure_ascii=False, separators=(",", ":")))

    assert size <= TOOLS_LIST_CHAR_BUDGET


@pytest.mark.parametrize("tool", ["run_sparql", "open_view"])
def test_a_tool_that_opens_a_timeline_still_documents_each_of_its_parameters(tool):
    properties = _tool_named(tool)["inputSchema"]["properties"]

    for name in TIMELINE_PARAMETERS:
        assert properties[name]["description"].strip(), name


def test_run_sparql_still_tells_a_model_what_to_do_with_an_empty_answer():
    description = _tool_named("run_sparql")["description"]

    assert "unknown_terms" in description
    assert "did_you_mean" in description


def test_run_sparql_still_names_the_ways_to_read_on_and_to_narrow():
    description = _tool_named("run_sparql")["description"]

    assert {"offset", "next_offset", "COUNT", "prefixes", "get_vocabulary"} <= set(
        description.replace("'", " ").replace(",", " ").replace("(", " ").split()
    )


def test_get_vocabulary_still_says_how_to_ask_for_the_terms_it_left_out():
    description = _tool_named("get_vocabulary")["description"]

    assert "predicates_more" in description
    assert "types_more" in description


# ── what a search is handed, and which names a typo is compared with ──────────

DEFAULT_SEARCH_LIMIT = 20
ASKED_SEARCH_LIMIT = 3


def _spy_on_search(monkeypatch) -> list[tuple]:
    seen: list[tuple] = []
    monkeypatch.setattr(ms.ctx, "search", lambda *call: seen.append(call) or [])
    return seen


def test_a_search_asks_for_twenty_hits_in_english_unless_told_otherwise(zoo, monkeypatch):
    seen = _spy_on_search(monkeypatch)

    _call(zoo, "search_entities", {"query": "dog"})

    assert seen == [(zoo, "dog", DEFAULT_SEARCH_LIMIT, "en")]


def test_a_search_passes_on_the_limit_and_the_language_it_was_given(zoo, monkeypatch):
    seen = _spy_on_search(monkeypatch)

    _call(zoo, "search_entities", {"query": "chien", "limit": ASKED_SEARCH_LIMIT, "lang": "fr"})

    assert seen == [(zoo, "chien", ASKED_SEARCH_LIMIT, "fr")]


def test_the_names_a_typo_is_compared_with_are_the_predicates_then_the_types(zoo, monkeypatch):
    vocabulary = {
        "predicates": [{"prefixed": "a:p"}, {"prefixed": "a:q"}],
        "types": [{"prefixed": "a:T"}],
    }
    monkeypatch.setattr(ms.ctx, "vocabulary", lambda _tax: vocabulary)

    assert ms._known_names(zoo) == ["a:p", "a:q", "a:T"]


def test_a_vocabulary_that_failed_offers_no_names_to_compare_with(zoo, monkeypatch):
    monkeypatch.setattr(ms.ctx, "vocabulary", lambda _tax: {"error": "no_source_file"})

    assert ms._known_names(zoo) == []


def test_a_vocabulary_with_only_types_still_offers_them(zoo, monkeypatch):
    monkeypatch.setattr(ms.ctx, "vocabulary", lambda _tax: {"types": [{"prefixed": "a:T"}]})

    assert ms._known_names(zoo) == ["a:T"]


# ── the PREFIX lines a retry put in front of a query ──────────────────────────


def test_the_prefixes_a_retry_added_are_the_ones_in_front_of_the_original_query():
    original = "SELECT ?s WHERE { ?s rdf:type skos:Concept }"
    declared = f"PREFIX rdf: <{RDF}>\nPREFIX skos: <{SKOS}>\n{original}"

    assert ms._added_prefixes(declared, original) == ["rdf", "skos"]


def test_a_prefix_the_original_query_declared_itself_is_not_counted_as_added():
    original = f"PREFIX mine: <{NS}>\nSELECT ?s WHERE {{ ?s mine:p skos:Concept }}"
    declared = f"PREFIX skos: <{SKOS}>\n{original}"

    assert ms._added_prefixes(declared, original) == ["skos"]


def test_a_query_nothing_was_added_to_has_no_added_prefixes():
    assert ms._added_prefixes("SELECT 1", "SELECT 1") == []
