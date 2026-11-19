"""``ster.compose`` is the one place that chooses the adapters; ``main`` wires them and then runs the commands."""

from __future__ import annotations

import pytest

from ster import compose, host_link, link_opener, server_app
from ster.browser import SystemBrowser
from ster.cli import _editor
from ster.git.activity import GitActivity
from ster.plugins import talk_to_graph
from ster.store.graphs import StoreGraphs
from ster.store.repository import FileRepository
from ster.tui import file_activity, graphs, repository, viewer_server
from ster.tui import view_catalog as views
from ster.tui.launcher import TuiEditor
from ster.view_catalog import ApiViews
from ster.viewer_server import ApiServerViewer


def _unwire(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every slot empty; monkeypatch puts each back as it was once the test is over."""
    for module, name in (
        (server_app, "_loader"),
        (link_opener, "_opener"),
        (talk_to_graph, "_vocabulary"),
        (talk_to_graph, "_endpoint"),
        (_editor, "_installed"),
        (repository, "_installed"),
        (graphs, "_installed"),
        (file_activity, "_installed"),
        (views, "_installed"),
        (viewer_server, "_installed"),
    ):
        monkeypatch.setattr(module, name, None)


def test_wiring_installs_a_real_adapter_in_every_slot(monkeypatch) -> None:
    _unwire(monkeypatch)
    compose.wire()

    assert isinstance(viewer_server.current(), ApiServerViewer)
    assert isinstance(views.current(), ApiViews)
    assert isinstance(repository.current(), FileRepository)
    assert isinstance(graphs.current(), StoreGraphs)
    assert isinstance(file_activity.current(), GitActivity)
    assert isinstance(_editor.current(), TuiEditor)
    assert talk_to_graph._vocabulary is compose.file_vocabulary  # noqa: SLF001  # what the root installed
    assert talk_to_graph._endpoint is compose.mcp_endpoint  # noqa: SLF001
    assert server_app._loader is compose.load_server_app  # noqa: SLF001


def test_the_viewer_server_can_be_replaced_and_the_catalog_follows_it(monkeypatch) -> None:
    _unwire(monkeypatch)
    mine = ApiServerViewer()

    compose.wire(mine)

    assert viewer_server.current() is mine


def test_wiring_can_leave_the_web_app_out(monkeypatch) -> None:
    _unwire(monkeypatch)
    compose.wire(web_app=False)

    assert server_app._loader is None  # noqa: SLF001


def test_main_wires_before_it_runs_the_command_line(monkeypatch) -> None:
    _unwire(monkeypatch)
    order: list[str] = []
    monkeypatch.setattr(compose, "wire", lambda *a, **k: order.append("wire"))
    monkeypatch.setattr("ster.cli.main", lambda: order.append("run"))

    compose.main()

    assert order == ["wire", "run"]


def test_the_mcp_endpoint_is_the_servers_own_address_and_token(monkeypatch, tmp_path) -> None:
    from ster import server_settings

    monkeypatch.setattr(server_settings, "_TOKEN_FILE", tmp_path / "api_token")
    monkeypatch.setattr(server_settings, "_SERVER_CONFIG_FILE", tmp_path / "server_config.json")
    server_settings.save_token("tok")
    server_settings.save_server_config("http://127.0.0.1", 9999)

    assert compose.mcp_endpoint() == ("http://127.0.0.1:9999/mcp", "tok")


def test_links_open_in_the_system_browser_unless_a_window_asks_for_them(monkeypatch) -> None:
    _unwire(monkeypatch)
    monkeypatch.delenv(host_link.ENV, raising=False)

    compose.wire()

    assert isinstance(link_opener.current(), SystemBrowser)


def test_links_go_to_the_desktop_window_when_it_gave_an_address(monkeypatch) -> None:
    _unwire(monkeypatch)
    monkeypatch.setenv(host_link.ENV, "http://127.0.0.1:9/secret/open")

    compose.wire()

    assert isinstance(link_opener.current(), host_link.HostLink)


def test_an_address_that_is_not_local_is_ignored(monkeypatch) -> None:
    _unwire(monkeypatch)
    monkeypatch.setenv(host_link.ENV, "http://example.org/open")

    compose.wire()

    assert isinstance(link_opener.current(), SystemBrowser)


def _desktop_command(monkeypatch) -> tuple:
    """`ster desktop` on a throwaway app, with the app's run replaced; returns (the CLI app, what run was given)."""
    import typer

    from ster import desktop_app

    runs: list = []
    monkeypatch.setattr(desktop_app, "run", lambda folder, window: runs.append((folder, window)))
    app = typer.Typer()
    app.command("other")(lambda: None)
    compose.register_desktop(app)
    return app, runs


def test_ster_desktop_with_no_window_only_says_where_the_page_is(monkeypatch, tmp_path) -> None:
    from typer.testing import CliRunner

    from ster.desktop import launcher

    app, runs = _desktop_command(monkeypatch)

    result = CliRunner().invoke(app, ["desktop", str(tmp_path), "--no-window"])

    assert result.exit_code == 0
    assert runs[0][0] == tmp_path
    assert isinstance(runs[0][1], launcher.AddressOnly)


def test_ster_desktop_opens_a_native_window_on_the_home_folder_by_default(monkeypatch) -> None:
    from pathlib import Path

    from typer.testing import CliRunner

    from ster.desktop.window import NativeWindow

    app, runs = _desktop_command(monkeypatch)

    CliRunner().invoke(app, ["desktop"])

    assert runs[0][0] == Path.home()
    assert isinstance(runs[0][1], NativeWindow)
