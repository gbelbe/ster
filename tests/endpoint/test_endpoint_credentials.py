"""The login and password kept for a SPARQL endpoint, and how they become a Basic header."""

from __future__ import annotations

import base64
import os
import stat
import subprocess
from pathlib import Path

import pytest

from ster import endpoint_credentials as creds
from ster import sparql_endpoint as ep
from tests.support.fake_endpoint import DEAD_ENDPOINT

ENDPOINT_CREDENTIALS_JSON = "endpoint_credentials.json"
BASIC = "Basic "
ALICE = "alice"
S3CRET = "s3cret"
AUTHORIZATION = "Authorization"
HEADERS = "headers"

OWNER_ONLY = 0o600
URL_A = "https://a.example/sparql"
URL_B = "https://b.example/sparql"
EMPTY_ANSWER = b"@prefix ex: <https://example.org/e#> .\n"


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / ENDPOINT_CREDENTIALS_JSON
    monkeypatch.setattr(creds, "_FILE", path)
    return path


# ── the header ────────────────────────────────────────────────────────────────


def test_basic_value_is_base64_of_login_colon_password():
    expected = BASIC + base64.b64encode(b"alice:s3cret").decode()
    assert creds.basic_value(ALICE, S3CRET) == expected


def test_basic_value_keeps_a_colon_in_the_password():
    token = creds.basic_value(ALICE, "a:b").removeprefix(BASIC)
    assert base64.b64decode(token) == b"alice:a:b"


def test_basic_value_encodes_non_ascii_as_utf8():
    token = creds.basic_value("zoé", "pässword").removeprefix(BASIC)
    assert base64.b64decode(token).decode() == "zoé:pässword"


# ── the file ──────────────────────────────────────────────────────────────────


def test_saved_of_a_missing_file_is_none(store):
    assert creds.saved(URL_A) is None


def test_remember_then_saved_round_trips(store):
    creds.remember(URL_A, ALICE, S3CRET)
    assert creds.saved(URL_A) == (ALICE, S3CRET)


def test_remembering_a_second_endpoint_keeps_the_first(store):
    creds.remember(URL_A, ALICE, "one")
    creds.remember(URL_B, "bob", "two")
    assert creds.saved(URL_A) == (ALICE, "one") and creds.saved(URL_B) == ("bob", "two")


def test_remembering_again_replaces_the_password(store):
    creds.remember(URL_A, ALICE, "old")
    creds.remember(URL_A, ALICE, "new")
    assert creds.saved(URL_A) == (ALICE, "new")


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")
def test_file_is_readable_by_its_owner_only(store):
    creds.remember(URL_A, ALICE, S3CRET)
    assert stat.S_IMODE(store.stat().st_mode) == OWNER_ONLY


@pytest.mark.parametrize(
    "stored",
    ["not json", "[]", '{"https://a.example/sparql": "x"}', '{"https://a.example/sparql": ["a"]}'],
)
def test_saved_of_a_corrupt_file_is_none(store, stored):
    store.write_text(stored)
    assert creds.saved(URL_A) is None


def test_remember_in_an_unwritable_place_is_silent(tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("")
    monkeypatch.setattr(creds, "_FILE", blocker / ENDPOINT_CREDENTIALS_JSON)
    creds.remember(URL_A, ALICE, S3CRET)  # must not raise


def test_the_file_lives_outside_any_git_checkout():
    # The secrets file must never be inside the repository, so it cannot be committed.
    repo = Path(__file__).resolve().parents[2]
    default = Path.home() / ".config" / "ster" / ENDPOINT_CREDENTIALS_JSON
    assert repo not in default.parents


def _git_ignores(name: str) -> bool:
    """Whether the ignore rules match *name*, even for a file git already tracks (``--no-index``)."""
    root = Path(__file__).resolve().parents[2]
    command = ["git", "check-ignore", "--no-index", "-q", name]
    return subprocess.run(command, cwd=root, check=False).returncode == 0


def test_the_data_file_is_gitignored_but_the_module_that_reads_it_is_not_regression():
    """Root cause: the rule was ``endpoint_credentials*``, which also matched
    ``ster/endpoint_credentials.py``. Git never recorded the module, so the PR that added it
    imported a file the repository did not have. The rule names the data file, exactly.
    """
    assert _git_ignores(ENDPOINT_CREDENTIALS_JSON)
    assert not _git_ignores("ster/endpoint_credentials.py")


# ── the source ────────────────────────────────────────────────────────────────


def test_source_hides_the_password_from_repr_and_shown():
    source = ep.EndpointSource(URL_A, login=ALICE, password=S3CRET)
    assert S3CRET not in repr(source) and S3CRET not in source.shown


def test_login_with_a_colon_is_refused():
    with pytest.raises(ep.EndpointError):
        ep.EndpointSource(URL_A, login="a:b", password="x")


def test_endpoint_receives_basic_auth(serve, store):
    server = serve()
    ep.load(ep.EndpointSource(server.url, login=ALICE, password=S3CRET))
    sent = server.requests[0][HEADERS][AUTHORIZATION]
    assert sent == creds.basic_value(ALICE, S3CRET)


def test_endpoint_receives_no_authorization_without_login(serve, store):
    server = serve()
    ep.load(ep.EndpointSource(server.url))
    assert AUTHORIZATION not in server.requests[0][HEADERS]


def test_explicit_authorization_header_wins_over_login(serve, store):
    server = serve()
    ep.load(
        ep.EndpointSource(
            server.url, login=ALICE, password=S3CRET, headers=((AUTHORIZATION, "Bearer t"),)
        )
    )
    assert server.requests[0][HEADERS][AUTHORIZATION] == "Bearer t"


def test_select_receives_basic_auth(serve, store):
    server = serve((200, "application/sparql-results+json", b'{"results":{"bindings":[]}}'))
    ep.select(ep.EndpointSource(server.url, login=ALICE, password=S3CRET), "SELECT * {}", 5)
    assert server.requests[0][HEADERS][AUTHORIZATION] == creds.basic_value(ALICE, S3CRET)


def test_credentials_are_remembered_after_a_load_that_worked(serve, store):
    server = serve()
    ep.load(ep.EndpointSource(server.url, login=ALICE, password=S3CRET))
    assert creds.saved(ep.display_url(server.url)) == (ALICE, S3CRET)


def test_credentials_are_not_remembered_when_the_endpoint_answers_nothing(serve, store):
    server = serve((200, "text/turtle", EMPTY_ANSWER))
    ep.load(ep.EndpointSource(server.url, login=ALICE, password=S3CRET))
    assert creds.saved(ep.display_url(server.url)) is None


def test_rejected_login_is_not_remembered_regression(serve, store):
    # Root cause to avoid: saving on submit rather than on a successful load would
    # keep a wrong password that the endpoint refused.
    server = serve((401, "text/plain", b"no"))
    with pytest.raises(ep.EndpointError) as caught:
        ep.load(ep.EndpointSource(server.url, login=ALICE, password="wrong"))
    assert creds.saved(ep.display_url(server.url)) is None
    assert "wrong" not in str(caught.value)


def test_unreachable_endpoint_error_never_contains_the_password(store):
    with pytest.raises(ep.EndpointError) as caught:
        ep.load(ep.EndpointSource(DEAD_ENDPOINT, login=ALICE, password=S3CRET))
    assert S3CRET not in str(caught.value)
