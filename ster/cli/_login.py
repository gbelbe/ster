"""The login and password for ``--endpoint`` commands, resolved the way ``curl`` and ``docker login`` do.

The password is never a command-line value, which would stay in the shell history and the process list. It
comes, in this order, from standard input (``--password-stdin``), the ``STER_ENDPOINT_PASSWORD`` variable, what
ster remembered for the endpoint, or a hidden prompt in a terminal.
"""

from __future__ import annotations

import getpass
import os
import sys
from typing import Final

from .. import endpoint_credentials as credentials

PASSWORD_ENV: Final = "STER_ENDPOINT_PASSWORD"  # noqa: S105  # the name of a variable, not a password


class LoginError(Exception):
    """The login cannot be completed from what the command was given; the message says what to add."""


def resolve_login(shown: str, user: str | None, *, password_stdin: bool) -> tuple[str | None, str]:
    """The ``(login, password)`` to send to the endpoint *shown*; ``(None, "")`` for none.

    Without *user*, the login remembered for the endpoint is used if there is one. With it, the password comes
    from the first of standard input, the environment, the remembered one (same login), or a hidden prompt.
    """
    if user is None:
        if password_stdin:
            raise LoginError("--password-stdin needs --user.")
        remembered = credentials.saved(shown)
        return remembered if remembered else (None, "")
    return user, _password(shown, user, password_stdin)


def _password(shown: str, user: str, password_stdin: bool) -> str:
    if password_stdin:
        return _from_stdin()
    from_env = os.environ.get(PASSWORD_ENV)
    if from_env:
        return from_env
    remembered = credentials.saved(shown)
    if remembered and remembered[0] == user:
        return remembered[1]
    if sys.stdin.isatty():
        return getpass.getpass(f"Password for {user}: ")
    raise LoginError(
        f"A password is needed for {user}: use --password-stdin, set {PASSWORD_ENV}, "
        "or run in a terminal to be asked."
    )


def _from_stdin() -> str:
    line = sys.stdin.readline().rstrip("\r\n")
    if not line:
        raise LoginError("--password-stdin read an empty password.")
    return line
