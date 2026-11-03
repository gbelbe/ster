"""The workspace reads and writes its taxonomies through the repository it is given, and imports no store."""

from __future__ import annotations

import sys
from pathlib import Path

from ster.model import Concept, ConceptScheme, Label, Taxonomy
from ster.store.repository import InMemoryRepository
from ster.workspace import TaxonomyWorkspace

BASE = "https://example.org/w#"
A = Path("a.ttl")
B = Path("b.ttl")
SCHEME = BASE + "S"
TOP = BASE + "Top"
CHILD = BASE + "Child"
EDITED = "Edited"


def _taxonomy(scheme: str = SCHEME) -> Taxonomy:
    taxonomy = Taxonomy()
    taxonomy.schemes[scheme] = ConceptScheme(uri=scheme, labels=[Label("en", "Scheme")])
    taxonomy.concepts[TOP] = Concept(
        uri=TOP, labels=[Label("en", "Top")], top_concept_of=scheme, narrower=[CHILD]
    )
    taxonomy.concepts[CHILD] = Concept(uri=CHILD, labels=[Label("en", "Child")], broader=[TOP])
    return taxonomy


def _repository() -> InMemoryRepository:
    return InMemoryRepository({A: _taxonomy(), B: _taxonomy(BASE + "T")})


def test_every_file_is_loaded_through_the_repository() -> None:
    workspace = TaxonomyWorkspace.from_files([A, B], _repository())

    assert list(workspace.taxonomies) == [A, B]
    assert sorted(workspace.taxonomies[B].schemes) == [BASE + "T"]


def test_a_file_added_later_is_loaded_through_the_repository() -> None:
    workspace = TaxonomyWorkspace.from_files([A], _repository())

    added = workspace.add_file(B, _repository())

    assert workspace.taxonomies[B] is added
    assert sorted(added.schemes) == [BASE + "T"]


def test_a_saved_file_is_written_to_the_repository() -> None:
    repository = _repository()
    workspace = TaxonomyWorkspace.from_files([A], repository)
    workspace.taxonomies[A].concepts[TOP].labels[0].value = EDITED

    workspace.save_file(A, repository)

    assert repository.load(A).concepts[TOP].labels[0].value == EDITED


def test_saving_a_file_the_workspace_does_not_hold_writes_nothing() -> None:
    repository = _repository()
    workspace = TaxonomyWorkspace.from_files([A], repository)

    workspace.save_file(B, repository)

    assert repository.load(B).concepts[TOP].labels[0].value == "Top"


def test_save_all_writes_every_file() -> None:
    repository = _repository()
    workspace = TaxonomyWorkspace.from_files([A, B], repository)
    for taxonomy in workspace.taxonomies.values():
        taxonomy.concepts[TOP].labels[0].value = EDITED

    workspace.save_all(repository)

    assert [repository.load(path).concepts[TOP].labels[0].value for path in (A, B)] == [EDITED] * 2


def test_a_concepts_scheme_is_found_by_climbing_to_its_top_concept() -> None:
    workspace = TaxonomyWorkspace.from_files([A], _repository())

    assert workspace.concept_scheme_uri(CHILD) == SCHEME
    assert workspace.concept_scheme_uri(BASE + "Unknown") is None


def test_importing_the_workspace_loads_no_store() -> None:
    import subprocess

    done = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import sys, ster.workspace; print('ster.store' in sys.modules)",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert done.stdout.strip() == "False", done.stderr
