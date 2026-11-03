"""BDD step definitions for tests/features/tui/viewer_server_port.feature."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import api_server
from ster.tui import query
from ster.tui import viewer_server as front_end
from ster.viewer_server import ApiServerViewer

scenarios("../../features/tui/viewer_server_port.feature")

TAXONOMY = object()
FILE = Path("working.ttl")
CONTEXT = [Path("context.ttl")]
YES = "yes"
PORT = 9125
FIXED_STEP = 'an installed viewer server that is running "{running}" and serving "{serving}"'


class Recording:
    """A viewer server that says it runs and remembers what it was asked."""

    def __init__(self) -> None:
        self.asked: list[tuple] = []

    def address(self) -> tuple[str, int]:
        return ("http://127.0.0.1", 0)

    def bound_port(self) -> int | None:
        return None

    def is_running(self) -> bool:
        return True

    def is_serving(self) -> bool:
        return True

    def start_background(self, taxonomy, file_path=None, **options) -> bool:
        self.asked.append(("start", taxonomy, file_path))
        return True

    def push_taxonomy(self, taxonomy) -> None:
        self.asked.append(("push", taxonomy))

    def publish_working_file(self, taxonomy, file_path, context) -> None:
        self.asked.append(("publish", taxonomy, file_path, context))


class Fixed(Recording):
    def __init__(self, running: bool, serving: bool) -> None:
        super().__init__()
        self._running, self._serving = running, serving

    def is_running(self) -> bool:
        return self._running

    def is_serving(self) -> bool:
        return self._serving


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@given("no viewer server is installed")  # noqa: V103
def no_server() -> None:
    front_end.install(None)


@given(parsers.parse(FIXED_STEP))  # noqa: V103
def fixed_server(running: str, serving: str) -> None:
    front_end.install(Fixed(running == YES, serving == YES))


@given(parsers.parse("ster's own server is bound to port {port:d}"))  # noqa: V103
def real_server(monkeypatch: pytest.MonkeyPatch, port: int) -> None:
    monkeypatch.setattr(
        api_server, "_bg", api_server._Background(app=object(), port=port, running=True)
    )
    front_end.install(ApiServerViewer())


@given("an installed viewer server that records what it is asked")  # noqa: V103
def recording_server(ctx: dict[str, Any]) -> None:
    ctx["server"] = Recording()
    front_end.install(ctx["server"])


@given("ster's own server functions are watched")  # noqa: V103
def watched_server(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    ctx["server_calls"] = []
    calls = ctx["server_calls"]
    monkeypatch.setattr(
        api_server,
        "start_background",
        lambda taxonomy, path=None, **kw: calls.append(("start", path)),
    )
    monkeypatch.setattr(
        api_server,
        "publish_working_file",
        lambda tax, path, context: calls.append(("publish", path)),
    )
    monkeypatch.setattr(
        api_server, "_bg", api_server._Background(app=object(), port=PORT, running=True)
    )
    front_end.install(ApiServerViewer())


@when("the TUI asks whether the server is running")  # noqa: V103
def ask_running(ctx: dict[str, Any]) -> None:
    ctx["running"] = query.server_is_running()
    ctx["serving"] = query.server_is_serving()


@when("the TUI asks where the server listens")  # noqa: V103
def ask_address(ctx: dict[str, Any]) -> None:
    ctx["address"] = front_end.current().address()
    ctx["running"] = query.server_is_running()


@when("the TUI starts the server for a file and publishes its working file")  # noqa: V103
def start_and_publish() -> None:
    server = front_end.current()
    server.start_background(TAXONOMY, FILE)
    server.publish_working_file(TAXONOMY, FILE, CONTEXT)


@when("the TUI tries to start the server and to publish a working file")  # noqa: V103
def try_without_server(ctx: dict[str, Any]) -> None:
    server = front_end.current()
    ctx["started"] = server.start_background(TAXONOMY, FILE)
    ctx["pushed"] = (
        server.push_taxonomy(TAXONOMY),
        server.publish_working_file(TAXONOMY, FILE, CONTEXT),
    )
    ctx["port"] = server.bound_port()
    ctx["address"] = server.address()


@then("no server was started")  # noqa: V103
def nothing_started(ctx: dict[str, Any]) -> None:
    assert ctx["started"] is False
    assert ctx["pushed"] == (None, None)


@then("the TUI is told no port is bound")  # noqa: V103
def no_port(ctx: dict[str, Any]) -> None:
    assert ctx["port"] is None


@then("ster's server was asked to start for that file")  # noqa: V103
def real_start(ctx: dict[str, Any]) -> None:
    assert ("start", FILE) in ctx["server_calls"]


@then("ster's server was asked to publish that working file")  # noqa: V103
def real_publish(ctx: dict[str, Any]) -> None:
    assert ("publish", FILE) in ctx["server_calls"]


@then("ster's server reports the port it is bound to and whether it serves")  # noqa: V103
def real_state() -> None:
    server = front_end.current()
    assert (server.bound_port(), server.is_serving()) == (PORT, True)


@then("the TUI is told it is not running and not serving")  # noqa: V103
def told_nothing(ctx: dict[str, Any]) -> None:
    assert (ctx["running"], ctx["serving"]) == (False, False)


@then(parsers.parse('the TUI is told running "{running}" and serving "{serving}"'))  # noqa: V103
def told_state(ctx: dict[str, Any], running: str, serving: str) -> None:
    assert (ctx["running"], ctx["serving"]) == (running == YES, serving == YES)


@then(parsers.parse("the TUI is told port {port:d}"))  # noqa: V103
def told_port(ctx: dict[str, Any], port: int) -> None:
    assert ctx["address"][1] == port


@then("the TUI is told the server is running")  # noqa: V103
def told_running(ctx: dict[str, Any]) -> None:
    assert ctx["running"] is True


@then("the server was asked to start for that file")  # noqa: V103
def asked_to_start(ctx: dict[str, Any]) -> None:
    assert ("start", TAXONOMY, FILE) in ctx["server"].asked


@then("the server was asked to publish that working file")  # noqa: V103
def asked_to_publish(ctx: dict[str, Any]) -> None:
    assert ("publish", TAXONOMY, FILE, CONTEXT) in ctx["server"].asked
