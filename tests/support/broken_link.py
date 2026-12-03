"""A file whose one problem is a link to an address that nothing defines.

Shared by the unit test and the Gherkin steps of the Problems modal, so the two cannot drift.
"""

from __future__ import annotations

# Nothing defines the malformed address, so only an existing concept can be its target.
BROKEN_LINK_TTL = """\
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix ex: <http://ex.org/> .
ex:Scheme a skos:ConceptScheme ; skos:hasTopConcept ex:Dog, ex:Cat .
ex:Dog a skos:Concept ; skos:inScheme ex:Scheme ; skos:topConceptOf ex:Scheme ;
  skos:prefLabel "Dog"@en ; skos:related <http://ex.org/Bad Thing> .
ex:Cat a skos:Concept ; skos:inScheme ex:Scheme ; skos:topConceptOf ex:Scheme ;
  skos:prefLabel "Cat"@en .
"""

BAD_LINK_ISSUE = {
    "severity": "error",
    "check_id": "invalid-iri",
    "message": "Invalid IRI 'http://ex.org/Bad Thing'",
    "subject": "http://ex.org/Bad Thing",
}
