"""``ster.desktop.smoke``: what a built app must serve before it is worth shipping."""

from __future__ import annotations

import importlib

import pytest

from ster.desktop import serve, smoke

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests


@pytest.fixture
def pages():
    """A terminal-UI stand-in and the window's page that holds it as its first tab."""
    tui = serve.start("http://127.0.0.1:1/")  # any local server answers the terminal UI's address
    running = serve.start(tui.page_url + "tabs")
    yield running, tui
    running.stop()
    tui.stop()


def test_a_page_whose_first_tab_answers_is_a_pass(pages) -> None:
    said: list[str] = []
    running, _ = pages

    smoke.SmokeWindow(said.append).show(running.page_url, "ster")

    assert said == ["smoke ok: ster serves its page and its terminal UI"]


def test_a_page_with_another_first_tab_is_a_failure(pages) -> None:
    running, _ = pages

    with pytest.raises(smoke.SmokeFailed, match="not one tab named other"):
        smoke.SmokeWindow(print).show(running.page_url, "other")


def test_a_terminal_ui_that_does_not_answer_is_a_failure() -> None:
    running = serve.start("http://127.0.0.1:1/")
    try:
        with pytest.raises(OSError):
            smoke.SmokeWindow(print).show(running.page_url, "ster")
    finally:
        running.stop()


def test_this_installation_loads_everything_a_person_can_ask_for() -> None:
    assert smoke.installation_problems() == []


def test_a_view_that_cannot_load_is_named(monkeypatch) -> None:
    class Broken:
        name = "graph"

        def load(self):
            raise ImportError("no module named viz_graph")

    monkeypatch.setattr(smoke, "entry_points", lambda group: [Broken()])

    assert smoke.installation_problems() == ["view graph: ImportError: no module named viz_graph"]


def test_no_registered_view_is_a_problem(monkeypatch) -> None:
    monkeypatch.setattr(smoke, "entry_points", lambda group: [])

    assert smoke.installation_problems() == ["no view is registered under ster.viz_tools"]


def test_a_module_that_cannot_be_imported_is_named(monkeypatch) -> None:
    monkeypatch.setattr(smoke, "LOADED_ON_DEMAND", ("ster.not_a_module",))

    problems = smoke.installation_problems()

    assert len(problems) == 1
    assert problems[0].startswith("ster.not_a_module: ModuleNotFoundError")


def test_a_broken_installation_fails_before_anything_is_fetched(monkeypatch) -> None:
    monkeypatch.setattr(smoke, "installation_problems", lambda: ["view graph: ImportError: x"])

    with pytest.raises(smoke.SmokeFailed, match="cannot load: view graph: ImportError: x"):
        smoke.SmokeWindow(print).show("http://127.0.0.1:1/never-fetched/", "ster")


def test_reading_a_page_gives_its_status_and_body_and_waits_one_timeout(monkeypatch) -> None:
    asked: list = []

    class Answer:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *exc) -> None:
            return None

        def read(self) -> bytes:
            return b"body"

    def urlopen(url, timeout):
        asked.append((url, timeout))
        return Answer()

    monkeypatch.setattr(smoke.urllib.request, "urlopen", urlopen)

    assert smoke._read("http://x/") == (200, b"body")
    assert asked == [("http://x/", smoke.TIMEOUT_SECONDS)]


def test_a_turtle_file_is_read_with_the_turtle_parser(monkeypatch) -> None:
    import rdflib

    parsed: list = []

    class Graph:
        def parse(self, **options) -> None:
            parsed.append(options)

    monkeypatch.setattr(rdflib, "Graph", Graph)

    smoke._read_turtle()

    assert parsed == [{"data": smoke.TURTLE, "format": "turtle"}]


def test_the_sample_turtle_really_is_turtle() -> None:
    smoke._read_turtle()


def test_a_build_without_the_semantic_diff_engine_is_refused_regression(monkeypatch) -> None:
    # Root cause: rdfdiff was an optional extra the desktop build never installed, so the packaged app
    # could not open the semantic history; the smoke check now imports it, so a build lacking it fails in CI.
    real = importlib.import_module

    def without_the_engine(name: str):
        if name == "ster.plugins.semanticdiff.history":
            raise ModuleNotFoundError("No module named 'semanticdiff'")
        return real(name)

    monkeypatch.setattr(smoke.importlib, "import_module", without_the_engine)

    assert smoke.installation_problems() == [
        "ster.plugins.semanticdiff.history: ModuleNotFoundError: No module named 'semanticdiff'"
    ]
