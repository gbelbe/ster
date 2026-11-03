"""The JSON-RPC envelope of the MCP server: what a malformed request is told, and what a call is handed."""

from __future__ import annotations

import threading
import time

import pytest

from ster import mcp_context as mc
from ster import mcp_server as ms
from ster.model import Taxonomy

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

TOKEN_META = "com.adeo/token-usage"
ID_NO_METHOD, ID_UNKNOWN, ID_BAD_PARAMS, BOTH_STARTED = 7, 8, 9, 2
ERROR, MESSAGE, METHOD, PARAMS, LIST = "error", "message", "method", "params", "tools/list"


def test_a_request_that_is_not_an_object_is_refused_with_no_id():
    reply = ms.handle_message(["x"], Taxonomy())

    assert reply == {
        "jsonrpc": "2.0",
        "id": None,
        ERROR: {"code": ms.INVALID_REQUEST, MESSAGE: "Request must be a JSON object."},
    }


def test_a_request_with_no_method_is_refused_under_its_own_id():
    reply = ms.handle_message({"id": ID_NO_METHOD}, Taxonomy())

    assert reply["id"] == ID_NO_METHOD
    assert reply[ERROR] == {"code": ms.INVALID_REQUEST, MESSAGE: "Missing method."}


def test_an_unknown_method_is_named():
    reply = ms.handle_message({"id": ID_UNKNOWN, METHOD: "tools/nope"}, Taxonomy())

    assert reply["id"] == ID_UNKNOWN
    assert reply[ERROR] == {"code": ms.METHOD_NOT_FOUND, MESSAGE: "Unknown method: tools/nope"}


@pytest.mark.parametrize(PARAMS, [[], "", 3])
def test_params_that_are_not_an_object_are_refused_under_the_id_of_the_request(params):
    reply = ms.handle_message({"id": ID_BAD_PARAMS, METHOD: LIST, PARAMS: params}, Taxonomy())

    assert reply["id"] == ID_BAD_PARAMS
    assert reply[ERROR] == {"code": ms.INVALID_PARAMS, MESSAGE: "params must be an object."}


def test_a_notification_takes_no_reply():
    assert ms.handle_message({METHOD: "notifications/initialized"}, Taxonomy()) is None


def test_the_reply_carries_the_id_of_the_request(monkeypatch):
    monkeypatch.setitem(ms._METHODS, LIST, lambda *_a: {"seen": True})

    reply = ms.handle_message({"id": "abc", METHOD: LIST}, Taxonomy())

    assert reply == {"jsonrpc": "2.0", "id": "abc", "result": {"seen": True}}


def test_the_token_usage_a_client_reports_reaches_the_call(monkeypatch):
    seen = {}
    monkeypatch.setitem(ms._METHODS, LIST, lambda _p, _t, call: seen.update(call=call) or {})
    usage = {"input_tokens": 3, "output_tokens": 4}

    ms.handle_message({"id": 1, METHOD: LIST, PARAMS: {"_meta": {TOKEN_META: usage}}}, Taxonomy())

    assert seen["call"].token_usage == {
        "input_tokens": 3,
        "output_tokens": 4,
        "estimated": False,
        "source": "provider",
    }


def test_a_call_with_no_token_usage_has_none(monkeypatch):
    seen = {}
    monkeypatch.setitem(ms._METHODS, LIST, lambda _p, _t, call: seen.update(call=call) or {})

    ms.handle_message({"id": 1, METHOD: LIST}, Taxonomy())

    assert seen["call"].token_usage is None


def test_the_overview_is_asked_in_english_unless_told_otherwise(monkeypatch):
    asked = []
    monkeypatch.setattr(ms.ctx, "overview", lambda _tax, lang: asked.append(lang) or {})

    ms._tool_get_overview(Taxonomy(), ms.CallContext(), {})
    ms._tool_get_overview(Taxonomy(), ms.CallContext(), {"lang": "fr"})

    assert asked == ["en", "fr"]


def test_two_graphs_asked_for_their_vocabulary_at_once_each_get_their_own(monkeypatch):
    both_started = threading.Event()
    started = []
    lock = threading.Lock()

    def remember(taxonomy):
        with lock:
            started.append(taxonomy)
            if len(started) == BOTH_STARTED:
                both_started.set()
        both_started.wait(timeout=2)
        return {"of": id(taxonomy)}

    monkeypatch.setattr(mc, "_remember_vocabulary", remember)
    first, second = Taxonomy(), Taxonomy()
    answers = {}

    def ask(name, taxonomy):
        answers[name] = mc.vocabulary(taxonomy)

    began = time.monotonic()
    threads = [
        threading.Thread(target=ask, args=("first", first)),
        threading.Thread(target=ask, args=("second", second)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)

    assert answers == {"first": {"of": id(first)}, "second": {"of": id(second)}}
    # one flight per graph: the second did not wait for the first (which would have waited out its 2 s)
    assert time.monotonic() - began < 1.0
