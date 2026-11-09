"""An endpoint that rate-limits is told apart and obeyed; a store's own time limit is sent only when it is named."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.parse
from http.client import HTTPMessage

import pytest

from ster import sparql_endpoint as ep
from ster.sparql_endpoint import EndpointSource
from tests.support.fake_endpoint import FakeEndpoint

URL = "https://e.example/sparql"
SOURCE = EndpointSource(URL)
PARAM = "timeout"  # the name of a store's own limit parameter
TOO_MANY = 429
CEILING_AND_A_BIT_S = 310.0


def _too_many(retry_after: str | None) -> urllib.error.HTTPError:
    headers = HTTPMessage()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError(URL, TOO_MANY, "Too Many Requests", headers, io.BytesIO(b""))


@pytest.mark.parametrize(
    ("header", "seconds"),
    [
        ("30", 30.0),
        ("0", 0.0),
        ("1.5", 1.5),
        ("-4", 0.0),
        (None, None),
        ("Wed, 21 Oct 2026 07:28:00 GMT", None),
    ],
)
def test_a_429_is_rate_limiting_and_keeps_the_wait_the_endpoint_asked_for(header, seconds):
    error = ep._endpoint_error(SOURCE, _too_many(header))

    assert type(error) is ep.EndpointRateLimited
    assert error.retry_after_s == seconds


def test_the_message_says_to_wait_and_not_to_retry_at_once():
    message = str(ep._endpoint_error(SOURCE, _too_many("30")))

    assert message.startswith(f"{URL} answered 429 Too Many Requests.")
    assert "limiting how often this client may ask" in message
    assert "Retrying at once makes the limit last longer." in message


def test_a_rate_limited_answer_is_an_overload_to_an_agent():
    assert ep.EndpointRateLimited.code == "endpoint_overloaded"


def test_an_endpoint_that_answers_429_is_read_as_rate_limiting():
    server = FakeEndpoint((TOO_MANY, "text/plain", b"slow down"))
    try:
        with pytest.raises(ep.EndpointRateLimited) as raised:
            ep.fetch(EndpointSource(server.url))
    finally:
        server.close()

    assert raised.value.retry_after_s is None  # the fake sends no header


@pytest.fixture
def settings(monkeypatch, tmp_path):
    path = tmp_path / "endpoint.json"
    monkeypatch.setattr(ep, "_CONFIG_FILE", path)

    def write(**values: object) -> None:
        path.write_text(json.dumps(values))

    return write


def test_no_time_limit_is_sent_to_the_store_unless_one_is_named(settings):
    settings()

    assert ep.server_limit_field(CEILING_AND_A_BIT_S) == {}


def test_the_store_s_own_parameter_carries_the_wait_in_seconds(settings):
    settings(server_timeout_param=PARAM)

    assert ep.server_limit_field(CEILING_AND_A_BIT_S) == {PARAM: "310"}


def test_a_store_that_counts_milliseconds_is_given_milliseconds(settings):
    settings(server_timeout_param="maxQueryTimeMillis", server_timeout_unit="milliseconds")

    assert ep.server_limit_field(CEILING_AND_A_BIT_S) == {"maxQueryTimeMillis": "310000"}


def test_a_limit_is_never_rounded_down_to_nothing(settings):
    settings(server_timeout_param=PARAM)

    assert ep.server_limit_field(0.2) == {PARAM: "1"}


@pytest.mark.parametrize("name", ["", "   ", 5, None, ["timeout"]])
def test_a_parameter_name_that_is_not_a_name_sends_nothing(settings, name):
    settings(server_timeout_param=name)

    assert ep.server_limit_field(CEILING_AND_A_BIT_S) == {}


def test_the_limit_travels_with_every_kind_of_request(settings, monkeypatch):
    settings(server_timeout_param=PARAM)
    sent: list[bytes] = []

    def refuse(request, timeout=None):
        sent.append(request.data)
        raise urllib.error.URLError(OSError("stop here"))

    monkeypatch.setattr(ep._OPENER, "open", refuse)
    with pytest.raises(ep.EndpointError):
        ep.fetch(EndpointSource(URL, timeout=7.0))
    with pytest.raises(ep.EndpointError):
        ep.query(EndpointSource(URL), "ASK {}", 9.0)

    forms = [urllib.parse.parse_qs(body.decode()) for body in sent]
    assert [form[PARAM] for form in forms] == [["7"], ["9"]]
    assert all("query" in form for form in forms)
