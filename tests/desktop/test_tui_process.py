"""``ster.desktop.tui_process``: the child that serves the terminal UI, and waiting until it answers."""

from __future__ import annotations

import pytest

from ster.desktop import tui_process
from ster.desktop.tui_process import TuiDidNotStart

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

MANY = 5
OPEN_URL = "http://127.0.0.1:1/secret/open"
LINKS = {"STER_OPEN_URL": OPEN_URL}
SERVE = ("the-program", "--serve-tui")


class FakeChild:
    def __init__(self, exits_with: int | None = None) -> None:
        self.returncode = exits_with
        self.terminated = False
        self.waited = False

    def poll(self):
        return self.returncode

    def terminate(self) -> None:
        self.terminated = True

    def wait(self) -> None:
        self.waited = True


@pytest.fixture
def spawn(monkeypatch):
    """Replace the child process; record how it was started."""
    spawned: dict = {}

    def popen(command, env, creationflags):
        spawned.update(command=command, env=env, creationflags=creationflags)
        return spawned.setdefault("child", FakeChild(spawned.get("exits_with")))

    monkeypatch.setattr(tui_process.subprocess, "Popen", popen)
    return spawned


def test_the_child_is_the_serve_command_given_with_the_command_in_the_folder(
    spawn, monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr(tui_process, "_answers", lambda url: True)

    running = tui_process.start(SERVE, "the-tui", tmp_path, 4321, LINKS)

    assert spawn["command"] == [*SERVE, str(tmp_path), "4321", "the-tui"]
    assert running.url == "http://127.0.0.1:4321"


def test_the_child_gets_the_environment_it_was_given_on_top_of_ours(
    spawn, monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr(tui_process, "_answers", lambda url: True)

    tui_process.start(SERVE, "the-tui", tmp_path, 1, LINKS)

    assert spawn["env"]["STER_OPEN_URL"] == OPEN_URL


@pytest.mark.parametrize(
    ("platform", "flags"), [("win32", 0x08000000), ("darwin", 0), ("linux", 0)]
)
def test_only_on_windows_the_child_is_started_without_a_console_window_regression(
    spawn, monkeypatch, tmp_path, platform, flags
) -> None:
    # Root cause: the child (a program of its own) was started with no flags, so Windows opened a console
    # window for it beside the app's window. CREATE_NO_WINDOW (0x08000000) hides it; elsewhere there is none.
    monkeypatch.setattr(tui_process, "_answers", lambda url: True)
    monkeypatch.setattr(tui_process.sys, "platform", platform)

    tui_process.start(SERVE, "the-tui", tmp_path, 1, LINKS)

    assert spawn["creationflags"] == flags


def test_stopping_terminates_the_child_and_waits_for_it(spawn, monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(tui_process, "_answers", lambda url: True)
    running = tui_process.start(SERVE, "the-tui", tmp_path, 1, LINKS)

    running.stop()

    assert (spawn["child"].terminated, spawn["child"].waited) == (True, True)


def test_it_waits_until_the_child_answers(spawn, monkeypatch, tmp_path) -> None:
    answers = iter([False, False, True])
    monkeypatch.setattr(tui_process, "_answers", lambda url: next(answers))
    monkeypatch.setattr(tui_process, "POLL_SECONDS", 0)

    assert tui_process.start(SERVE, "the-tui", tmp_path, 1, LINKS).url.endswith(":1")


def test_a_child_that_exits_is_reported_with_its_code_and_is_cleaned_up(
    spawn, monkeypatch, tmp_path
) -> None:
    spawn["exits_with"] = 3
    monkeypatch.setattr(tui_process, "_answers", lambda url: False)

    with pytest.raises(TuiDidNotStart, match="code 3"):
        tui_process.start(SERVE, "the-tui", tmp_path, 1, LINKS)

    assert spawn["child"].terminated


def test_a_child_that_never_answers_is_reported_and_stopped(spawn, monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(tui_process, "_answers", lambda url: False)
    monkeypatch.setattr(tui_process, "READY_TIMEOUT_SECONDS", 0)

    with pytest.raises(TuiDidNotStart, match="did not answer at http://127.0.0.1:7"):
        tui_process.start(SERVE, "the-tui", tmp_path, 7, LINKS)

    assert spawn["child"].terminated


def test_a_free_port_is_one_that_can_be_listened_on() -> None:
    import socket

    port = tui_process.free_ports(1)[0]

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", port))


def test_nothing_listening_means_not_answering() -> None:
    assert tui_process._answers(f"http://127.0.0.1:{tui_process.free_ports(1)[0]}") is False


def test_a_listening_server_answers() -> None:
    from ster.desktop import serve

    running = serve.start("http://127.0.0.1:1/")
    try:
        assert tui_process._answers(running.page_url + "tabs") is True
    finally:
        running.stop()


class Clock:
    """A clock the test moves: ``sleep`` advances it, and every sleep is recorded."""

    def __init__(self) -> None:
        self.now = 100.0
        self.slept: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    fake = Clock()
    monkeypatch.setattr(tui_process.time, "monotonic", fake.monotonic)
    monkeypatch.setattr(tui_process.time, "sleep", fake.sleep)
    monkeypatch.setattr(tui_process, "READY_TIMEOUT_SECONDS", 1.0)
    monkeypatch.setattr(tui_process, "POLL_SECONDS", 0.25)
    return fake


def test_a_child_that_answers_at_once_is_not_waited_for(clock, monkeypatch) -> None:
    monkeypatch.setattr(tui_process, "_answers", lambda url: True)

    tui_process._wait_until_ready(FakeChild(), "http://x")

    assert clock.slept == []


def test_it_polls_every_interval_until_the_deadline_then_gives_up(clock, monkeypatch) -> None:
    asked: list[str] = []
    monkeypatch.setattr(tui_process, "_answers", lambda url: asked.append(url) or False)

    with pytest.raises(TuiDidNotStart, match="did not answer at http://x"):
        tui_process._wait_until_ready(FakeChild(), "http://x")

    assert clock.slept == [0.25, 0.25, 0.25, 0.25]
    assert asked == ["http://x"] * 4


def test_a_child_that_exits_while_waited_for_is_reported_before_it_is_asked(
    clock, monkeypatch
) -> None:
    asked: list[str] = []
    monkeypatch.setattr(tui_process, "_answers", lambda url: asked.append(url) or True)

    with pytest.raises(TuiDidNotStart, match="code 0"):
        tui_process._wait_until_ready(FakeChild(exits_with=0), "http://x")

    assert asked == []


def test_asking_whether_it_answers_waits_one_timeout_and_closes_the_answer(monkeypatch) -> None:
    calls: list = []

    class Answer:
        def close(self) -> None:
            calls.append("closed")

    def urlopen(url, timeout):
        calls.append((url, timeout))
        return Answer()

    monkeypatch.setattr(tui_process.urllib.request, "urlopen", urlopen)

    assert tui_process._answers("http://x") is True
    assert calls == [("http://x", tui_process.ANSWER_TIMEOUT_SECONDS), "closed"]


def test_a_refused_connection_is_not_an_answer(monkeypatch) -> None:
    def refuse(url, timeout):
        raise ConnectionRefusedError

    monkeypatch.setattr(tui_process.urllib.request, "urlopen", refuse)

    assert tui_process._answers("http://x") is False


def test_several_free_ports_are_all_different_and_can_be_listened_on() -> None:
    import socket

    ports = tui_process.free_ports(MANY)

    assert len(set(ports)) == MANY
    listeners = []
    try:
        for port in ports:
            listener = socket.socket()
            listener.bind(("127.0.0.1", port))
            listeners.append(listener)
    finally:
        for listener in listeners:
            listener.close()


def test_no_ports_asked_for_none_given() -> None:
    assert tui_process.free_ports(0) == []
