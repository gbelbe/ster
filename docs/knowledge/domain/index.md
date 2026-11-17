# Domain

Pure rules and values. The taxonomy model, the ontology operations, validation and analysis. No I/O, no framework.

May import the layers after it: nothing. `architecture.yaml` lists the breaches that remain; `docs/architecture/overview.md` is generated from it.

- [analysis_base](analysis-base-py.md): Shared primitives for taxonomy_analysis and owl_analysis.
- [annotation_properties](annotation-properties-py.md): Whether a predicate is an annotation property.
- [builtin_uri](builtin-uri-py.md): Whether a URI belongs to the standard W3C vocabularies rather than to the user's ontology.
- [domain](domain.md): Domain logic, split by ontology layer.
- [exceptions](exceptions-py.md): Domain exceptions for ster operations.
- [generated_prefixes](generated-prefixes-py.md): A prefix chosen by ster for a namespace nobody gave one.
- [handles](handles-py.md): Handle generation — pure functions, no external dependencies.
- [metadata_coverage](metadata-coverage-py.md): Metadata-quality coverage for the ontology overview.
- [model](model-py.md): Pure domain model — no RDF, no IO, no side effects.
- [operations](operations-py.md): Compatibility shim — the domain logic now lives in the ``ster.domain`` package.
- [owl_analysis](owl-analysis-py.md): Pure OWL/RDFS ontology analysis — no I/O, no curses dependency.
- [source_lines](source-lines-py.md): Where each subject starts a statement in an RDF text file.
- [taxonomy_analysis](taxonomy-analysis-py.md): Pure taxonomy analysis — no I/O, no curses dependency.
- [validator](validator-py.md): SKOS consistency validation for a TaxonomyWorkspace.
- [workspace_ops](workspace-ops-py.md): Cross-scheme SKOS mapping vocabulary — property names, their Python attributes, and their inverses. The single source of this correspondence: ``ster/store`` (RDF <-> Taxonomy), ``ster/domain/skos.py`` (mutating a mapping link) and ``ster/taxonomy_analysis.py`` (broken-mapping detection) all read it from here instead of each repeating their own copy of the same five rows.
- [workspace](workspace-py.md): TaxonomyWorkspace — holds all open Taxonomy objects for a session.
