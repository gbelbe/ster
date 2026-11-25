"""BDD step definitions for tests/features/desktop/app.feature: the real launcher around a fake window and a fake TUI process."""

from __future__ import annotations

import json
import signal
import sys
import types
from pathlib import Path
from typing import Any

import pytest
import typer
from pytest_bdd import given, parsers, scenarios, then, when
from typer.testing import CliRunner

from ster import compose, desktop_app, server_settings
from ster.desktop import launcher, serve, smoke, tui_process, tui_server, window
from tests.support.desktop_app import FakeTui, RecordingWindow, answers

scenarios("../../features/desktop/app.feature")

REAL_START = (
    tui_process.start
)  # the fixture below replaces the module's; the child-process scenarios want the real one
PROGRAM = launcher.Program("tui", ("serve",), "LINKS", "VIEWER_PORT")

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests


@pytest.fixture
def ctx(monkeypatch, tmp_path):
    tui = FakeTui()
    monkeypatch.setattr(tui_process, "start", tui.start)
    return {"tui": tui, "patch": monkeypatch, "dir": tmp_path}


@given(parsers.parse('the desktop app is started in the folder "{folder}"'))  # noqa: V103
def started_in(ctx: dict[str, Any], folder: str) -> None:
    ctx["window"] = RecordingWindow(ctx["tui"])
    launcher.run(PROGRAM, Path(folder), ctx["window"])


@given(parsers.parse('the desktop app is started and ster opens the "{label}" view meanwhile'))  # noqa: V103
def started_and_opens(ctx: dict[str, Any], label: str) -> None:
    ctx["window"] = RecordingWindow(ctx["tui"], opening=label)
    launcher.run(PROGRAM, Path("notes"), ctx["window"])


@given("the desktop app is started without a window")  # noqa: V103
def started_without_window(ctx: dict[str, Any]) -> None:
    ctx["said"], ctx["waited"] = [], []
    window = launcher.AddressOnly(ctx["said"].append, lambda: ctx["waited"].append(True))
    launcher.run(PROGRAM, Path("notes"), window)


@then(parsers.parse('the window is shown a page with the tab "{label}"'))  # noqa: V103
def page_has_tab(ctx: dict[str, Any], label: str) -> None:
    assert ctx["window"].tabs == [label]
    assert ctx["window"].title == launcher.TITLE


@then(parsers.parse('the terminal UI was started in the folder "{folder}"'))  # noqa: V103
def tui_started_in(ctx: dict[str, Any], folder: str) -> None:
    assert ctx["tui"].started_in == [Path(folder)]


@then(parsers.parse('the window showed the tabs "{labels}"'))  # noqa: V103
def window_showed(ctx: dict[str, Any], labels: str) -> None:
    assert ctx["window"].tabs == labels.split(", ")


@then("the terminal UI is stopped")  # noqa: V103
def tui_stopped(ctx: dict[str, Any]) -> None:
    assert ctx["tui"].stopped is True


@then("the page no longer answers")  # noqa: V103
def page_gone(ctx: dict[str, Any]) -> None:
    assert answers(ctx["window"].page_url + "tabs") is False


@then("the person is told where the page is")  # noqa: V103
def told_where(ctx: dict[str, Any]) -> None:
    assert len(ctx["said"]) == 1
    assert ctx["said"][0].startswith(f"{launcher.TITLE} is served at http://127.0.0.1:")


@then("the app keeps serving until it is interrupted")  # noqa: V103
def keeps_serving(ctx: dict[str, Any]) -> None:
    assert ctx["waited"] == [True]


# ── the pieces around the use case: the child process, the native window, the server, the command ──


@pytest.fixture
def child(monkeypatch):
    """Replace the child process the app starts; it records what it was given and whether it was ended."""
    spawned: dict[str, Any] = {"ended": False}

    class Child:
        returncode = None

        def poll(self):
            return None

        def terminate(self) -> None:
            spawned["ended"] = True

        def wait(self) -> None:
            return None

    def popen(command, env, creationflags):
        spawned.update(command=command, env=env, creationflags=creationflags)
        return Child()

    monkeypatch.setattr(tui_process.subprocess, "Popen", popen)
    return spawned


@given("the terminal UI's server will answer")  # noqa: V103
def server_answers(monkeypatch) -> None:
    monkeypatch.setattr(tui_process, "_answers", lambda url: True)


@given("the terminal UI's server will not answer")  # noqa: V103
def server_silent(monkeypatch) -> None:
    monkeypatch.setattr(tui_process, "READY_TIMEOUT_SECONDS", 0.0)
    monkeypatch.setattr(tui_process, "_answers", lambda url: False)


@when(parsers.parse('the app starts the terminal UI in the folder "{folder}" on port {port:d}'))  # noqa: V103
def start_tui(ctx: dict[str, Any], child: dict, folder: str, port: int) -> None:
    ctx["child"] = child
    try:
        ctx["running"] = REAL_START(
            ("the-program", "--serve-tui"),
            "the-tui",
            Path(folder),
            port,
            {"LINKS": "http://page/open"},
        )
    except tui_process.TuiDidNotStart as refused:
        ctx["refused"] = refused


@then(  # noqa: V103  # pytest-bdd calls it
    parsers.parse(
        'the child process serves "{command}" in "{folder}" on port {port:d} with the link address in its environment'
    )
)
def child_serves(ctx: dict[str, Any], command: str, folder: str, port: int) -> None:
    assert ctx["child"]["command"] == ["the-program", "--serve-tui", folder, str(port), command]
    assert ctx["child"]["env"]["LINKS"] == "http://page/open"


@then("stopping the terminal UI ends the child process")  # noqa: V103
def stopping_ends(ctx: dict[str, Any]) -> None:
    ctx["running"].stop()
    assert ctx["child"]["ended"] is True


@then("the app is told the terminal UI did not start")  # noqa: V103
def not_started(ctx: dict[str, Any]) -> None:
    assert "refused" in ctx


@then("the child process was ended")  # noqa: V103
def child_ended(ctx: dict[str, Any]) -> None:
    assert ctx["child"]["ended"] is True


@when(parsers.parse('the native window is asked to show "{url}" titled "{title}"'))  # noqa: V103
def native_window(ctx: dict[str, Any], monkeypatch, url: str, title: str) -> None:
    ctx["web"] = []
    web = types.SimpleNamespace(
        create_window=lambda *args, **kwargs: ctx["web"].append(("create", args, kwargs)),
        start=lambda: ctx["web"].append(("start",)),
    )
    monkeypatch.setitem(sys.modules, "webview", web)
    window.NativeWindow().show(url, title)
    ctx["asked"] = (url, title)


@then("the web view opens a window on that page and starts")  # noqa: V103
def web_view_opened(ctx: dict[str, Any]) -> None:
    url, title = ctx["asked"]
    assert [entry[0] for entry in ctx["web"]] == ["create", "start"]
    assert ctx["web"][0][1] == (title, url)


@when(  # noqa: V103  # pytest-bdd calls it
    parsers.parse(
        'the terminal UI server is started for the folder "{folder}" on port {port:d} with the command "{command}"'
    )
)
def start_server(ctx: dict[str, Any], folder: str, port: int, command: str) -> None:
    served: dict[str, Any] = {}

    class Server:
        def __init__(self, given, **options) -> None:
            served.update(command=given, options=options, folder=Path.cwd().name)

        def serve(self) -> None:
            served["serving"] = True

    ctx["patch"].setitem(sys.modules, "textual_serve.server", types.SimpleNamespace(Server=Server))
    (ctx["dir"] / folder).mkdir()
    ctx["patch"].chdir(ctx["dir"])
    tui_server.main([str(ctx["dir"] / folder), str(port), command])
    ctx["served"] = served


@then(  # noqa: V103  # pytest-bdd calls it
    parsers.parse(
        'textual-serve serves "{command}" on port {port:d} from the folder "{folder}" with the right-click menu left to the terminal UI'
    )
)
def textual_serve_serves(ctx: dict[str, Any], command: str, port: int, folder: str) -> None:
    served = ctx["served"]
    assert (served["command"], served["options"]["port"], served["folder"]) == (
        command,
        port,
        folder,
    )
    assert served["serving"] is True
    assert tui_server.NO_BROWSER_MENU in (
        served["options"]["templates_path"] / tui_server.PAGE
    ).read_text(encoding="utf-8")


@when(parsers.parse("the person runs `ster desktop {arguments}`"))  # noqa: V103
def run_command(ctx: dict[str, Any], monkeypatch, arguments: str) -> None:
    ctx["runs"] = []
    monkeypatch.setattr(
        desktop_app, "run", lambda folder, shown: ctx["runs"].append((folder, shown))
    )
    app = typer.Typer()
    app.command("other")(lambda: None)
    compose.register_desktop(app)
    CliRunner().invoke(app, ["desktop", *arguments.split()])


@then(parsers.parse('the app is run on the folder "{folder}" with a native window'))  # noqa: V103
def run_with_window(ctx: dict[str, Any], folder: str) -> None:
    assert ctx["runs"][0][0] == Path(folder)
    assert isinstance(ctx["runs"][0][1], window.NativeWindow)


@then(parsers.parse('the app is run on the folder "{folder}" with no window'))  # noqa: V103
def run_without_window(ctx: dict[str, Any], folder: str) -> None:
    assert ctx["runs"][0][0] == Path(folder)
    assert isinstance(ctx["runs"][0][1], launcher.AddressOnly)


# ── the smoke check, the program's flags, the launcher's shutdown and the ster entry ──


@given("a window page whose first tab is a terminal UI that answers")  # noqa: V103
def page_with_answering_tui(ctx: dict[str, Any]) -> None:
    ctx["tui_server"] = serve.start("http://127.0.0.1:1/")
    ctx["page"] = serve.start(ctx["tui_server"].page_url + "tabs")
    ctx["home"] = ctx["tui_server"].page_url + "tabs"
    ctx["close"] = [ctx["page"].stop, ctx["tui_server"].stop]


@given("a view that cannot be loaded")  # noqa: V103
def broken_view(ctx: dict[str, Any], monkeypatch) -> None:
    class Broken:
        name = "graph"

        def load(self):
            raise ImportError("no module named viz_graph")

    monkeypatch.setattr(smoke, "entry_points", lambda group: [Broken()])
    ctx["page"] = types.SimpleNamespace(page_url="http://127.0.0.1:1/never-fetched/")
    ctx["close"] = []


@when("the smoke window looks at the app")  # noqa: V103
def smoke_looks(ctx: dict[str, Any]) -> None:
    ctx["said"] = []
    try:
        smoke.SmokeWindow(ctx["said"].append).show(ctx["page"].page_url, launcher.TITLE)
    except smoke.SmokeFailed as failed:
        ctx["failed"] = str(failed)
    for stop in ctx["close"]:
        stop()


@then("it says the app serves its page and its terminal UI")  # noqa: V103
def smoke_says(ctx: dict[str, Any]) -> None:
    assert ctx["said"] == ["smoke ok: ster serves its page and its terminal UI"]


@then("the check fails naming the view")  # noqa: V103
def smoke_fails(ctx: dict[str, Any]) -> None:
    assert "view graph: ImportError" in ctx["failed"]


@then("the app sees that the terminal UI answers")  # noqa: V103
def app_sees_answer(ctx: dict[str, Any]) -> None:
    try:
        assert tui_process._answers(ctx["home"]) is True
    finally:
        for stop in ctx["close"]:
            stop()


@when(parsers.parse('the program is started with the flag "{flag}"'))  # noqa: V103
def program_with_flag(ctx: dict[str, Any], monkeypatch, flag: str) -> None:
    _run_program(ctx, monkeypatch, [flag])


@when("the program is started with no flag")  # noqa: V103
def program_with_no_flag(ctx: dict[str, Any], monkeypatch) -> None:
    _run_program(ctx, monkeypatch, [])


def _run_program(ctx: dict[str, Any], monkeypatch, argv: list[str]) -> None:
    from ster.tui import _launch

    ctx["did"] = []
    monkeypatch.setattr(tui_server, "main", lambda rest: ctx["did"].append(("serve", rest)))
    monkeypatch.setattr(compose, "wire", lambda *a, **k: ctx["did"].append("wire"))
    monkeypatch.setattr(
        _launch, "launch_file", lambda path, source: ctx["did"].append(("tui", source))
    )
    monkeypatch.setattr(
        desktop_app, "run", lambda folder, shown: ctx["did"].append(("window", type(shown)))
    )
    desktop_app.main(argv + (["f", "1", "c"] if argv == [desktop_app.SERVE_TUI] else []))


@then("it serves the terminal UI")  # noqa: V103
def program_serves(ctx: dict[str, Any]) -> None:
    assert ctx["did"] == [("serve", ["f", "1", "c"])]


@then("it wires ster and opens the terminal UI")  # noqa: V103
def program_tui(ctx: dict[str, Any]) -> None:
    assert ctx["did"][-2:] == ["wire", ("tui", "ontology")]


@then("it runs the smoke window")  # noqa: V103
def program_smoke(ctx: dict[str, Any]) -> None:
    assert ctx["did"][-1] == ("window", smoke.SmokeWindow)


@then("it opens the native window")  # noqa: V103
def program_window(ctx: dict[str, Any]) -> None:
    assert ctx["did"][-1] == ("window", window.NativeWindow)


@given("the program is a built app")  # noqa: V103
def built_app(monkeypatch) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)


@then("it starts its children with its own executable")  # noqa: V103
def own_executable() -> None:
    assert desktop_app.program_command() == (sys.executable,)


@when("a terminate signal reaches the launcher")  # noqa: V103
def terminate(ctx: dict[str, Any]) -> None:
    try:
        launcher._end_on_terminate(signal.SIGTERM, None)
    except SystemExit as leaving:
        ctx["exit_code"] = leaving.code


@then("the launcher exits cleanly")  # noqa: V103
def exits_cleanly(ctx: dict[str, Any]) -> None:
    assert ctx["exit_code"] == 0


@when("the app waits with no window")  # noqa: V103
def waits(ctx: dict[str, Any], monkeypatch) -> None:
    class Event:
        def wait(self) -> str:
            return "blocked"

    monkeypatch.setattr(launcher.threading, "Event", Event)
    ctx["waited"] = launcher.forever()


@then("it blocks on an event nothing sets")  # noqa: V103
def blocks(ctx: dict[str, Any]) -> None:
    assert ctx["waited"] == "blocked"


@when("the ster command line starts")  # noqa: V103
def ster_starts(ctx: dict[str, Any], monkeypatch) -> None:
    from ster import cli

    ctx["registered"] = []
    monkeypatch.setattr(compose, "wire", lambda *a, **k: None)
    monkeypatch.setattr(compose, "register_desktop", lambda app: ctx["registered"].append(app))
    monkeypatch.setattr(cli, "main", lambda: None)
    compose.main()


@then("it can run `ster desktop`")  # noqa: V103
def ster_desktop(ctx: dict[str, Any]) -> None:
    from ster import cli

    assert ctx["registered"] == [cli.app]


# ── the viewer server's own port ──


@then("the terminal UI was given a viewer-server port that is not the one it is served on")  # noqa: V103
def viewer_port_of_its_own(ctx: dict[str, Any]) -> None:
    tui = ctx["tui"]
    viewer = int(tui.environment["VIEWER_PORT"])
    assert 0 < viewer < server_settings.MAX_PORT
    assert viewer != tui.port


@given(parsers.parse("a saved viewer-server port of {port:d}"))  # noqa: V103
def saved_viewer_port(ctx: dict[str, Any], port: int) -> None:
    file = ctx["dir"] / "server_config.json"
    file.write_text(json.dumps({"port": port}))
    ctx["patch"].setattr(server_settings, "_SERVER_CONFIG_FILE", file)
    ctx["patch"].delenv(server_settings.SERVER_PORT_ENV, raising=False)


@when(parsers.parse("the environment names the viewer-server port {port:d}"))  # noqa: V103
def environment_port(ctx: dict[str, Any], port: int) -> None:
    ctx["patch"].setenv(server_settings.SERVER_PORT_ENV, str(port))


@when(parsers.parse('the environment names the viewer-server port "{text}"'))  # noqa: V103
def environment_not_a_port(ctx: dict[str, Any], text: str) -> None:
    ctx["patch"].setenv(server_settings.SERVER_PORT_ENV, text)


@then(parsers.parse("the server settings answer port {port:d}"))  # noqa: V103
def settings_answer(port: int) -> None:
    assert server_settings.configured_server()[1] == port


@when("the agent page's start command is asked for")  # noqa: V103
def agent_command_asked(ctx: dict[str, Any]) -> None:
    from agent_app import launcher as agent_launcher  # noqa: PLC0415

    ctx["agent_command"] = agent_launcher.page_command()


@then("it is the app itself with the agent-page flag")  # noqa: V103
def agent_command_is_the_app(ctx: dict[str, Any]) -> None:
    assert ctx["agent_command"] == [sys.executable, desktop_app.AGENT_PAGE]


@when(parsers.parse('the app is started with the agent-page flag and the project "{project}"'))  # noqa: V103
def started_as_agent_page(ctx: dict[str, Any], project: str) -> None:
    import agent_app.cli  # noqa: PLC0415

    ctx["agent_args"], ctx["window_opened"] = [], []
    ctx["patch"].setattr(
        agent_app.cli, "main", lambda argv: ctx["agent_args"].append(list(argv)) or 0
    )
    ctx["patch"].setattr(launcher, "run", lambda *a: ctx["window_opened"].append(a))
    with pytest.raises(SystemExit):
        desktop_app.main([desktop_app.AGENT_PAGE, "--project", project])


@then(parsers.parse('the agent page ran for the project "{project}"'))  # noqa: V103
def agent_page_ran(ctx: dict[str, Any], project: str) -> None:
    assert ctx["agent_args"] == [["--project", project]]


@then("no window was opened")  # noqa: V103
def no_window_opened(ctx: dict[str, Any]) -> None:
    assert ctx["window_opened"] == []
