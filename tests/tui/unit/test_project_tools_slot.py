"""The slot the TUI reads its housekeeping tools from."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.tui import project_tools


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs it for every test
def empty_slot():
    project_tools.install(None)
    yield
    project_tools.install(None)


@pytest.mark.parametrize(
    "call",
    [
        lambda tools: tools.save_copy(Path("a.ttl"), Path("b.ttl")),
        lambda tools: tools.clear_saved_graphs(),
        lambda tools: tools.create_ci_workflow(Path(".")),
    ],
)
def test_until_the_root_installs_tools_each_says_it_is_not_available(call) -> None:
    with pytest.raises(ValueError, match=project_tools.NOT_INSTALLED):
        call(project_tools.current())


def test_an_installed_tool_is_the_one_used() -> None:
    chosen = object()

    project_tools.install(chosen)  # type: ignore[arg-type]

    assert project_tools.current() is chosen
