"""Helpers shared by the tests of live session (moved out of test_live_session.py, which other tests imported as a library)."""

from __future__ import annotations

from rdflib.namespace import OWL, RDFS, SKOS

from tests.support.fake_endpoint import FakeEndpoint

NS = "https://example.org/zoo#"


SCHEMA_TTL = (
    f"@prefix owl: <{OWL}> .\n@prefix rdfs: <{RDFS}> .\n@prefix skos: <{SKOS}> .\n"
    "@prefix ex: <https://example.org/zoo#> .\n"
    'ex:Animal a owl:Class ; rdfs:label "Animal"@en .\n'
    'ex:Cat a owl:Class ; rdfs:subClassOf ex:Animal ; rdfs:label "Cat"@en .\n'
    'ex:eats a owl:ObjectProperty ; rdfs:domain ex:Animal ; rdfs:label "eats"@en .\n'
).encode()


INDIVIDUALS = [[f"{NS}felix{i}"] for i in range(60)]


def _endpoint_answering(rows=INDIVIDUALS) -> FakeEndpoint:
    """Turtle for the schema CONSTRUCT, paged rows for everything else."""

    def reply(query: str):
        if query.lstrip().upper().startswith("CONSTRUCT"):
            return 200, "text/turtle", SCHEMA_TTL
        from tests.support.fake_endpoint import paged_reply  # noqa: PLC0415

        return paged_reply(["s"], rows)(query)

    return FakeEndpoint(reply)
