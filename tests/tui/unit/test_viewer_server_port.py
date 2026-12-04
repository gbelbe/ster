"""The viewer server port: what the TUI may ask of the local server, and what stands in for it.

The TUI depends on :class:`~ster.core.ports.ViewerServer` only. The real adapter delegates to
``ster.api_server``; a front-end started without one gets a server that is not there.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ster import api_server, server_settings
from ster.tui import viewer_server as front_end
from ster.viewer_server import ApiServerViewer

PORT = 9123
URL = "http://127.0.0.1"
TAXONOMY = object()
FILE = Path("a.ttl")


class Recorder:
    """A stand-in server that remembers what it was asked, to see the adapter delegate."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def address(self):
        self.calls.append(("address",))
        return (URL, PORT)

    def bound_port(self):
        return PORT

    def is_running(self):
        return True

    def is_serving(self):
        return True

    def start_background(self, taxonomy, file_path=None, **options):
        self.calls.append(("start", taxonomy, file_path, options))
        return True

    def push_taxonomy(self, taxonomy):
        self.calls.append(("push", taxonomy))

    def publish_session(self, taxonomy, file_path, context):
        self.calls.append(("publish", taxonomy, file_path, context))


def test_without_a_server_installed_nothing_is_running_or_served() -> None:
    front_end.install(None)
    server = front_end.current()

    assert (server.is_running(), server.is_serving(), server.bound_port()) == (False, False, None)


def test_without_a_server_a_start_does_not_start_and_a_push_goes_nowhere() -> None:
    front_end.install(None)
    server = front_end.current()

    assert server.start_background(TAXONOMY, FILE, fallback_ports=2) is False
    assert server.push_taxonomy(TAXONOMY) is None
    assert server.publish_session(TAXONOMY, FILE, []) is None


def test_without_a_server_the_address_is_the_configured_one(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(server_settings, "_SERVER_CONFIG_FILE", tmp_path / "c.json")
    server_settings.save_server_config(URL, PORT)
    front_end.install(None)

    assert front_end.current().address() == (URL, PORT)


def test_an_installed_server_is_the_one_the_front_end_gets() -> None:
    mine = Recorder()
    front_end.install(mine)

    assert front_end.current() is mine


def test_installing_none_goes_back_to_having_no_server() -> None:
    front_end.install(Recorder())
    front_end.install(None)

    assert isinstance(front_end.current(), front_end.NoViewerServer)


def test_the_adapter_answers_with_the_servers_own_state(monkeypatch) -> None:
    monkeypatch.setattr(api_server, "load_server_config", lambda: (URL, PORT))
    monkeypatch.setattr(api_server, "bound_port", lambda: PORT)
    monkeypatch.setattr(api_server, "is_running", lambda: True)
    monkeypatch.setattr(api_server, "is_serving", lambda: False)
    adapter = ApiServerViewer()

    assert adapter.address() == (URL, PORT)
    assert (adapter.bound_port(), adapter.is_running(), adapter.is_serving()) == (PORT, True, False)


def test_the_adapter_passes_a_start_and_its_options_through(monkeypatch) -> None:
    seen = {}

    def start(taxonomy, file_path=None, **options):
        seen.update(taxonomy=taxonomy, file_path=file_path, **options)
        return True

    monkeypatch.setattr(api_server, "start_background", start)

    started = ApiServerViewer().start_background(TAXONOMY, FILE, fallback_ports=3)

    assert started is True
    assert seen == {"taxonomy": TAXONOMY, "file_path": FILE, "fallback_ports": 3}


@pytest.mark.parametrize("name", ["push_taxonomy", "publish_session"])
def test_the_adapter_passes_a_push_and_a_publish_through(monkeypatch, name) -> None:
    seen = []
    monkeypatch.setattr(api_server, name, lambda *args: seen.append(args))
    adapter = ApiServerViewer()

    if name == "push_taxonomy":
        adapter.push_taxonomy(TAXONOMY)
        expected = [(TAXONOMY, ())]
    else:
        adapter.publish_session(TAXONOMY, FILE, [FILE])
        expected = [(TAXONOMY, FILE, [FILE])]

    assert seen == expected


def test_the_adapter_hands_the_changed_files_of_a_reload_to_the_server(monkeypatch) -> None:
    seen = []
    monkeypatch.setattr(api_server, "push_taxonomy", lambda *args: seen.append(args))

    ApiServerViewer().push_taxonomy(TAXONOMY, ["onto.ttl"])

    assert seen == [(TAXONOMY, ["onto.ttl"])]
