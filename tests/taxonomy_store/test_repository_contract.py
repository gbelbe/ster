"""What any TaxonomyRepository does, run against the file adapter and the in-memory one.

The core owns the port and tests against either: this is the proof that the two behave alike, so a test that
uses the fake says what the real one would.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.model import Label, LabelType, RDFClass, Taxonomy
from ster.store.repository import FileRepository, InMemoryRepository

NS = "https://example.org/zoo#"
ANIMAL = NS + "Animal"
DOG = NS + "Dog"
PROGRESS_DONE = 100
LOADED_AFTER_EDIT = "Hound"


def _taxonomy() -> Taxonomy:
    taxonomy = Taxonomy()
    taxonomy.namespace_bindings[""] = NS
    taxonomy.ontology_uri = "https://example.org/zoo"
    for uri, name in ((ANIMAL, "Animal"), (DOG, "Dog")):
        taxonomy.owl_classes[uri] = RDFClass(
            uri=uri, labels=[Label(lang="en", value=name, type=LabelType.PREF)]
        )
    taxonomy.owl_classes[DOG].sub_class_of = [ANIMAL]
    return taxonomy


@pytest.fixture(params=["file", "memory"])
def repository(request: pytest.FixtureRequest):
    return FileRepository() if request.param == "file" else InMemoryRepository()


@pytest.fixture
def target(repository, tmp_path: Path) -> Path:
    return tmp_path / "zoo.ttl"


def test_what_was_saved_is_what_is_loaded(repository, target) -> None:
    repository.save(_taxonomy(), target)

    loaded = repository.load(target)

    assert sorted(loaded.owl_classes) == [ANIMAL, DOG]
    assert loaded.owl_classes[DOG].sub_class_of == [ANIMAL]
    assert loaded.owl_classes[DOG].labels[0].value == "Dog"


def test_a_load_is_a_fresh_taxonomy_each_time(repository, target) -> None:
    repository.save(_taxonomy(), target)
    first = repository.load(target)
    first.owl_classes[DOG].labels[0].value = LOADED_AFTER_EDIT

    assert repository.load(target).owl_classes[DOG].labels[0].value == "Dog"


def test_a_taxonomy_edited_after_a_save_is_not_what_the_next_load_returns(
    repository, target
) -> None:
    taxonomy = _taxonomy()
    repository.save(taxonomy, target)
    taxonomy.owl_classes[DOG].labels[0].value = LOADED_AFTER_EDIT

    assert repository.load(target).owl_classes[DOG].labels[0].value == "Dog"


def test_a_second_save_replaces_the_first(repository, target) -> None:
    repository.save(_taxonomy(), target)
    smaller = _taxonomy()
    del smaller.owl_classes[DOG]
    repository.save(smaller, target)

    assert sorted(repository.load(target).owl_classes) == [ANIMAL]


def test_loading_what_was_never_saved_says_there_is_no_such_file(repository, target) -> None:
    with pytest.raises(FileNotFoundError):
        repository.load(target)


def test_a_load_reports_that_it_finished(repository, target) -> None:
    repository.save(_taxonomy(), target)
    heard: list[tuple[int, str]] = []

    repository.load(target, progress=lambda percent, step: heard.append((percent, step)))

    assert heard[-1][0] == PROGRESS_DONE


def test_the_in_memory_repository_starts_with_the_taxonomies_it_is_given(tmp_path) -> None:
    held = tmp_path / "held.ttl"

    repository = InMemoryRepository({held: _taxonomy()})

    assert sorted(repository.load(held).owl_classes) == [ANIMAL, DOG]
