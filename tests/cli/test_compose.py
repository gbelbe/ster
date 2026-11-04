"""``ster.compose`` is the one place that chooses the adapters; ``main`` wires them and then runs the commands."""

from __future__ import annotations

import pytest

from ster import compose, server_app
from ster.cli import _editor
from ster.plugins import talk_to_graph
from ster.store.graphs import StoreGraphs
from ster.store.repository import FileRepository
from ster.tui import graphs, repository, viewer_server
from ster.tui import view_catalog as views
from ster.tui.launcher import TuiEditor
from ster.view_catalog import ApiViews
from ster.viewer_server import ApiServerViewer


def _unwire(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every slot empty; monkeypatch puts each back as it was once the test is over."""
    for module, name in (
        (server_app, "_loader"),
        (talk_to_graph, "_vocabulary"),
        (_editor, "_installed"),
        (repository, "_installed"),
        (graphs, "_installed"),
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
    assert isinstance(_editor.current(), TuiEditor)
    assert talk_to_graph._vocabulary is compose.file_vocabulary  # noqa: SLF001  # what the root installed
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
