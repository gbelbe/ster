"""The CLI is where Talk to graph gets the file's vocabulary from: the MCP layer's, imported when asked."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from ster.cli._app import file_vocabulary
from ster.plugins import talk_to_graph

VOCABULARY = {"predicates": ["ex:p"]}


def test_the_file_vocabulary_is_the_one_the_mcp_layer_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[object] = []
    monkeypatch.setattr("ster.mcp_context.vocabulary", lambda tax: asked.append(tax) or VOCABULARY)
    taxonomy = SimpleNamespace()

    assert file_vocabulary(taxonomy) == VOCABULARY  # type: ignore[arg-type]
    assert asked == [taxonomy]


def test_importing_the_cli_installs_the_file_vocabulary_into_the_plugin() -> None:
    assert talk_to_graph._vocabulary is file_vocabulary  # noqa: SLF001  # what the root installed
