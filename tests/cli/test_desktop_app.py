"""``ster.desktop_app``: the one program that is the window and, started with a flag, its own children."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from ster import compose, desktop_app, host_link
from ster.desktop import launcher


@pytest.fixture
def runs(monkeypatch):
    """Replace the launcher; each call is recorded as (program, folder, window)."""
    seen: list = []
    monkeypatch.setattr(
        launcher, "run", lambda program, folder, window: seen.append((program, folder, window))
    )
    return seen


def test_from_source_the_program_starts_itself_as_this_module_under_python(monkeypatch) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)

    assert desktop_app.program_command() == (sys.executable, "-m", "ster.desktop_app")


def test_a_built_app_starts_itself_as_its_own_executable(monkeypatch) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)

    assert desktop_app.program_command() == (sys.executable,)


def test_the_launcher_is_told_how_to_start_the_tui_and_the_server_that_serves_it(
    monkeypatch, runs
) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    window = object()

    desktop_app.run(Path("notes"), window)

    program, folder, shown = runs[0]
    assert program.tui_command == f'"{sys.executable}" "--tui"'
    assert program.serve_command == (sys.executable, "--serve-tui")
    assert program.link_variable == host_link.ENV
    assert (folder, shown) == (Path("notes"), window)


def test_with_no_flag_it_opens_a_native_window_on_the_home_folder(runs) -> None:
    from ster.desktop.window import NativeWindow

    desktop_app.main([])

    assert runs[0][1] == Path("~").expanduser()
    assert isinstance(runs[0][2], NativeWindow)


def test_the_smoke_flag_looks_instead_of_showing_a_window(runs) -> None:
    from ster.desktop.smoke import SmokeWindow

    desktop_app.main([desktop_app.SMOKE])

    assert isinstance(runs[0][2], SmokeWindow)


def test_the_serve_flag_serves_the_terminal_ui_with_the_rest_of_the_arguments(monkeypatch) -> None:
    from ster.desktop import tui_server

    served: list = []
    monkeypatch.setattr(tui_server, "main", served.append)

    desktop_app.main([desktop_app.SERVE_TUI, "folder", "4321", "the-tui"])

    assert served == [["folder", "4321", "the-tui"]]


def test_the_tui_flag_wires_ster_then_opens_the_file_chooser(monkeypatch) -> None:
    from ster.tui import _launch

    order: list = []
    monkeypatch.setattr(compose, "wire", lambda *a, **k: order.append("wire"))
    monkeypatch.setattr(_launch, "launch_file", lambda path, source: order.append((path, source)))

    desktop_app.main([desktop_app.TUI])

    assert order == ["wire", (None, "ontology")]


def test_the_terminal_ui_is_told_to_use_a_server_port_of_its_own(monkeypatch, runs) -> None:
    from ster import server_settings

    desktop_app.run(Path("notes"), object())

    assert runs[0][0].server_port_variable == server_settings.SERVER_PORT_ENV


def test_the_agent_page_flag_runs_the_agent_page_with_the_rest_of_the_arguments_regression(
    monkeypatch,
) -> None:
    # Root cause: a built app started "open the agent" as itself with "-m agent_app", which it took for no role and
    # answered by opening its window again.
    import agent_app.cli

    seen: list = []
    monkeypatch.setattr(agent_app.cli, "main", lambda argv: seen.append(list(argv)) or 0)

    with pytest.raises(SystemExit) as stopped:
        desktop_app.main(["--agent-page", "--project", "/p", "--port", "8781"])

    assert seen == [["--project", "/p", "--port", "8781"]]
    assert stopped.value.code == 0


def test_the_flag_a_built_app_starts_the_page_with_is_the_one_it_answers_to() -> None:
    from agent_app import launcher as agent_launcher

    assert agent_launcher.FROZEN_ROLE == desktop_app.AGENT_PAGE
