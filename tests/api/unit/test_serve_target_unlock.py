"""The server loads a file with the same files unlocked as the editor: ``unlock`` reaches ``store.load``."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster import api_server
from ster.serve_target import FileTarget

OWL = """\
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix ex: <https://example.org/{ns}#> .
<https://example.org/{ns}#> a owl:Ontology .
ex:Existing a owl:Class ; rdfs:label "Existing"@en .
"""


def _files(folder: Path) -> tuple[Path, Path]:
    gear, parts = folder / "gear.ttl", folder / "parts.ttl"
    gear.write_text(OWL.format(ns="gear"), encoding="utf-8")
    parts.write_text(OWL.format(ns="parts"), encoding="utf-8")
    return gear, parts


def test_a_target_unlocks_the_context_files_it_was_given(tmp_path: Path) -> None:
    gear, parts = _files(tmp_path)

    taxonomy = FileTarget(gear, [parts], [parts]).load()

    assert taxonomy.unlocked_files == {parts}
    assert not taxonomy.is_locked("https://example.org/parts#Existing")


def test_a_target_unlocks_nothing_by_default(tmp_path: Path) -> None:
    gear, parts = _files(tmp_path)

    taxonomy = FileTarget(gear, [parts]).load()

    assert taxonomy.unlocked_files == set()
    assert taxonomy.is_locked("https://example.org/parts#Existing")


def test_serve_hands_the_unlocked_files_to_the_target(
    tmp_path: Path,
    monkeypatch: "pytest.MonkeyPatch",  # noqa: UP037
) -> None:
    gear, parts = _files(tmp_path)
    served: list[tuple] = []
    monkeypatch.setattr(
        "ster.api_server.serve_target",
        lambda target, host, port: served.append((target, host, port)),
    )

    api_server.serve(gear, "h", 1, context=[parts], unlock=[parts])

    assert served == [(FileTarget(gear, [parts], [parts]), "h", 1)]
