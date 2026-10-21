"""The login for --endpoint commands: where the password comes from, in what order, and what is never shown."""

from __future__ import annotations

import io

import pytest
from typer.testing import CliRunner

from ster import endpoint_credentials as credentials
from ster.cli import _endpoint, _login, app
from ster.cli._exit import ExitCode
from ster.sparql_endpoint import EndpointSource

URL = "https://graph.example.org/sparql"
SECRET = "s3cret-value"


class _Stdin(io.StringIO):
    def __init__(self, text: str = "", *, tty: bool = False) -> None:
        super().__init__(text)
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty


@pytest.fixture
def terminal(monkeypatch):
    """No terminal, no environment password, nothing remembered; a test turns on what it needs."""
    monkeypatch.delenv(_login.PASSWORD_ENV, raising=False)
    monkeypatch.setattr("sys.stdin", _Stdin())
    monkeypatch.setattr(
        "getpass.getpass", lambda *_a, **_k: pytest.fail("a hidden prompt was not expected")
    )


def _asked(monkeypatch, reply: str) -> list[str]:
    prompts: list[str] = []
    monkeypatch.setattr("sys.stdin", _Stdin(tty=True))
    monkeypatch.setattr("getpass.getpass", lambda prompt="": prompts.append(prompt) or reply)
    return prompts


def test_explicit_user_with_password_stdin_reads_one_line(terminal, monkeypatch):
    monkeypatch.setattr("sys.stdin", _Stdin(f"{SECRET}\nsecond line\n"))

    assert _login.resolve_login(URL, "registry", password_stdin=True) == ("registry", SECRET)


def test_password_environment_variable_is_used_without_a_terminal(terminal, monkeypatch):
    monkeypatch.setenv(_login.PASSWORD_ENV, SECRET)

    assert _login.resolve_login(URL, "registry", password_stdin=False) == ("registry", SECRET)


def test_saved_credentials_are_used_when_no_user_is_given(terminal):
    credentials.remember(URL, "registry", SECRET)

    assert _login.resolve_login(URL, None, password_stdin=False) == ("registry", SECRET)


def test_no_user_and_nothing_saved_means_no_login(terminal):
    assert _login.resolve_login(URL, None, password_stdin=False) == (None, "")


def test_saved_password_is_used_for_the_same_user_only(terminal, monkeypatch):
    credentials.remember(URL, "registry", SECRET)
    prompts = _asked(monkeypatch, "other-password")

    assert _login.resolve_login(URL, "registry", password_stdin=False) == ("registry", SECRET)
    assert _login.resolve_login(URL, "someone", password_stdin=False) == (
        "someone",
        "other-password",
    )
    assert prompts == ["Password for someone: "]


def test_prompt_is_hidden_and_asked_once_in_a_terminal(terminal, monkeypatch):
    prompts = _asked(monkeypatch, SECRET)

    assert _login.resolve_login(URL, "registry", password_stdin=False) == ("registry", SECRET)
    assert len(prompts) == 1


def test_no_terminal_and_no_password_raises_instead_of_prompting(terminal):
    with pytest.raises(_login.LoginError, match="password is needed"):
        _login.resolve_login(URL, "registry", password_stdin=False)


def test_stdin_beats_environment_beats_saved_beats_prompt(terminal, monkeypatch):
    credentials.remember(URL, "registry", "from-saved")
    prompts = _asked(monkeypatch, "from-prompt")
    assert _login.resolve_login(URL, "registry", password_stdin=False)[1] == "from-saved"

    monkeypatch.setenv(_login.PASSWORD_ENV, "from-env")
    assert _login.resolve_login(URL, "registry", password_stdin=False)[1] == "from-env"

    monkeypatch.setattr("sys.stdin", _Stdin("from-stdin\n", tty=True))
    assert _login.resolve_login(URL, "registry", password_stdin=True)[1] == "from-stdin"
    assert prompts == []


def test_empty_stdin_is_an_error(terminal, monkeypatch):
    monkeypatch.setattr("sys.stdin", _Stdin("\n"))

    with pytest.raises(_login.LoginError, match="empty"):
        _login.resolve_login(URL, "registry", password_stdin=True)


def test_password_stdin_without_user_is_a_usage_error(terminal):
    with pytest.raises(_login.LoginError, match="needs --user"):
        _login.resolve_login(URL, None, password_stdin=True)


@pytest.mark.parametrize("stdin", ["", "\n"])
def test_password_never_appears_in_the_error_messages(terminal, monkeypatch, stdin):
    monkeypatch.setenv(_login.PASSWORD_ENV, SECRET)
    monkeypatch.setattr("sys.stdin", _Stdin(stdin))
    with pytest.raises(_login.LoginError) as raised:
        _login.resolve_login(URL, None, password_stdin=True)
    assert SECRET not in str(raised.value)


def test_with_login_signs_the_source_in(terminal, monkeypatch):
    monkeypatch.setenv(_login.PASSWORD_ENV, SECRET)

    signed = _endpoint.with_login(EndpointSource(URL), "registry", password_stdin=False)

    assert (signed.login, signed.password) == ("registry", SECRET)
    assert SECRET not in repr(signed)


def test_with_login_exits_with_a_usage_error_when_no_password_can_be_had(terminal, capsys):
    import typer

    with pytest.raises(typer.Exit) as raised:
        _endpoint.with_login(EndpointSource(URL), "registry", password_stdin=False)

    assert raised.value.exit_code == ExitCode.USAGE
    assert "password is needed" in capsys.readouterr().err


# ── the commands that take it ─────────────────────────────────────────────────


def test_inspect_accepts_user_and_sends_basic_authorization(terminal, monkeypatch):
    seen: list[EndpointSource] = []
    monkeypatch.setattr("ster.cli._inspect_cmd._endpoint.inspect_endpoint", seen.append)
    monkeypatch.setenv(_login.PASSWORD_ENV, SECRET)

    result = CliRunner().invoke(app, ["inspect", URL, "--user", "registry"])

    assert result.exit_code == 0, result.output
    assert seen[0].request_headers()[-1][0] == "Authorization"
    assert seen[0].request_headers()[-1][1].startswith("Basic ")


def test_show_endpoint_accepts_user_and_sends_basic_authorization(terminal, monkeypatch):
    seen: list[EndpointSource] = []
    monkeypatch.setattr(
        "ster.cli._commands_edit._endpoint.show", lambda source, *_a, **_k: seen.append(source)
    )
    monkeypatch.setenv(_login.PASSWORD_ENV, SECRET)

    result = CliRunner().invoke(app, ["show", "--endpoint", URL, "-u", "registry", "--plain"])

    assert result.exit_code == 0, result.output
    assert (seen[0].login, seen[0].password) == ("registry", SECRET)


def test_the_address_may_not_carry_a_password(terminal):
    result = CliRunner().invoke(app, ["inspect", "https://registry:secret@example.org/sparql"])

    assert result.exit_code == ExitCode.USAGE
    assert "secret" not in result.output
