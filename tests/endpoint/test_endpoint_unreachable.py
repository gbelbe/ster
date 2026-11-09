"""An endpoint nothing answers is named within seconds, apart from one that is only slow or that errs."""

from __future__ import annotations

import json
import socket
import ssl
import urllib.error
from types import SimpleNamespace

import pytest

from ster import endpoint_advice, endpoint_probe
from ster import sparql_endpoint as ep
from tests.support.fake_endpoint import DEAD_ENDPOINT, TTL, FakeEndpoint

URL = "https://e.example/sparql"
SOURCE = ep.EndpointSource(URL, timeout=7.0)
ASKED = "ASK {}"  # the cheap question a load starts with: it reads no data
ASK_THEN_READ = 2  # the cheap question, then the read
UNAVAILABLE = 503
STEP_TEXT = f"Checking that the endpoint answers (up to {endpoint_probe.PROBE_TIMEOUT_S:g} s)"


def _connect_timeout() -> urllib.error.URLError:
    return urllib.error.URLError(TimeoutError("timed out"))


def test_no_connection_within_the_wait_is_unreachable_and_says_what_to_check():
    error = ep._endpoint_error(SOURCE, _connect_timeout())

    assert type(error) is ep.EndpointUnreachable
    assert str(error) == (
        f"Could not reach {URL}: nothing answered the connection within 7 s. Check: "
        "that this computer is on the network that can reach it (the company network, or the VPN); "
        "that no firewall or proxy blocks it; the address (host, port, http or https)."
    )


def test_the_wait_the_caller_applied_is_the_one_named():
    assert "within 3 s." in str(ep._endpoint_error(SOURCE, _connect_timeout(), 3.0))


def test_an_unknown_host_is_unreachable_and_gives_the_reason():
    gone = urllib.error.URLError(socket.gaierror(8, "nodename nor servname provided"))

    error = ep._endpoint_error(SOURCE, gone)

    assert type(error) is ep.EndpointUnreachable
    assert "the host name could not be found" in str(error)


def test_a_refused_connection_is_unreachable():
    with pytest.raises(ep.EndpointUnreachable, match="Could not reach"):
        ep.fetch(ep.EndpointSource(DEAD_ENDPOINT))


def test_a_server_that_connects_then_stays_silent_is_slow_not_unreachable():
    error = ep._endpoint_error(SOURCE, TimeoutError("timed out"))

    assert type(error) is ep.EndpointTimeout
    assert str(error) == f"{URL} did not answer within 7 s. {endpoint_advice.slow()}"


def test_a_certificate_problem_is_not_called_unreachable():
    bad = urllib.error.URLError(ssl.SSLCertVerificationError("self-signed certificate"))

    assert type(ep._endpoint_error(SOURCE, bad)) is ep.EndpointError


def test_the_connection_check_raises_when_the_connect_times_out(monkeypatch):
    def hang(*_args, **_kwargs):
        raise _connect_timeout()

    monkeypatch.setattr(ep._OPENER, "open", hang)

    with pytest.raises(ep.EndpointUnreachable, match="within 15 s"):
        endpoint_probe.check_connection(SOURCE)


def _answering() -> FakeEndpoint:
    def reply(query: str):
        if query == ASKED:
            return 200, "application/sparql-results+json", json.dumps({"boolean": True}).encode()
        return 200, "text/turtle", TTL

    return FakeEndpoint(reply)


@pytest.mark.parametrize("live", [True, False])
def test_the_loader_gives_up_on_a_dead_endpoint_before_reading_anything(live):
    heard: list[tuple[int, str]] = []
    load = ep.loader_for(ep.EndpointSource(DEAD_ENDPOINT, live=live))

    with pytest.raises(ep.EndpointUnreachable):
        load(lambda percent, text: heard.append((percent, text)))

    assert heard == [(2, STEP_TEXT)]


def test_the_loader_asks_a_cheap_question_before_it_reads():
    server = _answering()
    try:
        ep.loader_for(ep.EndpointSource(server.url))(None)
    finally:
        server.close()

    assert [request["query"] for request in server.requests][0] == ASKED
    assert len(server.requests) == ASK_THEN_READ


def test_the_loader_names_a_server_error_of_the_connection_check():
    server = FakeEndpoint((UNAVAILABLE, "text/plain", b"service unavailable"))
    try:
        with pytest.raises(ep.EndpointServerError, match=str(UNAVAILABLE)) as caught:
            ep.loader_for(ep.EndpointSource(server.url))(None)
    finally:
        server.close()

    assert caught.value.status == UNAVAILABLE


def test_the_loader_does_not_check_a_saved_copy_that_is_read_from_disk(monkeypatch):
    checked: list[str] = []
    monkeypatch.setattr(ep, "_confirm_reachable", lambda *_a: checked.append("asked"))
    monkeypatch.setattr(ep, "load", lambda *_a: (_ for _ in ()).throw(RuntimeError("stop")))
    saved = ep.EndpointSource(URL, saved=SimpleNamespace())  # type: ignore[arg-type]

    with pytest.raises(RuntimeError, match="stop"):
        ep.loader_for(saved)(None)

    assert checked == []
