"""Unit tests for server config persistence (load/save URL+port)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster import server_settings
from ster.api_server import load_server_config
from ster.server_settings import save_server_config
from ster.viz_vowl import API_PORT

ENVIRONMENT_PORT = 54321
SAVED_PORT = 9000
_CONFIG_FILE = Path.home() / ".config" / "ster" / "server_config.json"


@pytest.fixture(autouse=True)
def _clean_config(tmp_path, monkeypatch):
    """Redirect config file to a temp dir for each test."""

    fake = tmp_path / "server_config.json"
    monkeypatch.setattr(server_settings, "_SERVER_CONFIG_FILE", fake)
    monkeypatch.delenv(server_settings.SERVER_PORT_ENV, raising=False)
    monkeypatch.delenv(server_settings.SERVER_URL_ENV, raising=False)
    yield fake


def test_load_defaults_when_no_file():
    url, port = load_server_config()
    assert url == "http://127.0.0.1"
    assert port == 8765


def test_default_url_is_localhost():
    url, _ = load_server_config()
    assert url == "http://127.0.0.1"


def test_default_port_equals_api_port_constant():
    _, port = load_server_config()
    assert port == API_PORT


def test_save_and_reload_url():
    save_server_config("http://192.168.1.10", 8765)
    url, _ = load_server_config()
    assert url == "http://192.168.1.10"


def test_save_and_reload_port():
    save_server_config("http://127.0.0.1", 9000)
    _, port = load_server_config()
    assert port == 9000


def test_port_saved_as_int():
    save_server_config("http://127.0.0.1", 9000)
    _, port = load_server_config()
    assert isinstance(port, int)


@pytest.mark.parametrize("text", ["", "not-a-port", "0", "-5", "65536", "80.5"])
def test_an_environment_port_that_is_not_a_port_is_ignored(monkeypatch, text):
    save_server_config("http://127.0.0.1", SAVED_PORT)
    monkeypatch.setenv(server_settings.SERVER_PORT_ENV, text)

    assert load_server_config()[1] == SAVED_PORT


def test_an_environment_port_wins_over_the_saved_one(monkeypatch):
    save_server_config("http://127.0.0.1", SAVED_PORT)
    monkeypatch.setenv(server_settings.SERVER_PORT_ENV, str(ENVIRONMENT_PORT))

    assert load_server_config()[1] == ENVIRONMENT_PORT


@pytest.mark.parametrize("port", ["1", "65535"])
def test_the_ends_of_the_port_range_are_ports(monkeypatch, port):
    monkeypatch.setenv(server_settings.SERVER_PORT_ENV, port)

    assert load_server_config()[1] == int(port)


def test_an_environment_url_wins_over_the_saved_one(monkeypatch):
    save_server_config("http://192.168.1.10", SAVED_PORT)
    monkeypatch.setenv(server_settings.SERVER_URL_ENV, "http://127.0.0.2")

    assert load_server_config()[0] == "http://127.0.0.2"


def test_with_no_environment_the_saved_url_is_used(monkeypatch):
    save_server_config("http://192.168.1.10", SAVED_PORT)
    monkeypatch.delenv(server_settings.SERVER_URL_ENV, raising=False)

    assert load_server_config()[0] == "http://192.168.1.10"
