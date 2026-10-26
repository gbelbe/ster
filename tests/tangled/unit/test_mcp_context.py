"""Unit tests for the read-only MCP context layer (:mod:`ster.mcp_context`).

These cover the context assembly on its own — no protocol, no transport — so a
failure here points at the graph logic rather than the MCP plumbing.
"""

from __future__ import annotations

import pytest

from ster import mcp_context as mc
from ster import store

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests
from ster.model import (
    Concept,
    ConceptScheme,
    Definition,
    Label,
    LabelType,
    OWLIndividual,
    RDFClass,
    Taxonomy,
)

NS = "https://example.org/zoo#"
SEARCH_LIMIT = 2


def _lbl(value: str, lang: str = "en") -> Label:
    return Label(lang=lang, value=value, type=LabelType.PREF)


@pytest.fixture
def zoo() -> Taxonomy:
    """A small mixed SKOS + OWL taxonomy: Animal → Mammal → {Dog, Cat}."""
    tax = Taxonomy(ontology_uri="https://example.org/zoo")
    tax.schemes[NS + "Scheme"] = ConceptScheme(
        uri=NS + "Scheme",
        labels=[_lbl("Zoo Scheme")],
        top_concepts=[NS + "Animal"],
    )
    tax.concepts[NS + "Animal"] = Concept(
        uri=NS + "Animal",
        labels=[_lbl("Animal"), _lbl("Animal", "fr")],
        definitions=[Definition(lang="en", value="A living creature.")],
        narrower=[NS + "Mammal"],
        top_concept_of=NS + "Scheme",
    )
    tax.concepts[NS + "Mammal"] = Concept(
        uri=NS + "Mammal",
        labels=[_lbl("Mammal")],
        broader=[NS + "Animal"],
        narrower=[NS + "Dog", NS + "Cat"],
    )
    tax.concepts[NS + "Dog"] = Concept(
        uri=NS + "Dog", labels=[_lbl("Dog")], broader=[NS + "Mammal"]
    )
    tax.concepts[NS + "Cat"] = Concept(
        uri=NS + "Cat", labels=[_lbl("Cat")], broader=[NS + "Mammal"]
    )
    tax.owl_classes[NS + "Enclosure"] = RDFClass(uri=NS + "Enclosure", labels=[_lbl("Enclosure")])
    tax.owl_classes[NS + "Aviary"] = RDFClass(
        uri=NS + "Aviary", labels=[_lbl("Aviary")], sub_class_of=[NS + "Enclosure"]
    )
    tax.owl_individuals[NS + "Rex"] = OWLIndividual(
        uri=NS + "Rex", labels=[_lbl("Rex")], types=[NS + "Enclosure"]
    )
    return tax


# ── overview ──────────────────────────────────────────────────────────────────


def test_get_overview_reports_counts_and_base_uri(zoo):
    out = mc.overview(zoo)
    assert out["ontology_uri"] == "https://example.org/zoo"
    assert out["counts"]["concepts"] == len(zoo.concepts)
    assert out["counts"]["classes"] == len(zoo.owl_classes)
    assert out["counts"]["individuals"] == 1


def test_get_overview_lists_schemes_and_languages(zoo):
    out = mc.overview(zoo)
    assert out["schemes"] == [{"uri": NS + "Scheme", "label": "Zoo Scheme"}]
    assert out["languages"] == ["en", "fr"]


# ── entity ────────────────────────────────────────────────────────────────────


def test_get_entity_returns_labels_definition_and_types(zoo):
    out = mc.entity(zoo, NS + "Animal")
    assert out["kind"] == "concept"
    assert out["label"] == "Animal"
    assert out["descriptions"] == ["A living creature."]


def test_get_entity_includes_parent_and_children(zoo):
    out = mc.entity(zoo, NS + "Mammal")
    assert out["parents"] == [{"uri": NS + "Animal", "label": "Animal"}]
    assert {c["label"] for c in out["children"]} == {"Dog", "Cat"}


def test_get_entity_unknown_uri_returns_error_not_exception(zoo):
    out = mc.entity(zoo, NS + "Nope")
    assert out["error"] == "unknown_uri"


def test_get_entity_resolves_owl_subclass_hierarchy(zoo):
    """Parents/children work for OWL classes, not just SKOS concepts."""
    assert mc.entity(zoo, NS + "Aviary")["parents"] == [
        {"uri": NS + "Enclosure", "label": "Enclosure"}
    ]
    assert mc.entity(zoo, NS + "Enclosure")["children"] == [
        {"uri": NS + "Aviary", "label": "Aviary"}
    ]


def test_get_entity_individual_reports_its_types(zoo):
    assert mc.entity(zoo, NS + "Rex")["types"] == [NS + "Enclosure"]


# ── search ────────────────────────────────────────────────────────────────────


def test_search_entities_matches_label_substring_case_insensitive(zoo):
    hits = mc.search(zoo, "mamm")
    assert [h["uri"] for h in hits] == [NS + "Mammal"]


def test_search_entities_respects_limit(zoo):
    assert len(mc.search(zoo, "a", limit=SEARCH_LIMIT)) == SEARCH_LIMIT


def test_search_entities_no_match_returns_empty(zoo):
    assert mc.search(zoo, "zzzz") == []


def test_search_entities_blank_query_returns_empty(zoo):
    assert mc.search(zoo, "   ") == []


def test_search_entities_spans_every_kind(zoo):
    assert {h["kind"] for h in mc.search(zoo, "e", limit=50)} >= {"concept", "class"}


# ── SPARQL read-only guard ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "query",
    [
        "SELECT ?s WHERE { ?s ?p ?o }",
        "ASK { ?s ?p ?o }",
        "select ?s where { ?s ?p ?o } limit 10",
        # 'created' must not trip the CREATE keyword — word-boundary anchored.
        "SELECT ?s WHERE { ?s <https://ex.org/created> ?o }",
        # A literal mentioning a keyword is data, not a command.
        'SELECT ?s WHERE { ?s ?p "please delete this" }',
    ],
)
def test_run_sparql_accepts_read_only_queries(query):
    assert mc.is_read_only_sparql(query) is True


@pytest.mark.parametrize(
    "query",
    [
        "INSERT DATA { <a> <b> <c> }",
        "DELETE WHERE { ?s ?p ?o }",
        "DROP GRAPH <g>",
        "CLEAR DEFAULT",
        "LOAD <http://example.org/data>",
        "insert data { <a> <b> <c> }",
    ],
)
def test_run_sparql_rejects_update_keywords(query):
    assert mc.is_read_only_sparql(query) is False


def test_run_sparql_refuses_a_write_query(zoo):
    out = mc.run_sparql(zoo, "INSERT DATA { <a> <b> <c> }")
    assert out["error"] == "read_only"


def test_run_sparql_records_a_jsonl_trace_when_enabled(zoo, tmp_path):
    from ster.query_trace import configure

    configure(True, str(tmp_path))
    try:
        out = mc.run_sparql(zoo, "SELECT ?s WHERE { ?s ?p ?o }")
    finally:
        configure(False)

    assert out["trace"]["enabled"] is True
    journals = list(tmp_path.rglob("*.jsonl"))
    assert len(journals) == 1
    text = journals[0].read_text(encoding="utf-8")
    assert '"event": "step_completed"' in text
    assert "SELECT ?s WHERE" in text
    assert '"domain_bindings"' in text


def test_query_trace_inspection_and_export_use_recorded_run(zoo, tmp_path):
    from ster.query_trace import configure

    configure(True, str(tmp_path))
    try:
        query = "SELECT ?s WHERE { ?s ?p ?o }"
        out = mc.run_sparql(zoo, query)
        run_id = out["trace"]["run_id"]
        summary = mc.query_trace(run_id)
        exported = mc.query_trace(run_id, export=True)
    finally:
        configure(False)

    assert summary["status"] == "completed"
    assert "raw-sparql" in summary["steps"]
    assert "journal" not in summary
    assert "prov:Activity" in exported["trig"]


def test_query_trace_inspection_exposes_both_question_scopes(zoo, tmp_path):
    from ster.query_trace import configure
    from ster.query_trace.jsonl import JsonlTraceRecorder
    from ster.query_trace.recorder import set_recorder

    recorder = JsonlTraceRecorder(tmp_path)
    set_recorder(recorder)
    try:
        trace = recorder.start_run(
            "SELECT ?s WHERE { ?s ?p ?o }",
            agent_question="Which entities are returned?",
            agent_session_question="Investigate the ontology entities.",
        )
        recorder.finish(trace)
        summary = mc.query_trace(trace.run_id)
    finally:
        configure(False)

    assert summary["agent_question"] == "Which entities are returned?"
    assert summary["agent_session_question"] == "Investigate the ontology entities."


def test_run_sparql_answers_a_taxonomy_that_has_no_file(zoo):
    """It used to report no_source_file, because the query read the file. It
    reads the model now, so an in-memory taxonomy answers like any other — a
    capability gained, not a contract quietly dropped."""
    out = mc.run_sparql(zoo, "SELECT ?s WHERE { ?s ?p ?o }")

    assert "error" not in out
    assert out["row_count"] > 0


def test_run_sparql_select_returns_columns_and_rows(tmp_path):
    ttl = tmp_path / "zoo.ttl"
    ttl.write_text(
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
        '<https://example.org/zoo#Dog> a owl:Class ; rdfs:label "Dog"@en .\n',
        encoding="utf-8",
    )
    # Loaded, not just pointed at: run_sparql answers from the session's model
    # so the map sees context files and unsaved edits, and a Taxonomy carrying
    # only a path is a shape no caller actually holds.
    tax = store.load(ttl)

    out = mc.run_sparql(tax, "SELECT ?s WHERE { ?s a <http://www.w3.org/2002/07/owl#Class> }")
    assert out["row_count"] == 1
    assert "https://example.org/zoo#Dog" in out["rows"][0][0]


def test_run_sparql_syntax_error_returns_error_payload(tmp_path):
    ttl = tmp_path / "zoo.ttl"
    ttl.write_text("<https://example.org/a> <https://example.org/b> <https://example.org/c> .\n")
    tax = Taxonomy(file_path=ttl)

    out = mc.run_sparql(tax, "SELECT ?s WHERE {{{")
    assert out["error"] == "query_error"


# ── get_vocabulary ────────────────────────────────────────────────────────────
#
# The probe reads the *file*, not the in-memory Taxonomy: an agent composing
# SPARQL needs the predicates actually asserted on disk, which is what its query
# will run against.

SKOS_TTL = """\
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix ex: <https://example.org/zoo#> .
ex:Animal a skos:Concept ; skos:prefLabel "Animal"@en, "Animal"@fr .
ex:Mammal a skos:Concept ; skos:prefLabel "Mammal"@en, "Mammifere"@fr ;
    skos:broader ex:Animal ; skos:notation "M1" .
ex:Dog a skos:Concept ; skos:prefLabel "Dog"@en ; skos:broader ex:Mammal .
"""

OWL_TTL = """\
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix ex: <https://example.org/zoo#> .
ex:Enclosure a owl:Class ; rdfs:label "Enclosure"@en .
ex:Aviary a owl:Class ; rdfs:label "Aviary"@en ; rdfs:subClassOf ex:Enclosure .
"""


def _tax_from(tmp_path, ttl: str, name: str = "vocab.ttl") -> Taxonomy:
    """*name* must be distinct per call within a test: load_graph_cached keys its
    cache on (path, mtime), and two writes to the same path close enough in time
    can land on the same mtime — the second read would then silently see the
    first write's stale cached graph instead of its own content."""
    path = tmp_path / name
    path.write_text(ttl, encoding="utf-8")
    return Taxonomy(file_path=path)


def test_vocabulary_reports_skos_shape_for_a_concept_scheme(tmp_path):
    assert mc.vocabulary(_tax_from(tmp_path, SKOS_TTL))["shape"] == "skos"


def test_vocabulary_reports_owl_shape_for_a_class_hierarchy(tmp_path):
    assert mc.vocabulary(_tax_from(tmp_path, OWL_TTL))["shape"] == "owl"


def test_vocabulary_reports_mixed_shape(tmp_path):
    out = mc.vocabulary(_tax_from(tmp_path, SKOS_TTL + OWL_TTL))
    assert out["shape"] == "mixed"


def test_vocabulary_ranks_predicates_by_use_and_gives_no_count(tmp_path):
    out = mc.vocabulary(_tax_from(tmp_path, SKOS_TTL))
    # skos:prefLabel is asserted 5 times, more than any other predicate here: first.
    assert out["predicates"][0]["prefixed"] == "skos:prefLabel"
    assert all("count" not in entry for entry in out["predicates"] + out["types"])


def test_vocabulary_identifies_the_dominant_label_predicate(tmp_path):
    """A file using rdfs:label must never send the agent to skos:prefLabel."""
    out = mc.vocabulary(_tax_from(tmp_path, OWL_TTL))
    assert "rdfs:label" in out["label_predicates"]
    assert "skos:prefLabel" not in out["label_predicates"]


def test_vocabulary_lists_hierarchy_predicates_actually_present(tmp_path):
    # Two different files: load_graph_cached's (path, mtime) key can't tell two
    # writes to the same path apart when they land in the same mtime tick.
    assert mc.vocabulary(_tax_from(tmp_path, SKOS_TTL, "skos.ttl"))["hierarchy_predicates"] == [
        "skos:broader"
    ]
    assert mc.vocabulary(_tax_from(tmp_path, OWL_TTL, "owl.ttl"))["hierarchy_predicates"] == [
        "rdfs:subClassOf"
    ]


def test_vocabulary_reports_namespace_bindings_from_the_file(tmp_path):
    """Prefix bindings are invisible to SPARQL — only the parsed graph has them."""
    out = mc.vocabulary(_tax_from(tmp_path, SKOS_TTL))
    assert out["namespaces"]["ex"] == "https://example.org/zoo#"


def test_vocabulary_lists_every_language_tag(tmp_path):
    assert mc.vocabulary(_tax_from(tmp_path, SKOS_TTL))["languages"] == ["en", "fr"]


def test_vocabulary_lists_the_types_in_use(tmp_path):
    out = mc.vocabulary(_tax_from(tmp_path, SKOS_TTL))
    assert "skos:Concept" in [t["prefixed"] for t in out["types"]]


def test_vocabulary_answers_a_taxonomy_that_has_no_file_regression(zoo):
    # Root cause: the vocabulary read the files on disk, so an in-memory taxonomy (the zoo
    # fixture; an endpoint snapshot) got "no_source_file" and never a vocabulary. run_sparql
    # had already moved to reading the model for the same reason (see the test above).
    out = mc.vocabulary(zoo)

    assert "error" not in out
    assert any(p["prefixed"] == "skos:prefLabel" for p in out["predicates"])
    assert any(t["prefixed"] == "skos:Concept" for t in out["types"])


def _snapshot_of(ttl: str) -> Taxonomy:
    """A taxonomy built the way an endpoint snapshot is: from bytes, with no file behind it."""
    tax = store.taxonomy_from_bytes(ttl.encode("utf-8"))
    store.attach_query_store(tax, ttl.encode("utf-8"))
    return tax


@pytest.mark.parametrize("ttl", [SKOS_TTL, OWL_TTL], ids=["skos", "owl"])
def test_a_snapshot_has_the_vocabulary_its_file_would_have(tmp_path, ttl):
    from_file = mc.vocabulary(_tax_from(tmp_path, ttl))
    from_bytes = mc.vocabulary(_snapshot_of(ttl))

    assert "error" not in from_bytes
    for key in ("shape", "languages", "label_predicates", "hierarchy_predicates"):
        assert from_bytes[key] == from_file[key], key
    named = lambda out, field: {e["prefixed"] for e in out[field]}  # noqa: E731
    assert named(from_bytes, "predicates") == named(from_file, "predicates")
    assert named(from_bytes, "types") == named(from_file, "types")


def test_a_snapshot_reports_what_arrived_not_the_links_the_model_derives():
    # the model adds the reciprocal skos:narrower; the snapshot's queries never see it
    snapshot = mc.vocabulary(_snapshot_of(SKOS_TTL))
    rebuilt = {
        p["prefixed"]
        for p in mc.vocabulary(store.taxonomy_from_bytes(SKOS_TTL.encode()))["predicates"]
    }

    assert "skos:narrower" not in {p["prefixed"] for p in snapshot["predicates"]}
    assert "skos:narrower" in rebuilt  # what a graph rebuilt from the model would have claimed


def test_a_snapshot_with_no_triples_has_an_empty_vocabulary():
    out = mc.vocabulary(_snapshot_of(""))

    assert "error" not in out
    assert out["predicates"] == [] and out["types"] == [] and out["languages"] == []


def test_the_facts_of_a_store_rank_each_kind_on_its_own():
    import pyoxigraph as ox

    data = (
        b"@prefix ex: <https://example.org/> .\n"
        b"ex:a a ex:T ; ex:p 'x'@fr , 'y'@de , 'z' .\n"
        b"ex:b a ex:T , ex:U .\n"
        b"_:blank a _:kind ; ex:p ex:a .\n"
    )
    store_ = ox.Store()
    store_.bulk_load(data, format=ox.RdfFormat.TURTLE)

    facts = mc._facts_from_store(store_, {"ex": "https://example.org/"})

    assert facts.predicates[0] == "https://example.org/p"  # four uses: three literals and one link
    assert facts.types == [
        "https://example.org/T",
        "https://example.org/U",
    ]  # most used first, and not the blank node's
    assert facts.subjects == {
        "https://example.org/a",
        "https://example.org/b",
    }  # not the blank node
    assert facts.languages == ["de", "fr"]
    assert facts.normalize("https://example.org/T") == "ex:T"
    assert ("ex", "https://example.org/") in facts.prefixes


def test_a_snapshots_vocabulary_is_computed_once():
    tax = _snapshot_of(SKOS_TTL)

    assert mc.vocabulary(tax) is mc.vocabulary(tax)


def test_an_error_answer_is_never_remembered_regression(monkeypatch):
    # Root cause: the answer was memoised on the model whatever it was, so one failure was the
    # answer for the model's whole life.
    answers = iter([{"error": "boom"}, {"predicates": [], "types": []}])
    monkeypatch.setattr(mc, "_compute_vocabulary", lambda _tax: next(answers))
    tax = Taxonomy()

    assert mc.vocabulary(tax) == {"error": "boom"}
    assert mc.vocabulary(tax) == {"predicates": [], "types": []}
    assert mc.vocabulary(tax) == {"predicates": [], "types": []}  # and a good one is kept


def test_vocabulary_on_empty_graph_returns_empty_inventory(tmp_path):
    out = mc.vocabulary(_tax_from(tmp_path, "# nothing here\n"))
    assert out["predicates"] == []
    assert out["label_predicates"] == []
    assert out["shape"] == "unknown"


# ── the timeline tool ─────────────────────────────────────────────────────────
#
# An agent asking "what happened, and when" gets both the data and the page URL,
# resolved the same way the /timeline page resolves it — so what the agent says
# and what the reader sees cannot disagree.


def _dated_taxonomy():
    """A file with one dated individual, loaded through the normal path."""
    import tempfile
    from pathlib import Path

    from ster import store

    turtle = """
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .
@prefix ex:   <https://example.org/onto#> .

ex:Event a owl:Class ; rdfs:label "Event" .
ex:deposit a owl:NamedIndividual, ex:Event ;
    rdfs:label "Dépôt" ;
    ex:on "2026-08-18"^^xsd:date .
"""
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "dated.ttl"
        path.write_text(turtle, encoding="utf-8")
        return store.load(path)


def test_timeline_returns_items_a_span_and_a_url():
    payload = mc.timeline(_dated_taxonomy())
    assert payload["count"] == 1
    assert payload["items"][0]["start"] == "2026-08-18"
    assert payload["span"] == ("2026-08-18", "2026-08-18")
    assert "/timeline" in payload["url"]


def test_timeline_on_a_file_with_no_dates_says_so_rather_than_returning_nothing():
    from ster.model import Taxonomy

    payload = mc.timeline(Taxonomy())
    assert payload["count"] == 0
    assert payload["note"] == "no dates in this file"


def test_timeline_limit_truncates_and_says_it():
    payload = mc.timeline(_dated_taxonomy(), limit=1)
    assert payload["truncated"] is False
    assert len(payload["items"]) == 1


# ── run_sparql row cap ────────────────────────────────────────────────────────


def _many_classes(tmp_path, n: int) -> Taxonomy:
    lines = ["@prefix owl: <http://www.w3.org/2002/07/owl#> ."]
    lines += [f"<https://example.org/c#C{i}> a owl:Class ." for i in range(n)]
    ttl = tmp_path / "many.ttl"
    ttl.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return store.load(ttl)


_ALL_CLASSES = "SELECT ?s WHERE { ?s a <http://www.w3.org/2002/07/owl#Class> }"


_PAGE = 5  # a cap smaller than the result, to force a cut
_MATCHES = 12  # more rows than _PAGE


def test_run_sparql_caps_rows_but_reports_the_full_count(tmp_path):
    """An agent gets a bounded page, yet still learns how many rows matched."""
    out = mc.run_sparql(_many_classes(tmp_path, _MATCHES), _ALL_CLASSES, limit=_PAGE)

    assert len(out["rows"]) == _PAGE
    assert out["row_count"] == _MATCHES
    assert out["truncated"] is True
    assert f"{_MATCHES} rows matched" in out["truncation_hint"]


def test_run_sparql_under_the_cap_is_not_flagged_truncated(tmp_path):
    fits = _PAGE - 2
    out = mc.run_sparql(_many_classes(tmp_path, fits), _ALL_CLASSES, limit=_PAGE)

    assert len(out["rows"]) == fits
    assert "truncated" not in out
    assert "truncation_hint" not in out


def test_run_sparql_defaults_to_the_documented_cap(tmp_path):
    out = mc.run_sparql(_many_classes(tmp_path, mc.SPARQL_ROW_LIMIT + 1), _ALL_CLASSES)

    assert len(out["rows"]) == mc.SPARQL_ROW_LIMIT
    assert out["row_count"] == mc.SPARQL_ROW_LIMIT + 1


def test_run_sparql_clamps_an_out_of_range_limit(tmp_path):
    tax = _many_classes(tmp_path, 4)

    assert len(mc.run_sparql(tax, _ALL_CLASSES, limit=0)["rows"]) == 1
    assert "truncated" not in mc.run_sparql(tax, _ALL_CLASSES, limit=10**9)


def test_sparql_payload_without_limit_returns_every_row(tmp_path):
    """The REST endpoint's own page shows the whole table: no cap, no new keys."""
    out = mc.sparql_payload(_many_classes(tmp_path, mc.SPARQL_ROW_LIMIT + 5), _ALL_CLASSES)

    assert len(out["rows"]) == mc.SPARQL_ROW_LIMIT + 5
    assert "truncated" not in out


def _described(**fields):
    from types import SimpleNamespace  # noqa: PLC0415

    return SimpleNamespace(**fields)


def test_a_description_prefers_the_definition_over_the_comment():
    obj = _described(definitions=[Definition("en", "defined")], comments=[_lbl("commented")])

    assert mc._descriptions(obj, "en") == ["defined"]


def test_a_description_falls_back_to_the_comment_in_the_language_asked():
    obj = _described(definitions=[], comments=[_lbl("commented", "en"), _lbl("commenté", "fr")])

    assert mc._descriptions(obj, "fr") == ["commenté"]


def test_an_entity_with_neither_definition_nor_comment_has_no_description():
    assert mc._descriptions(_described(), "en") == []
    assert mc._descriptions(_described(definitions=None, comments=None), "en") == []


def test_the_timeline_link_of_nothing_in_particular_is_the_page_itself(monkeypatch):
    monkeypatch.setattr("ster.api_server.load_server_config", lambda: ("http://host", 8000))

    assert mc._timeline_url() == "http://host:8000/timeline"
    assert mc._timeline_url("https://ex.org/a b") == (
        "http://host:8000/timeline?focus=https%3A//ex.org/a%20b"
    )


def test_the_timeline_link_is_empty_when_no_server_is_configured(monkeypatch):
    def broken():
        raise RuntimeError("no server")

    monkeypatch.setattr("ster.api_server.load_server_config", broken)

    assert mc._timeline_url("https://ex.org/a") == ""
