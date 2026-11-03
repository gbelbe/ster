"""What reading an endpoint's schema reports while it runs and what it names when it is done."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from rdflib import Graph

from ster import live_schema

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

TRIPLE = b"<https://ex.org/a> <https://ex.org/p> <https://ex.org/b> .\n"
SOURCE = SimpleNamespace(timeout=5.0)


def _answering(monkeypatch: pytest.MonkeyPatch, outcome: tuple) -> None:
    monkeypatch.setattr(live_schema, "_ask", lambda _source, _part, _deadline: outcome)


def test_the_reader_says_it_is_contacting_the_endpoint_before_asking(monkeypatch):
    _answering(monkeypatch, (TRIPLE, None))
    heard: list[tuple[int, str]] = []

    live_schema.read_schema(SOURCE, lambda percent, text: heard.append((percent, text)))

    assert heard == [(5, "Contacting the endpoint")]


def test_the_parts_that_answered_are_named_and_their_triples_kept(monkeypatch):
    _answering(monkeypatch, (TRIPLE, None))

    read = live_schema.read_schema(SOURCE)

    assert read.status.read == tuple(part.name for part in live_schema.schema_parts())
    assert read.status.missing == ()
    assert len(Graph().parse(data=read.data, format="turtle")) == 1


def test_an_endpoint_that_answers_nothing_yields_no_data_and_names_every_part(monkeypatch):
    _answering(monkeypatch, (None, live_schema.endpoint.EndpointTimeout("too slow")))

    read = live_schema.read_schema(SOURCE)

    assert read.data == b""
    assert read.status.read == ()
    assert read.status.missing == tuple(
        (part.name, "too slow") for part in live_schema.schema_parts()
    )
