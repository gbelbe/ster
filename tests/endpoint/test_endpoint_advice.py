"""Each way an endpoint fails says what happened and what to check, in words for the person who opened it."""

from __future__ import annotations

import errno
import socket

import pytest

from ster import endpoint_advice

HTTP_NOT_FOUND = 404
HTTP_BAD_REQUEST = 400
HTTP_UNAVAILABLE = 503
WAITED = 12.0


def test_a_silent_host_points_at_the_network_a_firewall_and_the_address():
    text = endpoint_advice.unreachable(TimeoutError("timed out"), WAITED)

    assert text == (
        "nothing answered the connection within 12 s. Check: "
        "that this computer is on the network that can reach it (the company network, or the VPN); "
        "that no firewall or proxy blocks it; the address (host, port, http or https)."
    )


def test_a_name_that_does_not_resolve_points_at_the_spelling_and_the_vpn():
    text = endpoint_advice.unreachable(socket.gaierror(8, "no such host"), WAITED)

    assert text == (
        "the host name could not be found. Check: the spelling of the host name; "
        "that you are on the company network or VPN if the name is internal."
    )


def test_a_refused_connection_says_nothing_listens_and_points_at_the_port():
    text = endpoint_advice.unreachable(ConnectionRefusedError(errno.ECONNREFUSED, "no"), WAITED)

    assert text == (
        "the connection was refused: nothing is listening on that port. Check: "
        "the port number; that the SPARQL server is running; http or https."
    )


@pytest.mark.parametrize("code", [errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN])
def test_no_route_to_the_host_points_at_the_network(code):
    text = endpoint_advice.unreachable(OSError(code, "unreachable"), WAITED)

    assert text.startswith("there is no route to the host. Check: ")
    assert text.endswith("; that the network is up.")


def test_any_other_failure_keeps_its_own_words_and_gives_the_general_checks():
    text = endpoint_advice.unreachable(OSError(errno.EPERM, "denied"), WAITED)

    assert text.startswith("[Errno 1] denied. Check: the address (host, port, http or https); ")


def test_a_refused_login_points_at_the_login_and_the_header():
    for status in (401, 403):
        assert endpoint_advice.refused(status) == (
            "Check the login and password (--user), or send credentials with "
            "--header 'Authorization: …'."
        )


def test_an_unknown_path_points_at_the_address_form_of_a_repository():
    assert "https://host/repositories/<name>" in endpoint_advice.refused(HTTP_NOT_FOUND)


def test_a_server_error_says_it_is_not_ster_s_to_fix():
    assert endpoint_advice.refused(HTTP_UNAVAILABLE).startswith("The server itself failed")
    assert endpoint_advice.refused(500) == endpoint_advice.refused(599)


def test_a_status_with_nothing_to_add_adds_nothing():
    assert endpoint_advice.refused(HTTP_BAD_REQUEST) == ""
    assert endpoint_advice.refused(499) == ""


def test_a_slow_and_a_dropped_endpoint_are_told_apart():
    assert endpoint_advice.slow().startswith("It is reachable but slow")
    assert endpoint_advice.dropped().startswith("The connection dropped")
