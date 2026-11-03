"""Opening the timeline on a selection, and on a query result.

`t` opens the frieze of the whole file, or of what the selected entity stands
over. The focus travels as an entity IRI rather than as a query, for the reason
the map gives: a procedure reaches its events, its deadlines and its provenance,
and those IRIs belong in the page rather than in a link nobody can send.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

import rdflib
from textual.app import App
from textual.widgets import TextArea

from ster.model import Label, RDFClass, Taxonomy
from ster.tui import query
from ster.tui.query_screen import QueryScreen
from ster.viz_timeline.focus import focused_timeline_query
from ster.viz_timeline.timeline_html import DEFAULT_TIMELINE_QUERY

NS = "https://ex.org/t#"
TIMELINE = "timeline"
NO_DATES = "has no dates"

TURTLE = """
@prefix ex:   <https://ex.org/t#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .

ex:procedure rdfs:label "Procedure" .
ex:deposit   ex:of ex:procedure ; rdfs:label "Deposit" ; ex:on "2026-08-18"^^xsd:date .
ex:decision  ex:of ex:procedure ; rdfs:label "Decision" ; ex:on "2026-09-18"^^xsd:date .
ex:colour    rdfs:label "colour" .
"""


def _query_for(uri: str, turtle: str = TURTLE) -> str:
    """The query the server would prime the page with, for a focus of *uri*."""
    graph = rdflib.Graph().parse(data=turtle, format="turtle")
    return focused_timeline_query(graph, uri)


# ── the query the focus becomes ───────────────────────────────────────────────


def test_a_procedure_becomes_a_query_over_its_events() -> None:
    """The case the inward walk exists for: the procedure carries no date."""
    sparql = _query_for(NS + "procedure")
    assert NS + "deposit" in sparql
    assert NS + "decision" in sparql
    assert "VALUES ?thing" in sparql


def test_a_dated_entity_reaches_at_least_itself() -> None:
    assert NS + "deposit" in _query_for(NS + "deposit")


def test_an_entity_reaching_nothing_dated_yields_no_query() -> None:
    """Empty, so the caller opens the whole file rather than a blank frieze."""
    assert _query_for(NS + "colour") == ""


# ── the URL the TUI opens ─────────────────────────────────────────────────────


def _pin_server(monkeypatch) -> None:  # noqa: ANN001
    import ster.api_server as api_server

    monkeypatch.setattr(api_server, "load_server_config", lambda: ("http://127.0.0.1", 8765))


def test_timeline_url_carries_the_query(monkeypatch) -> None:  # noqa: ANN001
    _pin_server(monkeypatch)
    url = query.timeline_url("SELECT ?s WHERE { ?s ?p ?o }")
    assert url.startswith("http://127.0.0.1:8765/views/timeline/?q=")
    assert "SELECT" in url


def test_timeline_url_carries_the_focus_when_given(monkeypatch) -> None:  # noqa: ANN001
    _pin_server(monkeypatch)
    assert "focus=" in query.timeline_url("", NS + "procedure")


def test_timeline_url_omits_the_focus_when_absent(monkeypatch) -> None:  # noqa: ANN001
    _pin_server(monkeypatch)
    assert "focus=" not in query.timeline_url("SELECT ?s WHERE { ?s ?p ?o }")


# ── the count the query screen reports ────────────────────────────────────────


@dataclass
class _Result:
    columns: list[str]  # noqa: V107  # the screen under test reads it
    rows: list[list[str]]
    error: str = ""  # noqa: V107  # the screen under test reads it
    query_type: str = "SELECT"  # noqa: V107  # the screen under test reads it
    extra: dict = field(default_factory=dict)  # noqa: V107  # the screen under test reads it


def test_dated_count_counts_rows_that_can_be_placed() -> None:
    graph = rdflib.Graph().parse(data=TURTLE, format="turtle")
    result = _Result(columns=["thing"], rows=[[NS + "deposit"], [NS + "colour"]])
    assert query.dated_count(graph, result) == 1


# ── the query screen ──────────────────────────────────────────────────────────


class _Host(App):
    pass


def _tax() -> Taxonomy:
    base = "https://example.org/onto/"
    t = Taxonomy()
    t.ontology_uri = base.rstrip("/")  # noqa: V101  # the model reads it when it serialises
    t.owl_classes[base + "Person"] = RDFClass(uri=base + "Person", labels=[Label("en", "Person")])
    return t


def test_the_hint_names_the_timeline_only_when_something_can_be_dated() -> None:
    screen = QueryScreen(_tax())
    screen._graph = rdflib.Graph().parse(data=TURTLE, format="turtle")  # noqa: V101  # the screen reads it

    dated = screen._time_hint(_Result(columns=["thing"], rows=[[NS + "deposit"]]))
    assert "ctrl+t" in dated and "1 datable" in dated

    assert screen._time_hint(_Result(columns=["thing"], rows=[[NS + "colour"]])) == ""


def test_the_shortcut_says_so_rather_than_opening_an_empty_frieze() -> None:
    notices: list[str] = []
    opened: list[str] = []

    async def scenario() -> None:
        app = _Host()
        async with app.run_test() as pilot:
            screen = QueryScreen(_tax())
            app.push_screen(screen)
            await pilot.pause()
            screen.notify = lambda msg, **kw: notices.append(str(msg))  # type: ignore[method-assign]  # noqa: V101  # the screen's notify is replaced
            # The screen binds both seams in __init__, which is what makes them
            # injectable: patching the module here would come too late.
            screen._server_ok = lambda: True  # noqa: V101  # the screen asks it
            screen._open = lambda url: bool(opened.append(url) or True)  # noqa: V101  # the screen calls it

            screen.action_timeline()  # nothing has been run yet
            assert opened == []
            assert "temporal" in notices[-1].lower()

            screen._graph = rdflib.Graph().parse(data=TURTLE, format="turtle")  # noqa: V101  # the screen reads it
            screen._last_result = _Result(columns=["thing"], rows=[[NS + "deposit"]])  # noqa: V101  # the screen reads it
            screen._dated = 1  # noqa: V101  # the screen reads it
            screen.query_one("#query-editor", TextArea).text = DEFAULT_TIMELINE_QUERY
            screen.action_timeline()
            await pilot.pause()
            assert opened and "/timeline" in opened[0]

    asyncio.run(scenario())


def test_the_shortcut_reports_a_server_that_is_not_running() -> None:
    notices: list[str] = []

    async def scenario() -> None:
        app = _Host()
        async with app.run_test() as pilot:
            screen = QueryScreen(_tax())
            app.push_screen(screen)
            await pilot.pause()
            screen.notify = lambda msg, **kw: notices.append(str(msg))  # type: ignore[method-assign]  # noqa: V101  # the screen's notify is replaced
            screen._server_ok = lambda: False  # noqa: V101  # the screen asks it
            screen._last_result = _Result(columns=["thing"], rows=[[NS + "deposit"]])  # noqa: V101  # the screen reads it
            screen._dated = 1  # noqa: V101  # the screen reads it
            screen.action_timeline()
            await pilot.pause()

    asyncio.run(scenario())
    assert notices and "server" in notices[-1].lower()


# ── the focus target, when the reader has selected something ──────────────────


def test_a_selection_that_reaches_dates_becomes_the_focus() -> None:
    from ster.tui.app import OntologyApp

    graph = rdflib.Graph().parse(data=TURTLE, format="turtle")
    app = OntologyApp(_tax(), source="demo.ttl")
    app._detail_uri = NS + "procedure"
    assert app._focus_target(TIMELINE, graph, NO_DATES) == NS + "procedure"


def test_a_selection_that_reaches_nothing_says_so_and_shows_everything() -> None:
    from ster.tui.app import OntologyApp

    notices: list[str] = []
    graph = rdflib.Graph().parse(data=TURTLE, format="turtle")
    app = OntologyApp(_tax(), source="demo.ttl")
    app.notify = lambda msg, **kw: notices.append(str(msg))  # type: ignore[method-assign]  # noqa: V101  # the app's notify is replaced
    app._detail_uri = NS + "colour"

    assert app._focus_target(TIMELINE, graph, NO_DATES) is None
    assert notices and "whole file" in notices[-1]


def test_no_selection_means_no_focus() -> None:
    from ster.tui.app import OntologyApp

    app = OntologyApp(_tax(), source="demo.ttl")
    app._detail_uri = ""
    assert app._focus_target(TIMELINE, rdflib.Graph(), NO_DATES) is None
