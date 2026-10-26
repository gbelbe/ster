"""Whether a URI belongs to the standard W3C vocabularies rather than to the user's ontology.

A leaf module: the views need this one test and must not load the editor model to get it.
"""

from __future__ import annotations

_BUILTIN_PREFIXES = (
    "http://www.w3.org/2002/07/owl#",  # NOSONAR - RDF namespace IRI
    "http://www.w3.org/2000/01/rdf-schema#",  # NOSONAR - RDF namespace IRI
    "http://www.w3.org/1999/02/22-rdf-syntax-ns#",  # NOSONAR - RDF namespace IRI
    "http://www.w3.org/2001/XMLSchema#",  # NOSONAR - RDF namespace IRI
)


def is_builtin_uri(uri: str) -> bool:
    """Return True for URIs from standard W3C namespaces (not user-defined)."""
    return any(uri.startswith(p) for p in _BUILTIN_PREFIXES)
