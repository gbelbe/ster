"""HttpViewOpener: the views tools' port, over ster's HTTP API and the caller's browser."""

from __future__ import annotations

from ster import mcp_server
from ster.mcp_views import HTTP_OK, QUERY_ENDPOINT, HttpViewOpener

PAGE = "http://x/map"
REPLY = (HTTP_OK, {"view_url": PAGE})


def test_the_default_links_nothing_opens_nothing_and_draws_nothing():
    views = HttpViewOpener()

    assert views.can_link is False
    assert views.open(PAGE) is False
    assert views.inline is False


def test_a_call_context_starts_with_that_default():
    assert mcp_server.CallContext().views == HttpViewOpener()


def test_with_an_api_it_can_link():
    assert HttpViewOpener(api_post=lambda *_: REPLY).can_link is True


def test_a_link_is_asked_of_the_query_endpoint_with_the_query_and_the_view():
    sent = []
    views = HttpViewOpener(api_post=lambda path, body: sent.append((path, body)) or REPLY)

    answer = views.link("map", "SELECT 1", {})

    assert answer == REPLY
    assert sent == [(QUERY_ENDPOINT, {"query": "SELECT 1", "view": "map"})]


def test_only_the_options_that_have_a_value_travel_with_the_query():
    sent = []
    views = HttpViewOpener(api_post=lambda path, body: sent.append(body) or REPLY)

    views.link("timeline", "Q", {"after": "2020", "before": None, "group": "", "fold": "all"})

    assert sent == [{"query": "Q", "view": "timeline", "after": "2020", "fold": "all"}]


def test_a_url_is_opened_through_the_browser_and_its_answer_is_returned():
    opened = []
    views = HttpViewOpener(open_browser=lambda url: opened.append(url) or True)

    assert views.open(PAGE) is True
    assert opened == [PAGE]


def test_a_browser_that_does_not_open_gives_false():
    assert HttpViewOpener(open_browser=lambda _url: False).open("http://x") is False


def test_inline_is_what_the_caller_said():
    assert HttpViewOpener(inline=True).inline is True
