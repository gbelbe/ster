"""`ster show --endpoint` and the home-menu entry: option handling and launching.

The endpoint itself is covered in test_sparql_endpoint; here the TUI launch is
stubbed so these pin only what the command line does with what it is given.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from ster import sparql_endpoint as ep
from ster.cli import _endpoint as cli_endpoint
from ster.cli import app
from ster.cli._exit import ExitCode
from ster.endpoint_cache import SavedCopy
from ster.endpoint_probe import Connection
from ster.sparql_endpoint import EndpointError, NotRdfError

_runner = CliRunner()
URL = "https://graphdb.example/sparql"
EXPLICIT_LIMIT = 250
MENU_LIMIT = 4200
ALL_TRIPLES = 228_761
PREVIEW_TRIPLES = 20_000


@pytest.fixture(autouse=True)  # noqa: V103
def _isolated_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")


@pytest.fixture
def launched(monkeypatch):
    """Record what the viewer was asked to open, and pretend there is a terminal."""
    seen: list[tuple[ep.EndpointSource, str]] = []
    monkeypatch.setattr("ster.cli._viewer._is_interactive_terminal", lambda: True)
    monkeypatch.setattr(
        "ster.tui._launch.launch_endpoint", lambda source, lang="en": seen.append((source, lang))
    )
    return seen


def test_show_endpoint_flag_launches_read_only(launched):
    result = _runner.invoke(app, ["show", "--endpoint", URL])

    assert result.exit_code == 0
    source, _lang = launched[0]
    assert source.url == URL and source.graph is None and source.query is None
    assert source.limit == ep.DEFAULT_LIMIT


def test_flags_reach_the_source(launched):
    _runner.invoke(
        app,
        [
            "show",
            "-e",
            URL,
            "--graph",
            "https://g/1",
            "--limit",
            str(EXPLICIT_LIMIT),
            "--header",
            "X-Key: abc",
        ],
    )

    source, _ = launched[0]
    assert source.graph == "https://g/1"
    assert source.limit == EXPLICIT_LIMIT
    assert source.headers == (("X-Key", "abc"),)


def test_limit_flag_beats_the_saved_limit_which_beats_the_default(launched):
    ep.save_limit(777)

    _runner.invoke(app, ["show", "-e", URL])
    _runner.invoke(app, ["show", "-e", URL, "--limit", "5"])

    assert [s.limit for s, _ in launched] == [777, 5]


def test_query_is_read_from_a_file_when_one_is_named(launched, tmp_path):
    rq = tmp_path / "q.rq"
    rq.write_text("CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }", encoding="utf-8")

    _runner.invoke(app, ["show", "-e", URL, "--query", str(rq)])

    assert launched[0][0].query == "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"


def test_query_text_is_used_as_given(launched):
    _runner.invoke(app, ["show", "-e", URL, "--query", "DESCRIBE <https://e#a>"])

    assert launched[0][0].query == "DESCRIBE <https://e#a>"


def test_graph_and_query_are_mutually_exclusive(launched):
    result = _runner.invoke(
        app, ["show", "-e", URL, "--graph", "https://g", "--query", "CONSTRUCT {} WHERE {}"]
    )

    assert result.exit_code == ExitCode.USAGE
    assert launched == []


def test_endpoint_and_file_are_mutually_exclusive(launched, tmp_path):
    ttl = tmp_path / "a.ttl"
    ttl.write_text("", encoding="utf-8")

    result = _runner.invoke(app, ["show", str(ttl), "--endpoint", URL])

    assert result.exit_code == ExitCode.USAGE
    assert launched == []


def test_a_select_query_is_refused_with_a_usage_error(launched):
    result = _runner.invoke(app, ["show", "-e", URL, "--query", "SELECT * WHERE { ?s ?p ?o }"])

    assert result.exit_code == ExitCode.USAGE
    assert "CONSTRUCT" in result.output
    assert launched == []


def test_a_malformed_header_is_a_usage_error(launched):
    result = _runner.invoke(app, ["show", "-e", URL, "--header", "no-colon-here"])

    assert result.exit_code == ExitCode.USAGE
    assert launched == []


def test_plain_prints_the_tree_without_a_terminal(monkeypatch):
    from ster import store

    taxonomy = store.taxonomy_from_bytes(
        b'@prefix skos: <http://www.w3.org/2004/02/skos/core#> . <https://e#a> a skos:Concept ; skos:prefLabel "Alpha"@en .'
    )
    monkeypatch.setattr(
        cli_endpoint, "load", lambda _source, _progress=None: ep.Snapshot(taxonomy, 2, False)
    )

    result = _runner.invoke(app, ["show", "-e", URL, "--plain"])

    assert result.exit_code == 0
    assert "Alpha" in result.output


def test_plain_reports_an_unreachable_endpoint_and_fails(monkeypatch):
    def _down(_source, _progress=None):
        raise EndpointError("Could not reach https://x: refused")

    monkeypatch.setattr(cli_endpoint, "load", _down)

    result = _runner.invoke(app, ["show", "-e", URL, "--plain"])

    assert result.exit_code == ExitCode.FILE
    assert "Could not reach" in result.output


def test_plain_warns_when_the_limit_cut_the_data(monkeypatch):
    from ster import store

    taxonomy = store.taxonomy_from_bytes(b"")
    monkeypatch.setattr(
        cli_endpoint, "load", lambda _source, _progress=None: ep.Snapshot(taxonomy, 5, True)
    )

    result = _runner.invoke(app, ["show", "-e", URL, "--limit", "5", "--plain"])

    assert "Row limit" in result.output


def test_the_viewer_needs_a_terminal(monkeypatch):
    monkeypatch.setattr("ster.cli._viewer._is_interactive_terminal", lambda: False)

    result = _runner.invoke(app, ["show", "-e", URL])

    assert result.exit_code == ExitCode.USAGE
    assert "interactive terminal" in result.output


# ── the home menu ─────────────────────────────────────────────────────────────


def _answers(monkeypatch, *replies: str):
    queue = list(replies)
    monkeypatch.setattr("ster.ask.text", lambda *_a, **_k: queue.pop(0))


@pytest.fixture
def probed(monkeypatch):
    """The menu's look at the endpoint, answered without a network: a 228 761-triple endpoint, 8 GB free."""
    from ster.cli import _endpoint_plan
    from ster.endpoint_probe import EndpointInfo

    info = {"value": EndpointInfo(228_761)}
    monkeypatch.setattr(cli_endpoint, "probe", lambda _source: info["value"])
    monkeypatch.setattr(cli_endpoint, "check_connection", lambda _source: Connection(True))
    monkeypatch.setattr(cli_endpoint, "available_memory", lambda: 8 * 1024**3)
    monkeypatch.setattr(_endpoint_plan, "available_memory", lambda: 8 * 1024**3)
    return info


def test_menu_entry_prompts_and_launches(monkeypatch, launched, probed):
    _answers(monkeypatch, URL, "", "", "copy", "graph", "https://g/1", "limit", "300")

    cli_endpoint.run_endpoint_interactive()

    source, _ = launched[0]
    assert (source.url, source.graph, source.limit) == (URL, "https://g/1", 300)


def test_menu_remembers_the_row_limit_for_next_time(monkeypatch, launched, probed):
    _answers(monkeypatch, URL, "", "", "copy", "default", "limit", str(MENU_LIMIT))

    cli_endpoint.run_endpoint_interactive()

    assert ep.saved_limit() == MENU_LIMIT


def test_menu_passes_a_header_through(monkeypatch, launched, probed):
    _answers(monkeypatch, URL, "", "Authorization: Bearer t", "copy", "default", "preview")

    cli_endpoint.run_endpoint_interactive()

    assert launched[0][0].headers == (("Authorization", "Bearer t"),)


def test_menu_passes_the_login_through_to_every_source(monkeypatch, launched, probed):
    _answers(
        monkeypatch, URL, "alice", "s3cret", "", "copy", "graph", "https://g/1", "limit", "300"
    )

    cli_endpoint.run_endpoint_interactive()

    source, _ = launched[0]
    assert (source.login, source.password, source.graph) == ("alice", "s3cret", "https://g/1")


def test_menu_offers_everything_and_reads_it_all(monkeypatch, launched, probed):
    _answers(monkeypatch, URL, "", "", "copy", "default", "all")

    cli_endpoint.run_endpoint_interactive()

    assert launched[0][0].limit == ALL_TRIPLES


def test_menu_stays_live_without_asking_a_limit(monkeypatch, launched, probed):
    _answers(monkeypatch, URL, "", "", "live")  # no sizing, no limit, no saved copy asked

    cli_endpoint.run_endpoint_interactive()

    assert launched[0][0].live is True


def test_menu_asks_again_after_a_bad_row_limit(monkeypatch, launched, probed):
    _answers(monkeypatch, URL, "", "", "copy", "default", "limit", "lots", "preview")

    cli_endpoint.run_endpoint_interactive()

    assert launched[0][0].limit == PREVIEW_TRIPLES


def test_menu_sizes_nothing_for_a_query_of_your_own(monkeypatch, launched, probed):
    query = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o } LIMIT 5"
    _answers(monkeypatch, URL, "", "", "copy", "query", query)

    cli_endpoint.run_endpoint_interactive()

    assert launched[0][0].query == query


def test_menu_stops_on_an_unreachable_endpoint_and_says_why(monkeypatch, launched, probed, capsys):
    def refuse(_source):
        raise EndpointError("Could not reach the endpoint")

    monkeypatch.setattr(cli_endpoint, "check_connection", refuse)
    _answers(monkeypatch, URL, "", "")

    cli_endpoint.run_endpoint_interactive()

    assert launched == []
    assert "Could not reach" in capsys.readouterr().err


def test_menu_stops_on_an_invalid_endpoint(monkeypatch, launched, probed):
    _answers(monkeypatch, "ftp://nope", "", "")

    cli_endpoint.run_endpoint_interactive()

    assert launched == []


def test_the_file_list_offers_the_endpoint_row(monkeypatch):
    from ster.cli import _constants, _workspace_ui

    monkeypatch.setattr("ster.ask.text", lambda *_a, **_k: "3")  # 1 file → demo=2, endpoint=3
    choice = _workspace_ui._select_home_file_numeric([Path("a.ttl")])

    assert choice == _constants._ENDPOINT_SENTINEL


def test_choosing_the_endpoint_row_runs_the_flow_then_returns_to_the_list(monkeypatch):
    from ster.cli import _constants, _home, _workspace_ui

    ran: list[bool] = []
    monkeypatch.setattr(_home, "_print_home_intro", lambda: None)
    monkeypatch.setattr(
        _workspace_ui, "_select_home_file", lambda _found: _constants._ENDPOINT_SENTINEL
    )
    monkeypatch.setattr(cli_endpoint, "run_endpoint_interactive", lambda: ran.append(True))

    file, action = _home._home_obtain_action(None, None, [])

    assert ran == [True]
    assert file is None and action is _constants._CHANGE_FILE_SENTINEL


def test_plain_exits_4_when_the_answer_is_not_rdf(monkeypatch):
    def _html(_source, _progress=None):
        raise NotRdfError("https://x did not return RDF (login page)")

    monkeypatch.setattr(cli_endpoint, "load", _html)

    result = _runner.invoke(app, ["show", "-e", URL, "--plain"])

    assert result.exit_code == ExitCode.INVALID_RDF


def test_plain_warns_when_the_endpoint_answers_with_nothing(monkeypatch):
    from ster import store

    taxonomy = store.taxonomy_from_bytes(b"")
    monkeypatch.setattr(
        cli_endpoint, "load", lambda _source, _progress=None: ep.Snapshot(taxonomy, 0, False)
    )

    result = _runner.invoke(app, ["show", "-e", URL, "--plain"])

    assert result.exit_code == 0
    assert "no triples" in result.output


def test_timeout_flag_reaches_the_source(launched):
    result = _runner.invoke(app, ["show", "-e", URL, "--timeout", "7.5"])

    assert result.exit_code == 0
    assert launched[0][0].timeout == pytest.approx(7.5)


def test_the_default_timeout_applies_without_the_flag(launched):
    _runner.invoke(app, ["show", "-e", URL])

    assert launched[0][0].timeout == ep.DEFAULT_TIMEOUT


@pytest.mark.parametrize("timeout", ["0", "-3"])
def test_a_non_positive_timeout_is_a_usage_error(launched, timeout):
    result = _runner.invoke(app, ["show", "-e", URL, "--timeout", timeout])

    assert result.exit_code == ExitCode.USAGE
    assert launched == []


@pytest.mark.parametrize("url", ["http://[::1", "http://host/a b", "https://u:pw@host/sparql"])
def test_an_unsendable_url_is_a_usage_error_not_a_crash(launched, url):
    result = _runner.invoke(app, ["show", "-e", url, "--plain"])

    assert result.exit_code == ExitCode.USAGE
    assert "pw@" not in result.output
    assert launched == []


def test_a_header_with_a_line_break_is_a_usage_error(launched):
    result = _runner.invoke(app, ["show", "-e", URL, "--header", "X-A: b\nInjected: 1"])

    assert result.exit_code == ExitCode.USAGE


# ── --inspect and the memory guard ────────────────────────────────────────────


def test_inspect_says_what_the_endpoint_holds_and_reads_none_of_it(launched):
    import json

    from tests.support.fake_endpoint import FakeEndpoint

    def reply(query: str):
        rows = [{"n": {"value": "1234"}}]
        if "GRAPH ?g" in query:
            rows = [{"g": {"value": "https://e/g1"}, "n": {"value": "1000"}}]
        return (
            200,
            "application/sparql-results+json",
            json.dumps({"results": {"bindings": rows}}).encode(),
        )

    endpoint = FakeEndpoint(reply)
    try:
        result = _runner.invoke(app, ["inspect", endpoint.url])
    finally:
        endpoint.close()
    assert result.exit_code == 0, result.output
    assert "1,234 triples" in result.output
    assert "https://e/g1" in result.output
    assert launched == []  # nothing was opened
    assert all("CONSTRUCT" not in r["query"] for r in endpoint.requests)  # and no triples were read


def test_inspect_on_an_unreachable_endpoint_exits_with_the_file_code():
    from tests.support.fake_endpoint import DEAD_ENDPOINT

    result = _runner.invoke(app, ["inspect", DEAD_ENDPOINT])
    assert result.exit_code == ExitCode.FILE


def test_a_limit_this_machine_cannot_hold_is_refused_before_anything_is_read(launched, monkeypatch):
    def too_big(_source):
        raise EndpointError("Reading 9,000,000 triples needs about 40.0 GB of memory")

    monkeypatch.setattr(cli_endpoint, "ensure_fits", too_big)
    result = _runner.invoke(app, ["show", "--endpoint", URL, "--limit", "9000000"])
    assert result.exit_code == ExitCode.USAGE
    assert "needs about 40.0 GB" in result.output
    assert launched == []


# ── choosing among the endpoints that worked before ───────────────────────────

RECENT = ["https://new.example/sparql", "https://old.example/sparql"]


def _picker_answers(reply: str | None):
    asked: list[str] = []

    def prompt(question, **kwargs):
        asked.append(question)
        return reply if reply is not None else kwargs.get("default", "")

    return prompt, asked


def test_choose_endpoint_number_picks_that_url():
    prompt, _ = _picker_answers("2")

    assert cli_endpoint.choose_endpoint(RECENT, prompt) == RECENT[1]


def test_choose_endpoint_enter_takes_the_most_recent():
    prompt, _ = _picker_answers(None)

    assert cli_endpoint.choose_endpoint(RECENT, prompt) == RECENT[0]


def test_choose_endpoint_typed_url_passes_through():
    prompt, _ = _picker_answers("  https://typed.example/sparql ")

    assert cli_endpoint.choose_endpoint(RECENT, prompt) == "https://typed.example/sparql"


@pytest.mark.parametrize("reply", ["0", "3", "-1"])
def test_choose_endpoint_a_number_out_of_range_is_just_text(reply):
    prompt, _ = _picker_answers(reply)

    assert cli_endpoint.choose_endpoint(RECENT, prompt) == reply


def test_choose_endpoint_without_history_asks_plainly():
    prompt, asked = _picker_answers("https://typed.example/sparql")

    assert cli_endpoint.choose_endpoint([], prompt) == "https://typed.example/sparql"
    assert asked == ["Endpoint URL"]


# ── login and password (the home-menu flow) ───────────────────────────────────


def _scripted(*replies):
    queue = list(replies)
    asked: list[tuple[str, dict]] = []

    def prompt(question, **kwargs):
        asked.append((question, kwargs))
        return queue.pop(0)

    return prompt, asked


def test_ask_login_blank_means_no_login_and_no_password_prompt(tmp_path, monkeypatch):
    from ster import endpoint_credentials as creds
    from ster.cli import _endpoint

    monkeypatch.setattr(creds, "_FILE", tmp_path / "c.json")
    prompt, asked = _scripted("")

    assert _endpoint.ask_login("https://a.example/sparql", prompt) == (None, "")
    assert len(asked) == 1


def test_ask_login_asks_a_masked_password_for_a_new_login(tmp_path, monkeypatch):
    from ster import endpoint_credentials as creds
    from ster.cli import _endpoint

    monkeypatch.setattr(creds, "_FILE", tmp_path / "c.json")
    prompt, asked = _scripted("alice", "s3cret")

    assert _endpoint.ask_login("https://a.example/sparql", prompt) == ("alice", "s3cret")
    assert asked[1][1]["password"] is True


def test_ask_login_reuses_the_remembered_password_for_the_same_login(tmp_path, monkeypatch):
    from ster import endpoint_credentials as creds
    from ster.cli import _endpoint

    monkeypatch.setattr(creds, "_FILE", tmp_path / "c.json")
    creds.remember("https://a.example/sparql", "alice", "s3cret")
    prompt, asked = _scripted("alice")

    assert _endpoint.ask_login("https://a.example/sparql?token=x", prompt) == ("alice", "s3cret")
    assert len(asked) == 1 and asked[0][1]["default"] == "alice"


def test_ask_login_asks_a_password_when_the_login_differs_from_the_remembered(
    tmp_path, monkeypatch
):
    from ster import endpoint_credentials as creds
    from ster.cli import _endpoint

    monkeypatch.setattr(creds, "_FILE", tmp_path / "c.json")
    creds.remember("https://a.example/sparql", "alice", "s3cret")
    prompt, _ = _scripted("bob", "other")

    assert _endpoint.ask_login("https://a.example/sparql", prompt) == ("bob", "other")


# ── carrying the login of the endpoint that was probed onto the one that is loaded ──

GRAPH = "https://graphdb.example/graphs/zoo"


def test_a_source_takes_the_login_and_password_it_was_probed_with():
    probed = ep.EndpointSource(URL, login="alice", password="s3cret")
    target = ep.EndpointSource(URL, graph=GRAPH, limit=EXPLICIT_LIMIT)

    signed = cli_endpoint._signed_in(target, probed)

    assert (signed.login, signed.password) == ("alice", "s3cret")
    assert (signed.url, signed.graph, signed.limit) == (URL, GRAPH, EXPLICIT_LIMIT)


def test_signing_in_leaves_the_source_it_started_from_alone():
    target = ep.EndpointSource(URL)

    cli_endpoint._signed_in(target, ep.EndpointSource(URL, login="alice", password="s3cret"))

    assert target.login is None
    assert target.password == ""


def test_a_source_with_no_login_probed_stays_without_one():
    signed = cli_endpoint._signed_in(ep.EndpointSource(URL, graph=GRAPH), ep.EndpointSource(URL))

    assert signed.login is None


# ── the saved copy: use it, or fetch again ────────────────────────────────────

SAVED_AT = datetime(2026, 10, 11, 9, 0, tzinfo=UTC)
NOW_AT = datetime(2026, 10, 13, 12, 0, tzinfo=UTC)
SAVED_TRIPLES = 4000


def _copy(*, truncated=False, limit=ep.DEFAULT_LIMIT):
    return SavedCopy(Path("/x"), URL, None, SAVED_AT, SAVED_TRIPLES, truncated, limit)


def _says(reply: str):
    lines: list[str] = []
    return (lambda *_a, **_k: reply), lines


def test_choose_saved_says_the_age_and_the_size_change(capsys):
    from ster.cli import _endpoint_plan

    ask_text, _ = _says("saved")

    assert _endpoint_plan.choose_saved(_copy(), 5240, ask_text, NOW_AT) is True
    out = capsys.readouterr().out
    assert "2 days 3 h" in out and "+1,240" in out


def test_choose_saved_fetch_again_is_false():
    from ster.cli import _endpoint_plan

    ask_text, _ = _says("fetch")

    assert _endpoint_plan.choose_saved(_copy(), 4000, ask_text, NOW_AT) is False


def test_choose_saved_defaults_to_the_saved_copy():
    from ster.cli import _endpoint_plan

    seen = {}

    def ask_text(_q, **kwargs):
        seen.update(kwargs)
        return kwargs["default"]

    assert _endpoint_plan.choose_saved(_copy(), None, ask_text, NOW_AT) is True
    assert seen["default"] == "saved" and seen["choices"] == ["saved", "fetch"]


@pytest.mark.parametrize(
    ("source_kwargs", "count", "expected"),
    [
        ({"limit": 1000}, 50_000, 1000),  # a preview reads at most its limit
        ({"limit": 1000}, 300, 300),  # the endpoint holds less than the limit
        ({"limit": 1000}, None, None),  # not counted
        (
            {"query": "CONSTRUCT {?s ?p ?o} WHERE {?s ?p ?o}"},
            50_000,
            None,
        ),  # a query's size is unknowable
    ],
)
def test_expected_triples(source_kwargs, count, expected):
    from ster.cli import _endpoint_plan
    from ster.endpoint_probe import EndpointInfo

    source = ep.EndpointSource(URL, **source_kwargs)

    assert _endpoint_plan.expected_triples(source, EndpointInfo(count)) == expected


def test_menu_loads_the_saved_copy_when_chosen(monkeypatch, launched, probed):
    copy = _copy()
    monkeypatch.setattr(cli_endpoint, "saved_copy", lambda _source: copy)
    _answers(monkeypatch, URL, "", "", "copy", "default", "limit", str(MENU_LIMIT), "saved")

    cli_endpoint.run_endpoint_interactive()

    assert launched[0][0].saved is copy


def test_menu_fetches_again_when_chosen(monkeypatch, launched, probed):
    monkeypatch.setattr(cli_endpoint, "saved_copy", lambda _source: _copy())
    _answers(monkeypatch, URL, "", "", "copy", "default", "limit", str(MENU_LIMIT), "fetch")

    cli_endpoint.run_endpoint_interactive()

    assert launched[0][0].saved is None


def test_menu_does_not_ask_without_a_saved_copy(monkeypatch, launched, probed):
    monkeypatch.setattr(cli_endpoint, "saved_copy", lambda _source: None)
    _answers(
        monkeypatch, URL, "", "", "copy", "default", "limit", str(MENU_LIMIT)
    )  # a 6th ask would exhaust the queue

    cli_endpoint.run_endpoint_interactive()

    assert launched[0][0].saved is None


# ── the connection check comes before the choice of how to read ──────────────


def test_menu_live_never_sizes_the_endpoint(monkeypatch, launched, probed):
    def forbidden(_source):
        raise AssertionError("a live session counts nothing")

    monkeypatch.setattr(cli_endpoint, "probe", forbidden)
    _answers(monkeypatch, URL, "", "", "live")

    cli_endpoint.run_endpoint_interactive()

    assert launched[0][0].live is True


def test_menu_copy_sizes_the_endpoint_after_the_choice(monkeypatch, launched, probed):
    order: list[str] = []
    monkeypatch.setattr(
        cli_endpoint, "check_connection", lambda _s: order.append("connect") or Connection(True)
    )
    monkeypatch.setattr(cli_endpoint, "probe", lambda _s: order.append("size") or probed["value"])
    _answers(monkeypatch, URL, "", "", "copy", "default", "preview")

    cli_endpoint.run_endpoint_interactive()

    assert order == ["connect", "size"]


def test_menu_stops_on_a_refused_login_before_asking_how_to_read(
    monkeypatch, launched, probed, capsys
):
    def refuse(_source):
        raise ep.EndpointAuthError("The endpoint refused the login")

    monkeypatch.setattr(cli_endpoint, "check_connection", refuse)
    _answers(monkeypatch, URL, "", "")  # a 4th ask (live or copy) would exhaust the queue

    cli_endpoint.run_endpoint_interactive()

    assert launched == []
    assert "refused" in capsys.readouterr().err


def test_menu_says_it_is_connected_before_asking(monkeypatch, launched, probed, capsys):
    _answers(monkeypatch, URL, "", "", "live")

    cli_endpoint.run_endpoint_interactive()

    assert "Connected to" in capsys.readouterr().out
