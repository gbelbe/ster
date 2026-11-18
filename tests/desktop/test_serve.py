"""``ster.desktop.serve``: the socket in front of the shell, and what it refuses before it reads a byte."""

from __future__ import annotations

import http.client

import pytest

from ster.desktop import serve
from ster.desktop.shell import BAD_REQUEST, NO_CONTENT, NOT_FOUND
from tests.support.desktop_shell import HOME, state_of

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests


@pytest.fixture
def shell():
    running = serve.start(HOME)
    yield running
    running.stop()


def post(running, path: str, headers: dict[str, str], body: bytes = b"") -> int:
    port = int(running.page_url.split(":")[2].split("/")[0])
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request("POST", path, body=body, headers=headers)
        return connection.getresponse().status
    finally:
        connection.close()


@pytest.mark.parametrize(
    ("header", "length"),
    [(None, 0), ("0", 0), ("17", 17), (str(serve.MAX_BODY_BYTES), serve.MAX_BODY_BYTES)],
)
def test_a_declared_length_up_to_the_limit_is_read(header, length) -> None:
    assert serve._length_of(header) == length


@pytest.mark.parametrize(
    "header", ["abc", "-5", "1.5", "", " 3", "\u00b2", str(serve.MAX_BODY_BYTES + 1)]
)
def test_a_length_that_is_not_a_number_or_is_too_large_is_refused(header) -> None:
    assert serve._length_of(header) is None


def test_a_request_to_the_page_gets_the_page_and_a_post_gets_its_answer(shell) -> None:
    path = shell.open_url.split(":", 2)[2].split("/", 1)[1]
    body = b'{"url": "http://127.0.0.1:1/x", "label": "X"}'

    assert post(shell, "/" + path, {"Content-Length": str(len(body))}, body) == NO_CONTENT
    assert [t["label"] for t in state_of(shell)["tabs"]] == ["ster", "X"]


def test_a_content_length_that_is_not_a_number_is_a_bad_request(shell) -> None:
    path = "/" + shell.open_url.split(":", 2)[2].split("/", 1)[1]

    assert post(shell, path, {"Content-Length": "abc"}) == BAD_REQUEST
    assert len(state_of(shell)["tabs"]) == 1


def test_a_body_over_the_limit_is_a_bad_request_and_is_not_read(shell) -> None:
    path = "/" + shell.open_url.split(":", 2)[2].split("/", 1)[1]

    assert post(shell, path, {"Content-Length": str(serve.MAX_BODY_BYTES + 1)}) == BAD_REQUEST


def test_a_caller_without_the_secret_is_refused_before_its_body_is_read(shell) -> None:
    # The declared length is never sent: a server that tried to read it would hang until the timeout.
    assert post(shell, "/guess/open", {"Content-Length": "100"}) == NOT_FOUND
