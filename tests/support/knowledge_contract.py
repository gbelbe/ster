"""Helpers shared by the tests of knowledge contract (moved out of test_knowledge_contract.py, which other tests imported as a library)."""

from __future__ import annotations

TTL = (
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    "@prefix z: <https://example.org/zoo#> .\n"
    'z:Animal a owl:Class ; rdfs:label "Animal"@en .\n'
    'z:Keeper a owl:Class ; rdfs:label "Keeper"@en .\n'
    "z:keptBy a owl:ObjectProperty ; rdfs:domain z:Animal ; rdfs:range z:Keeper .\n"
)
