"""How ``load`` reports its progress and uses its caches, one rule at a time.

Whole-project tests load files all day but never look at the progress it reports, whether a cache
was written or read, or what it hands to the context merge, so most of ``load``'s mutants lived
(81 of 120 in the last full pass). The callbacks and the helpers are recorded here, which pins the
sequence without depending on how long a parse takes.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.model import Taxonomy
from ster.store import _load_save as ls

STER_NO_CACHE = "STER_NO_CACHE"
MERGE = "merge"
MANIFEST = "manifest"
ORDER = "order"
LOAD_MERGED_CACHE = "_load_merged_cache"
PARSING_RDF = "Parsing RDF"
UPDATING_CACHE = "Updating cache"
A_TTL = "a.ttl"
STARTING = "Starting"
BUILDING_MODEL = "Building model"
ASSIGNING_HANDLES = "Assigning handles"
READY = "Ready"
LOADED_FROM_CACHE = "Loaded from cache"

pytestmark = pytest.mark.mutation

TTL = """\
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
<https://example.org/Animal> a owl:Class ; rdfs:label "Animal"@en .
"""


@pytest.fixture
def source(tmp_path: Path) -> Path:
    path = tmp_path / "onto.ttl"
    path.write_text(TTL)
    return path


@pytest.fixture
def cache_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(STER_NO_CACHE, raising=False)


@pytest.fixture
def cache_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(STER_NO_CACHE, "1")


class Events:
    """A progress callback that remembers what it was told."""

    def __init__(self) -> None:
        self.seen: list[tuple[int, str]] = []

    def __call__(self, percent: int, message: str) -> None:
        self.seen.append((percent, message))


# ── no context: the whole load is the editable file ──────────────────────────


def test_a_first_load_reports_every_phase_in_order(source, cache_on):
    events = Events()

    ls.load(source, events)

    assert events.seen == [
        (0, STARTING),
        (5, PARSING_RDF),
        (45, BUILDING_MODEL),
        (80, ASSIGNING_HANDLES),
        (95, UPDATING_CACHE),
        (100, READY),
    ]


def test_a_second_load_comes_from_the_cache_and_says_so(source, cache_on):
    ls.load(source)
    events = Events()

    ls.load(source, events)

    assert events.seen == [(0, STARTING), (100, LOADED_FROM_CACHE)]


def test_a_cache_hit_does_not_parse_the_file_again(source, cache_on, monkeypatch):
    ls.load(source)

    def refuse(_path):
        raise AssertionError("parsed again")

    monkeypatch.setattr(ls, "_parse_to_taxonomy", refuse)

    assert ls.load(source).file_path == source


def test_an_edited_file_is_parsed_again(source, cache_on):
    ls.load(source)
    source.write_text(TTL + '<https://example.org/Plant> a owl:Class ; rdfs:label "Plant"@en .\n')
    events = Events()

    taxonomy = ls.load(source, events)

    assert (5, PARSING_RDF) in events.seen
    assert "https://example.org/Plant" in taxonomy.owl_classes


def test_with_the_cache_off_no_cache_phase_is_reported(source, cache_off):
    events = Events()

    ls.load(source, events)

    assert events.seen == [
        (0, STARTING),
        (5, PARSING_RDF),
        (45, BUILDING_MODEL),
        (80, ASSIGNING_HANDLES),
        (100, READY),
    ]


def test_with_the_cache_off_nothing_is_written(source, cache_off, tmp_path, monkeypatch):
    written = []
    monkeypatch.setattr(ls, "_try_save_cache", lambda *a: written.append(a))

    ls.load(source)

    assert written == []


def test_with_the_cache_off_a_valid_cache_is_not_read(source, cache_on, monkeypatch):
    ls.load(source)  # leaves a valid cache behind
    monkeypatch.setenv(STER_NO_CACHE, "1")
    events = Events()

    ls.load(source, events)

    assert (5, PARSING_RDF) in events.seen


@pytest.mark.parametrize("value", ["0", "", "true", "yes"])
def test_only_the_value_1_turns_the_cache_off(source, monkeypatch, value):
    monkeypatch.setenv(STER_NO_CACHE, value)
    events = Events()

    ls.load(source, events)

    assert (95, UPDATING_CACHE) in events.seen


def test_stale_caches_of_other_model_schemas_are_pruned_on_a_miss_and_on_a_hit(
    source, cache_on, monkeypatch
):
    pruned = []
    monkeypatch.setattr(ls, "_prune_stale_schema_caches", lambda path: pruned.append(path))

    ls.load(source)  # a miss
    ls.load(source)  # a hit

    assert pruned == [source, source]


def test_with_the_cache_off_nothing_is_pruned(source, cache_off, monkeypatch):
    pruned = []
    monkeypatch.setattr(ls, "_prune_stale_schema_caches", lambda path: pruned.append(path))

    ls.load(source)

    assert pruned == []


def test_a_path_given_as_text_is_loaded_and_recorded_as_a_path(source, cache_off):
    taxonomy = ls.load(str(source))

    assert taxonomy.file_path == source
    assert isinstance(taxonomy.file_path, Path)


def test_the_taxonomy_is_built_from_the_file(source, cache_off):
    taxonomy = ls.load(source)

    assert list(taxonomy.owl_classes) == ["https://example.org/Animal"]


def test_progress_is_optional(source, cache_off):
    assert ls.load(source, None) is not None


# ── with context: the editable file is a tenth of the work ───────────────────


@pytest.fixture
def merge(monkeypatch):
    """The context merge and its caches replaced by recorders, so only what load hands them is checked."""
    calls: dict[str, list] = {MERGE: [], "save": [], MANIFEST: [], ORDER: []}
    manifest = {"onto.ttl": {"size": 1}}

    monkeypatch.setattr(ls, LOAD_MERGED_CACHE, lambda path, context: None)
    monkeypatch.setattr(
        ls,
        "_merge_all_context",
        lambda taxonomy, context, progress: calls[MERGE].append((taxonomy, context, progress)),
    )
    monkeypatch.setattr(
        ls,
        "_save_merged_cache",
        lambda path, context, taxonomy, manifest_: calls["save"].append(
            (path, context, taxonomy, manifest_)
        ),
    )

    def take_manifest(sources):
        calls[MANIFEST].append(sources)
        calls[ORDER].append(MANIFEST)
        return manifest

    monkeypatch.setattr(ls, "_manifest_of", take_manifest)
    real_parse = ls._parse_to_taxonomy

    def parse(path):
        calls[ORDER].append("parse")
        return real_parse(path)

    monkeypatch.setattr(ls, "_parse_to_taxonomy", parse)
    calls["manifest_value"] = manifest  # type: ignore[assignment]
    return calls


def test_the_editable_files_progress_is_squeezed_into_its_share(source, cache_on, merge):
    events = Events()

    ls.load(source, events, context=[Path("ctx.ttl")])

    assert events.seen[:6] == [
        (0, STARTING),
        (0, PARSING_RDF),
        (4, BUILDING_MODEL),
        (8, ASSIGNING_HANDLES),
        (9, UPDATING_CACHE),
        (10, READY),
    ]


def test_an_unscaled_cache_hit_of_the_editable_file_is_reported_at_its_share(
    source, cache_on, merge
):
    ls.load(source)  # leaves the editable file's own cache behind
    events = Events()

    ls.load(source, events, context=[Path("ctx.ttl")])

    assert events.seen[:2] == [(0, STARTING), (10, LOADED_FROM_CACHE)]


def test_the_merge_gets_the_taxonomy_the_context_and_the_callers_own_callback(
    source, cache_on, merge
):
    events = Events()
    context = [Path(A_TTL), Path("b.ttl")]

    taxonomy = ls.load(source, events, context=context)

    [(merged, given_context, progress)] = merge[MERGE]
    assert merged is taxonomy
    assert given_context == context
    assert progress is events  # not the scaled one: the merge reports on the whole bar


def test_the_merged_result_is_cached_with_the_manifest_taken_before_reading(
    source, cache_on, merge
):
    events = Events()
    context = [Path(A_TTL)]

    taxonomy = ls.load(source, events, context=context)

    assert merge[MANIFEST] == [[source, *context]]
    [(path, given_context, saved, manifest)] = merge["save"]
    assert (path, given_context, saved) == (source, context, taxonomy)
    assert manifest is merge["manifest_value"]
    assert (ls._ALMOST_DONE, UPDATING_CACHE) in events.seen
    # the sources are read for the manifest before the file is parsed, so an edit during the load shows
    assert merge[ORDER] == [MANIFEST, "parse"]


def test_the_cache_phase_of_the_merge_is_reported_after_the_merge(source, cache_on, merge):
    events = Events()

    ls.load(source, events, context=[Path(A_TTL)])

    assert events.seen[-1] == (ls._ALMOST_DONE, UPDATING_CACHE)


def test_a_merged_cache_that_is_still_valid_is_returned_untouched(
    source, cache_on, merge, monkeypatch
):
    sentinel = Taxonomy()
    asked = []

    def hit(path, context):
        asked.append((path, context))
        return sentinel

    monkeypatch.setattr(ls, LOAD_MERGED_CACHE, hit)
    events = Events()
    context = [Path(A_TTL)]

    result = ls.load(source, events, context=context)

    assert result is sentinel
    assert asked == [(source, context)]
    assert events.seen == [(0, STARTING), (100, LOADED_FROM_CACHE)]
    assert merge[MERGE] == []
    assert merge[ORDER] == []  # nothing read, nothing parsed


def test_with_the_cache_off_the_merged_cache_is_neither_read_nor_written(
    source, cache_off, merge, monkeypatch
):
    monkeypatch.setattr(ls, LOAD_MERGED_CACHE, lambda *a: pytest.fail("the merged cache was read"))
    events = Events()

    ls.load(source, events, context=[Path(A_TTL)])

    assert len(merge[MERGE]) == 1  # still merged
    assert merge["save"] == []
    assert merge[MANIFEST] == []
    assert (ls._ALMOST_DONE, UPDATING_CACHE) not in events.seen


def test_without_context_nothing_is_merged_or_cached_as_merged(source, cache_on, merge):
    ls.load(source, Events())

    assert merge[MERGE] == []
    assert merge["save"] == []
    assert merge[MANIFEST] == []


def test_an_empty_context_list_is_no_context(source, cache_on, merge):
    events = Events()

    ls.load(source, events, context=[])

    assert merge[MERGE] == []
    assert events.seen[0] == (0, STARTING)
    assert events.seen[1] == (5, PARSING_RDF)  # not scaled
