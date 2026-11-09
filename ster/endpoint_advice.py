"""What to tell the reader when an endpoint cannot be reached or answers badly: what happened, and what to check.

A failure to connect has several different causes (a name that does not resolve, a port nobody listens on, a network
that leads nowhere, a firewall that swallows the connection) and each has its own thing to look at. Saying only
"could not reach" leaves the reader to guess which. This module only words the cause; it reads no network and
imports nothing of ster.
"""

from __future__ import annotations

import errno
import socket
from typing import Final

_NO_ROUTE: Final = frozenset({errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN})
_NOT_FOUND: Final = 404
_TOO_MANY_REQUESTS: Final = 429
_UNAUTHORIZED: Final = (401, 403)
_FIRST_SERVER_ERROR: Final = 500

ON_THE_NETWORK: Final = (
    "that this computer is on the network that can reach it (the company network, or the VPN)"
)
RIGHT_ADDRESS: Final = "the address (host, port, http or https)"


def _checks(*items: str) -> str:
    return " Check: " + "; ".join(items) + "."


def unreachable(reason: object, waited: float) -> str:
    """Why no connection was made (*reason* is what the socket raised), and what to check."""
    if isinstance(reason, TimeoutError):
        return f"nothing answered the connection within {waited:g} s." + _checks(
            ON_THE_NETWORK, "that no firewall or proxy blocks it", RIGHT_ADDRESS
        )
    if isinstance(reason, socket.gaierror):
        return "the host name could not be found." + _checks(
            "the spelling of the host name",
            "that you are on the company network or VPN if the name is internal",
        )
    if isinstance(reason, ConnectionRefusedError):
        return "the connection was refused: nothing is listening on that port." + _checks(
            "the port number", "that the SPARQL server is running", "http or https"
        )
    if isinstance(reason, OSError) and reason.errno in _NO_ROUTE:
        return "there is no route to the host." + _checks(ON_THE_NETWORK, "that the network is up")
    return f"{reason}." + _checks(RIGHT_ADDRESS, ON_THE_NETWORK)


def slow() -> str:
    """What to do about an endpoint that is there but answers late."""
    return "It is reachable but slow or busy: try again in a moment, or ask for less."


def dropped() -> str:
    """What to do about a connection that was cut before the answer was complete."""
    return "The connection dropped: try again; if it keeps happening, check the network or VPN."


def refused(status: int) -> str:
    """What to check for an HTTP *status* the endpoint answered with; empty when there is nothing to add."""
    if status in _UNAUTHORIZED:
        return (
            "Check the login and password (--user), or send credentials with "
            "--header 'Authorization: …'."
        )
    if status == _NOT_FOUND:
        return (
            "Check the path: the host answers, but not at this address "
            "(a GraphDB endpoint looks like https://host/repositories/<name>)."
        )
    if status == _TOO_MANY_REQUESTS:
        return (
            "The endpoint is limiting how often this client may ask: wait as long as it says (Retry-After) "
            "before asking again, and ask one question at a time. Retrying at once makes the limit last longer."
        )
    if status >= _FIRST_SERVER_ERROR:
        return (
            "The server itself failed, which ster cannot fix: try again later, "
            "or tell whoever runs it."
        )
    return ""
