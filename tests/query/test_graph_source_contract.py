"""What every source of rows must do, whether the graph is in memory or at the other end of a connection.

The contract is run against the real local source, the real live source over a fake endpoint, and a stand-in that behaves like a live endpoint: it
applies the window itself, asks for one row more than it needs, and cannot say how many there are in all. If the
shaping above them is right for both, it is right for a source that does not exist yet.
"""

from __future__ import annotations

import pytest

from ster.graph_source import Answer, GraphSource, LocalSource
from ster.live_source import LiveSource, attach_live_endpoint
from ster.model import Taxonomy
from ster.query_shaping import Window, trim_page
from ster.sources import source_of
from ster.sparql_endpoint import EndpointSource
from ster.sparql_query import QueryResult
from tests.support.fake_endpoint import FakeEndpoint, paged_reply

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

COLUMNS = ["s"]
TOTAL = 10
ROWS = [[f"https://example.org/zoo#E{i}"] for i in range(TOTAL)]
FIRST_PAGE = 3
LATER = 8
PAST_THE_END = 50


class LiveLikeSource:
    """Applies the window on its side, fetches one spare row, and never reports a total."""

    def __init__(self, rows: list[list[str]], error: str = "") -> None:
        self._rows = rows
        self._error = error

    def run(self, query: str, window: Window | None, timeout: float | None) -> Answer:
        if self._error:
            return Answer(
                QueryResult(columns=[], rows=[], error=self._error), trim_page([], Window(1))
            )
        if window is None:
            fetched = list(self._rows)
            return Answer(
                QueryResult(COLUMNS, fetched), trim_page(fetched, Window(len(fetched) or 1))
            )
        fetched = self._rows[window.offset : window.offset + window.limit + 1]
        return Answer(QueryResult(COLUMNS, fetched), trim_page(fetched, window))


def _local(rows: list[list[str]], error: str = "", monkeypatch=None) -> GraphSource:
    result = QueryResult(columns=COLUMNS if not error else [], rows=rows, error=error)
    monkeypatch.setattr("ster.sparql_query.run_query_on_taxonomy", lambda *_a: result)
    return LocalSource(Taxonomy())


@pytest.fixture(params=["local", "live-like", "live"])
def make_source(request, monkeypatch):
    servers: list[FakeEndpoint] = []

    def make(rows: list[list[str]], error: str = "") -> GraphSource:
        if request.param == "local":
            return _local(rows, error, monkeypatch)
        if request.param == "live-like":
            return LiveLikeSource(rows, error)
        reply = (400, "text/plain", error.encode()) if error else paged_reply(COLUMNS, rows)
        servers.append(FakeEndpoint(reply))
        return LiveSource(EndpointSource(servers[-1].url))

    yield make
    for server in servers:
        server.close()


def test_a_window_gives_exactly_its_rows(make_source):
    answer = make_source(ROWS).run("SELECT ?s WHERE {}", Window(FIRST_PAGE, 0), None)

    assert answer.page.rows == ROWS[:FIRST_PAGE]


def test_rows_beyond_the_window_are_announced(make_source):
    answer = make_source(ROWS).run("SELECT ?s WHERE {}", Window(FIRST_PAGE, 0), None)

    assert answer.page.has_more is True


def test_the_last_window_announces_nothing_more(make_source):
    answer = make_source(ROWS).run("SELECT ?s WHERE {}", Window(FIRST_PAGE, LATER), None)

    assert answer.page.rows == ROWS[LATER:]
    assert answer.page.has_more is False


def test_a_window_exactly_filling_the_rest_announces_nothing_more(make_source):
    answer = make_source(ROWS).run(
        "SELECT ?s WHERE {}", Window(TOTAL - FIRST_PAGE, FIRST_PAGE), None
    )

    assert answer.page.rows == ROWS[FIRST_PAGE:]
    assert answer.page.has_more is False


def test_a_window_past_the_end_is_empty(make_source):
    answer = make_source(ROWS).run("SELECT ?s WHERE {}", Window(FIRST_PAGE, PAST_THE_END), None)

    assert answer.page.rows == []
    assert answer.page.has_more is False


def test_the_page_remembers_where_its_window_started(make_source):
    answer = make_source(ROWS).run("SELECT ?s WHERE {}", Window(FIRST_PAGE, LATER), None)

    assert answer.page.offset == LATER


def test_a_total_is_either_exact_or_not_claimed(make_source):
    answer = make_source(ROWS).run("SELECT ?s WHERE {}", Window(FIRST_PAGE, 0), None)

    assert answer.page.total in (None, TOTAL)


def test_without_a_window_every_row_comes_back_and_nothing_is_more(make_source):
    answer = make_source(ROWS).run("SELECT ?s WHERE {}", None, None)

    assert answer.page.rows == ROWS
    assert answer.page.has_more is False
    assert answer.page.offset == 0


def test_the_engines_result_travels_with_the_page(make_source):
    answer = make_source(ROWS).run("SELECT ?s WHERE {}", Window(FIRST_PAGE, 0), None)

    assert answer.result.columns == COLUMNS
    assert answer.result.error == ""


def test_an_engine_error_comes_back_as_an_error_and_an_empty_page(make_source):
    answer = make_source(ROWS, error="Expected {").run(
        "SELECT ?s WHERE {{{", Window(FIRST_PAGE, 0), None
    )

    assert "Expected {" in answer.result.error
    assert answer.page.rows == []
    assert answer.page.has_more is False


# ── what only the local source promises ───────────────────────────────────────


def test_the_local_source_knows_the_exact_total(monkeypatch):
    answer = _local(ROWS, monkeypatch=monkeypatch).run(
        "SELECT ?s WHERE {}", Window(FIRST_PAGE, 0), None
    )

    assert answer.page.total == TOTAL


def test_the_local_source_hands_the_whole_result_to_whoever_draws_a_view(monkeypatch):
    answer = _local(ROWS, monkeypatch=monkeypatch).run(
        "SELECT ?s WHERE {}", Window(FIRST_PAGE, 0), None
    )

    assert answer.result.rows == ROWS


def test_the_local_source_passes_the_timeout_to_the_engine(monkeypatch):
    seen = []
    monkeypatch.setattr(
        "ster.sparql_query.run_query_on_taxonomy",
        lambda _taxonomy, _query, timeout: seen.append(timeout) or QueryResult(COLUMNS, ROWS),
    )

    LocalSource(Taxonomy()).run("ASK {}", None, 2.5)

    assert seen == [2.5]


def test_a_session_is_read_through_the_local_source_by_default():
    assert isinstance(source_of(Taxonomy()), LocalSource)


def test_a_session_with_a_live_endpoint_is_read_through_it():
    taxonomy = Taxonomy()
    attach_live_endpoint(taxonomy, EndpointSource("https://example.org/sparql"))

    assert isinstance(source_of(taxonomy), LiveSource)
