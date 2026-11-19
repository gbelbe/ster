"""``ster.desktop.tui_server``: textual-serve's page with the browser's right-click menu off, served on the port asked for."""

from __future__ import annotations

import os
import sys
import types

import pytest

from ster.desktop import tui_server

PORT = 4321
UTF8 = "utf-8"

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests


def test_the_page_keeps_the_stock_content_and_turns_the_browser_menu_off() -> None:
    folder = tui_server.templates_without_browser_menu()

    page = (folder / tui_server.PAGE).read_text(encoding=UTF8)
    assert tui_server.NO_BROWSER_MENU in page
    assert page.index(tui_server.NO_BROWSER_MENU) < page.rindex("</body>")
    assert "{{ config.static.url }}" in page  # still textual-serve's own template


def test_main_serves_the_command_from_the_folder_on_the_port(monkeypatch, tmp_path) -> None:
    served: dict = {}

    class FakeServer:
        def __init__(self, command, **options) -> None:
            served.update(command=command, options=options, folder=os.getcwd())

        def serve(self) -> None:
            served["serving"] = True

    monkeypatch.setitem(
        sys.modules, "textual_serve.server", types.SimpleNamespace(Server=FakeServer)
    )
    monkeypatch.chdir(tmp_path)
    start = os.getcwd()

    tui_server.main([str(tmp_path), str(PORT), "the-tui"])

    os.chdir(start)
    assert served["command"] == "the-tui"
    assert served["serving"] is True
    options = served["options"]
    assert options["host"] == "127.0.0.1"
    assert options["port"] == PORT
    assert options["title"] == "ster"
    assert options["templates_path"].is_dir()


def test_the_page_is_the_stock_one_with_the_script_before_the_end_of_the_body(
    monkeypatch, tmp_path
) -> None:
    package = tmp_path / "textual_serve"
    (package / "templates").mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / "templates" / tui_server.PAGE).write_text("<body>é</body>", encoding=UTF8)
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "textual_serve", raising=False)

    folder = tui_server.templates_without_browser_menu()

    assert (folder / tui_server.PAGE).read_text(encoding=UTF8) == (
        f"<body>é{tui_server.NO_BROWSER_MENU}\n</body>"
    )
    assert folder.name.startswith("ster-serve-")
