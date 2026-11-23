"""The editor opens and saves the file it edits through the installed repository, and refuses when there is none."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.model import Label, LabelType, RDFClass, Taxonomy
from ster.store.repository import InMemoryRepository
from ster.tui import repository as front_end
from ster.tui.app import OntologyApp

pytestmark = pytest.mark.tui  # noqa: V107  # pytest reads it

NS = "https://example.org/zoo#"
DOG = NS + "Dog"
FILE = Path("zoo.ttl")
RENAMED = "Hound"
NO_REPOSITORY = "no taxonomy repository"  # what the refusing repository says
PROGRESS_DONE = 100


def _taxonomy() -> Taxonomy:
    taxonomy = Taxonomy()
    taxonomy.namespace_bindings[""] = NS
    taxonomy.owl_classes[DOG] = RDFClass(
        uri=DOG, labels=[Label(lang="en", value="Dog", type=LabelType.PREF)]
    )
    return taxonomy


def _app(taxonomy: Taxonomy) -> OntologyApp:
    return OntologyApp(taxonomy, source="zoo.ttl", path=FILE)


def test_with_nothing_installed_the_current_repository_refuses_to_load() -> None:
    front_end.install(None)

    with pytest.raises(RuntimeError, match=NO_REPOSITORY):
        front_end.current().load(FILE)


def test_with_nothing_installed_the_current_repository_refuses_to_save() -> None:
    front_end.install(None)

    with pytest.raises(RuntimeError, match=NO_REPOSITORY):
        front_end.current().save(_taxonomy(), FILE)


def test_the_installed_repository_is_the_one_the_front_end_gets() -> None:
    held = InMemoryRepository()

    front_end.install(held)

    assert front_end.current() is held


def test_installing_none_goes_back_to_having_none() -> None:
    front_end.install(InMemoryRepository())
    front_end.install(None)

    with pytest.raises(RuntimeError):
        front_end.current().load(FILE)


def test_the_editor_flushes_a_pending_edit_into_the_installed_repository() -> None:
    held = InMemoryRepository()
    front_end.install(held)
    taxonomy = _taxonomy()
    app = _app(taxonomy)
    taxonomy.owl_classes[DOG].labels[0].value = RENAMED
    app._save_dirty = True

    app._flush_save()

    assert held.load(FILE).owl_classes[DOG].labels[0].value == RENAMED
    assert not app._save_dirty


def test_the_editor_reads_its_source_from_the_installed_repository() -> None:
    front_end.install(InMemoryRepository({FILE: _taxonomy()}))

    loaded, notice = _app(Taxonomy())._read_source(None)

    assert sorted(loaded.owl_classes) == [DOG]
    assert notice is None


def test_the_editor_reports_progress_to_the_repository_it_reads_from() -> None:
    front_end.install(InMemoryRepository({FILE: _taxonomy()}))
    heard: list[tuple[int, str]] = []

    _app(Taxonomy())._read_source(lambda percent, step: heard.append((percent, step)))

    assert heard and heard[-1][0] == PROGRESS_DONE


def test_the_editor_does_not_swallow_a_missing_repository_when_it_flushes() -> None:
    front_end.install(None)
    app = _app(_taxonomy())
    app._save_dirty = True

    with pytest.raises(RuntimeError, match=NO_REPOSITORY):
        app._flush_save()


def test_the_in_memory_repository_unlocks_only_the_context_files_it_is_asked_to() -> None:
    parts, places = Path("parts.ttl"), Path("places.ttl")
    held = InMemoryRepository({FILE: _taxonomy()})

    taxonomy = held.load(FILE, context=[parts, places], unlock=[parts, Path("elsewhere.ttl")])

    assert taxonomy.unlocked_files == {parts}


def test_the_in_memory_repository_unlocks_nothing_unless_asked() -> None:
    held = InMemoryRepository({FILE: _taxonomy()})

    assert held.load(FILE, context=[Path("parts.ttl")]).unlocked_files == set()
