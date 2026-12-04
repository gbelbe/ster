# Architecture: one linting core for every RDF tool, the skai toolkit

Status: **implemented for the lint swap** (ster PR #647 replaced semanticlint with turtle-lsp, `abhishekkundu25/turtle-lsp`; the text below is the original proposal and still names semanticlint, which ster no longer uses; ster's own code that kept the name is now `ster.plugins.lint`). Toolkit side: `lint --format json` is open as adeo/skai-ontology-toolkit#6.
Audience: ster maintainers

## Summary

The goal is one linting core that every RDF tool shares. The skai toolkit becomes that core and replaces semanticlint: it owns the rules, aggregates other tools behind one interface, and serves the result as a command line, an LSP server and CI output. ster, a GitHub Action and any other RDF editor then show the same findings.

- **Replacing semanticlint:** the toolkit covers about 20 of semanticlint's 24 check IDs natively in Rust; four mappings (SKO002, SKO003, SKO011, RDF007) are unconfirmed. Semanticlint appears in no target design.
- **SHACL** comes from turtle-lsp as a brick. It has its own SHACL engine and reads shapes from the workspace, which also covers what semanticlint's local rules and ster's STER001 and STER002 shapes did.
- **One LSP:** the toolkit serves every finding it aggregates, so any editor that speaks LSP shows them.
- **One result everywhere:** ster for local editing, a GitHub Action for CI, other RDF editors through LSP.
- **Blockers:** the toolkit needs JSON output with ranges and an LSP server. The speed of the toolkit and of turtle-lsp is not measured yet. The toolkit repository is private.

## Premises

The design rests on six premises. Everything after this section follows from them.

1. **The toolkit replaces semanticlint.** No part of the target design depends on semanticlint. Its 24 checks are the baseline the toolkit must match, and nothing more.
2. **The toolkit is an orchestrator.** It owns the rule catalog and aggregates other tools (native Rust rules, SHACL validation, SPARQL tests, tools to come) behind one interface, the way ruff aggregates checkers.
3. **One configuration, one finding format.** A project is configured once, in `ontology.yml`. Every tool's output becomes the same finding: code, severity, file, range, message, source.
4. **The LSP shows everything the toolkit aggregates.** An editor connected to the toolkit sees native-rule findings, SHACL results and test failures in one list, not only the ones a single tool knows.
5. **Many consumers, same rules.** ster (local editing), a GitHub Action (lint, SPARQL tests and SHACL in CI) and any other RDF editor call the same toolkit, so a finding in the editor is the same finding in CI.
6. **Bricks are replaceable.** turtle-lsp is today's brick for SHACL and syntax, behind the interface. Swapping it, or adding another, must not change the clients.

## Coverage: what the toolkit must match to retire semanticlint

The toolkit reimplements semanticlint's built-in checks natively, and says so in its own rule catalog. Semanticlint's 24 checks are the baseline to retire. Sources: semanticlint 0.2.0 as installed in ster, and the toolkit's `docs/RULES.md` at v0.1.7.

| Semanticlint ID | What it checks | Toolkit rule | Status |
| --- | --- | --- | --- |
| RDF001, RDF002 | File does not parse; file has no triples | `rdf/parse-error`, `rdf/empty-graph` | Covered, `per_file` mode only |
| RDF003 | Valid IRI | `rdf/valid-iri` | Covered |
| RDF004 | HTTP(S) IRIs only | `rdf/http-iri-only` | Covered |
| RDF005 | Consistent `#` or `/` separator | `rdf/consistent-namespace-separator` | Covered |
| RDF006 | Consistent base IRI | `rdf/consistent-base-iri` | Covered |
| RDF007 | Incompatible entity types | `rdf/no-incompatible-types` | Matched by description, unconfirmed |
| RDS001, RDS002 | Class label; declared superclass | `rdfs/class-label`, `rdfs/subclass-of-declared-class` | Covered |
| OWL001, OWL002, OWL003 | Property domain; range; named individual type | `owl/property-domain`, `owl/property-range`, `owl/named-individual-type` | Covered, without OWL inference |
| QUA001 to QUA005 | Label and definition coverage; label languages | `quality/*` (five rules) | Covered, thresholds under `lint.quality` |
| SKO001 | One prefLabel per language | `skos/no-duplicate-pref-label` | Covered |
| SKO010 | No `skos:broader` cycles | `skos/no-broader-cycles` | Covered |
| SKO020, SKO021 | Top concept in scheme; reciprocal top concepts | `skos/top-concept-in-scheme`, `skos/top-concept-alignment` | Covered |
| SKO002, SKO003, SKO011 | Missing prefLabel; label overlap; orphan concept (probable meanings) | `skos/require-pref-label`, `skos/disjoint-labels`, `skos/no-orphan-concepts` | Probable match, unconfirmed |

The toolkit's rules other than `skos/no-duplicate-pref-label` are off until `ontology.yml` enables them, each with an explicit severity.

## What is missing before semanticlint can be retired

The toolkit cannot replace semanticlint yet. Five gaps matter, in order of how much they block.

| Gap | Detail | Effect on ster |
| --- | --- | --- |
| No SHACL | The toolkit has no SHACL engine (`check` says "no OWL or SHACL semantic validation"), and per-file lint excludes `*.shapes.ttl`. Its architecture note lists SHACL only as a possible future adapter. | Local rules found in a project, ster's STER001 and STER002 per-language label shapes, and the `enforce` feature (shapes ster writes) are all SHACL, so they keep working once turtle-lsp is a brick: this gap closes with the integration. |
| No machine-readable output | `lint` prints text (`⚠ [rule/code] Name: message`, grouped by file). There is no `--format json` and no stdin mode. | An adapter would have to parse text, or an unsaved buffer would have to be written to a temp file. |
| No positions | Findings name a subject IRI, not a line. The docs say reliable parser positions are unavailable. | An editor cannot underline anything. ster maps subject to line with its own `source_lines`. |
| No library surface | `lint` and `rules` are private modules; the public crate exposes `config`, `discovery`, `build` and `rdf` only. | The only integration is a subprocess. |
| Different configuration | Semanticlint uses `select`, `ignore` and `fail_on` in `quality.json`; the toolkit uses a severity per rule in `ontology.yml`, and an opt-in rule must name one. | An adapter writes a temporary `ontology.yml` from `quality.json`. |

Two more things are not known yet. The four unconfirmed rule mappings need a run of both tools on the same files. The toolkit's speed has not been measured: it needs its release binary (v0.1.7, 2.8 MB for macOS ARM), which has not been downloaded.

The speed baseline to beat is semanticlint's. On synthetic ontologies with deliberate defects, ster's semanticlint entry point took:

| Concepts | File size | Best of 3 runs | Findings |
| --- | --- | --- | --- |
| 1,000 | 158 KB | 0.33 s | 48 |
| 10,000 | 1.6 MB | 3.6 s | 410 |
| 50,000 | 8.3 MB | 18 s (18 to 25 s across runs) | 2,023 |

## turtle-lsp: what it brings and how it is organised

turtle-lsp (`abhishekkundu25/turtle-lsp`, v0.21.1, MIT, one author) is a Rust language server for RDF files that also ships a command line and a WebAssembly browser editor. This section is from its README, `ARCHITECTURE.md` and source; I did not build or run it, and the performance figures below are the project's own.

**Role in the design:** turtle-lsp is the SHACL, syntax and formatting brick, and the engine of the browser editor. The toolkit calls it; clients never do.

**What it brings**

- **SHACL validation**, written in the project itself (about 5,000 lines in `src/shacl/`): SHACL Core and SHACL-SPARQL, with W3C suites reported at 98/98 and 23/23. Shapes are read from the workspace files. It validates on save and about a second after typing stops, and reports on the offending triple. It also lints the shapes (missing `sh:path`, `minCount` above `maxCount`, dangling references).
- **Diagnostics and lint:** syntax errors with recovery, prefix problems, invalid literals, unknown or deprecated terms of 80+ bundled vocabularies, duplicate or whitespace labels, and opt-in house-style checks (`missing-label`, `missing-definition`, ontology title and licence). It has no SKOS structure rules and no OWL domain/range or coverage metrics.
- **A formatter** that keeps comments and statement order, never changes the graph, and is stable when run twice. Files with syntax errors are left alone.
- **Editor features:** completion, hover, go to definition, references, rename across files, quick fixes, type hierarchy, semantic highlighting, and an OWL 2 RL reasoner (TurbOWL) for inferred types.
- **A command line:** `check` with `--format concise|json|github|sarif`, `--select` and `--ignore`, `check - --stdin-filename PATH` to lint unsaved text against the whole workspace, `format`, `query`, `codes`, `explain`. Exit codes are defined: 0 clean, 1 findings, 2 failure or incomplete coverage.
- **A browser editor** running the same server in a Web Worker, with files kept in the browser's IndexedDB.
- **Published speed:** about 4 ms from a keystroke to diagnostics on a 30,000-line file in a 200-file workspace, and about 10 ms from save to SHACL results on 180,000 triples.

**How it is organised**

| Layer | Modules | Notes |
| --- | --- | --- |
| Libraries with no protocol dependency | `syntax` (hand-written lexer and parser), `rdf` (the union of the workspace's triples), `shacl` (shape model and validator) | The parts a host could reuse. |
| Language front-ends | `jsonld`, `rdfxml`, `ofn`, `owx`, `sparql` | Each reads its format into the same triples. |
| Features | `features` (diagnostics, lint, completion, rename), `knowledge` (term index), `reasoning` | Every feature reads one parse per document version. |
| Hosts | `server` (LSP), `cli` (`check`, `format`, `query`), the browser engine | Only these depend on the LSP crates. |

Dependencies are light: `lsp-server`, `lsp-types`, `rayon`, and Oxigraph's `spargebra` and `spareval` (pinned) for the SPARQL queries inside SHACL-SPARQL shapes and for `query`. The parser, graph, SHACL logic and the reasoner (same author) are its own. The crate has a `lib.rs`, but it exposes only the paths its own consumers use, so it is not a stable library API.

## Proposed integration: the toolkit orchestrates, as ruff does

The toolkit becomes the one entry point and replaces semanticlint. Each source of findings is a brick behind the same small interface, so adding or swapping a brick does not change the clients.

```text
  ster (TUI, web editor)    GitHub Action     other RDF editors (LSP)
            \                    |                    /
             +--------- skai toolkit (orchestrator) --+
                     reads ontology.yml, one finding shape
                          /          |            \
                 native Rust     turtle-lsp     SPARQL tests
                    rules     (SHACL, syntax,   (skai test)
                               formatting)
```

Clients call the toolkit and never a brick directly. The toolkit runs the native rules itself, starts turtle-lsp for SHACL and syntax, and runs the SPARQL tests. Further bricks plug in the same way.

**How one lint run goes**

1. A client sends files, or an unsaved buffer, to the toolkit (`skai lint`, or the LSP gateway for an editor).
2. The toolkit reads `ontology.yml`, runs the native rules in-process, and runs `turtle-lsp check --format json` for SHACL, syntax and style. For a buffer it passes the text on stdin with `--stdin-filename`, so the rest of the workspace stays context.
3. Each brick's output is turned into one finding: code, severity, file, range, message, source brick.
4. Findings both bricks could report (label checks exist in both) go to one owner. The default is the toolkit's native rule, and the matching turtle-lsp code goes into `--ignore`.
5. The toolkit prints one report and exits with a code chosen by the severity threshold, as ruff does.

**Configuration.** One file, `ontology.yml`, with a new `lint.providers` section: `turtle-lsp` (enabled, binary path, version) and the shapes to enforce (`lint.shacl.shapes`, a glob). The toolkit derives turtle-lsp's `--select`, `--ignore` and `shacl` settings from it, so nobody maintains two configs.

**Distribution.** turtle-lsp is a single MIT-licensed binary, so the toolkit's release manifest can pin its version and SHA-256 the way it already pins its own archives.

**What needs an upstream change.** The toolkit needs `--format json` and a finding type that carries a range. Without positions, a native finding names only a subject IRI. The gateway would ask turtle-lsp where that subject is defined, using a standard LSP definition request. I have not tried this lookup yet.

## One core, many consumers

Every consumer calls the same toolkit with the same configuration, so the rules cannot drift between the editor and CI.

| Consumer | How it calls the toolkit | What it gets | What it needs from the toolkit |
| --- | --- | --- | --- |
| ster, local editing | A subprocess for lint and the commit gate; the toolkit's LSP server for the web editor | Findings per entity in the tree, a gate before commit, live findings while typing | JSON output with ranges; a lint of unsaved text; stable exit codes |
| GitHub Action | `lint` and `test` in a workflow step, with the pinned toolkit binary installed first | One report of native rules, SHACL results and SPARQL test results, with annotations on the pull request | `github` or SARIF output (turtle-lsp already has both, the toolkit must forward them); a public release, or a token to download a private one |
| Other RDF editors (VS Code, Neovim, any LSP client) | Connect to the toolkit's LSP server | The same findings as underlined ranges, with the rule's explanation on hover | A published LSP server; a range on every finding |
| Agents and scripts | The command line with JSON output | Machine-readable findings | The same JSON as above |

The same-rules guarantee comes from one place: the project's `ontology.yml`, committed with the ontology. An editor and CI that read the same file and run the same pinned toolkit version produce the same findings.

## The LSP shows everything the toolkit aggregates

The target is premise 4: an editor connected to the toolkit sees every finding the toolkit aggregates, native rules and SHACL together. turtle-lsp cannot do that alone today. It has no plug-in point for outside rules, and its architecture note says there is no external loader and no public registration API. There are three ways to get one stream of diagnostics.

| Option | How it works | Fit |
| --- | --- | --- |
| A. The toolkit serves LSP (recommended) | A small LSP server in the toolkit starts turtle-lsp, forwards every request to it, collects its diagnostics, adds the toolkit's findings with `source: skai`, and publishes the union. | Works with any client, including the browser editor if it is pointed at the gateway. Needs the toolkit to give ranges. No change to turtle-lsp. |
| B. Two servers in the client | The editor runs turtle-lsp and a toolkit LSP side by side; the client shows both sets of diagnostics. | VS Code and Neovim do this natively. The turtle-lsp browser editor runs one server in a Web Worker, so it would need changes. |
| C. A provider hook inside turtle-lsp | Contribute an upstream extension point that lets turtle-lsp read findings from an external tool. | Cleanest result and the least code in the toolkit, but it depends on one maintainer accepting and releasing it. |

**What the ****LSP server**** must do well.** Editors expect diagnostics fast, and SHACL validation is already fast in turtle-lsp, so the server must not wait for the toolkit's rules before publishing turtle-lsp's. It publishes turtle-lsp's diagnostics immediately, then republishes the union when the toolkit finishes (debounced, and only for the newest text). Toolkit findings that name only a subject get their range from a definition lookup on turtle-lsp.

**Where ster fits.** ster can use the same gateway for its web editor and the `ctrl+e` plan. ster's own job stays the one nobody else does: keeping the model and the files in step, with the semantic diff that decides whether a save changes the graph.

## Plan, risks and open decisions

**Phases, each shippable on its own**

1. **Measure.** Run the toolkit (v0.1.7 release binary) and turtle-lsp on the same three synthetic files and on one real ontology. Settle the four unconfirmed rule mappings by comparing findings. Nothing else should start first, because speed and rule gaps decide how much of the plan is needed.
2. **Toolkit output.** Add `--format json` with a stable finding type that carries a range, plus `github` and SARIF output and stable exit codes, upstream in the toolkit.
3. **Provider interface and the turtle-lsp brick** in the toolkit, with shapes configured in `ontology.yml` and one owner for each overlapping check.
4. **LSP server** in the toolkit (option A), tested against VS Code and the browser editor.
5. **ster adapter** for the toolkit, behind the ports ster already has (the lint service and the commit check). A migration command turns `quality.json` and `onto-ci.yml` into `ontology.yml`. Run both tools on ster's test ontologies; when the findings match, delete the semanticlint plugin from ster.
6. **GitHub Action:** a reusable workflow that installs the pinned toolkit and runs `lint` and `test`, with annotations on the pull request.

**Risks**

| Risk | Why it matters | Mitigation |
| --- | --- | --- |
| The toolkit repository is private and ster is public | ster's public releases and desktop apps cannot download a private release asset without a token. | Decide whether the toolkit is published, or ster treats it as an optional, separately installed tool. |
| turtle-lsp has one author and a fast release rate (v0.21) | Its CLI output and settings can change between versions. | Pin the version and checksum; run the contract tests against that binary in CI. |
| Two parses of every file | The toolkit and turtle-lsp each parse the same text. | Acceptable at these speeds; revisit only if measurement shows it. |
| Overlapping checks disagree | Both flag label problems, with different rules. | One owner per rule, stated in `ontology.yml`. |
| Unsaved text | The toolkit has no stdin mode. | Write the buffer to a temp workspace, or lint unsaved text through turtle-lsp's stdin mode only. |

**Decisions needed**

- Is `abhishekkundu25/turtle-lsp` the project meant, and may the toolkit take it as a dependency?
- Is the toolkit allowed to become public, or must ster treat it as optional?
- May I download the toolkit release binary, and build turtle-lsp, to measure both on the same files?
- Toolkit-served LSP first (option A), or should the first step be an upstream extension point in turtle-lsp (option C)?

**Decisions taken**

- **The toolkit is an optional, separately installed tool** for ster users until it is published. ster must work without it, as it does today.
- **Auto-fix is kept.** The fixers move to the toolkit's rule IDs; nothing that works today is dropped. A fixer whose rule has no confirmed mapping stays inactive until the mapping is confirmed (`SKO003` today). Quick fixes in other editors are not planned: those editors only see the findings.
- **The web editor ships inside ster**, as vendored assets, because that is the easiest to ship. Its size has not been measured yet; measure it before the vendoring PR.
- **Who refuses what.** The editor (any LSP client) warns, ster refuses a bad save, and CI or a pre-commit hook is the safety net for everything else. An LSP can only report, never block a save.

**Proposed, not yet confirmed**

- ster's text save in the web editor refuses a save only when it adds errors the file did not have before, so a file that is already broken can still be fixed one step at a time. The reasons appear in the Problems modal. The alternative is to refuse any error.

**Status**

- Phase 2 is partly done in the toolkit: `lint --format json` (adeo/skai-ontology-toolkit PR #6, review requested) and, as a second commit on it, line and column locations. A syntax error has the parser's exact range. A finding about a named resource points at the statement that declares it (Turtle only), not at the value at fault. `github` and SARIF output, and stable exit codes, are still to do.
- Phase 4 has a first, minimal version: `skai-ontology-toolkit lsp` (adeo/skai-ontology-toolkit PR #7, stacked on #6). It lints the whole project on start, open and save by running `lint --format json`, and publishes the findings with their positions. It follows what is saved, not each keystroke, forwards nothing from turtle-lsp yet, and has no code actions. ster does not use it yet.

## How this fits ster's architecture

This section checks the plan against `CLAUDE.md`, `architecture.yaml` and `hexagonal-architecture.md`. I read `ster/tui/lint.py`,
`ster/plugins/semanticlint/` (service, commit check, deps), `ster/git/manager/_commit_check.py`, `ster/compose.py` and the knowledge pages of
`plugins` and `vendored`. What ster owns of this plan is phase 5 and the editor; phases 1 to 4 are work in the toolkit repository.

### What already conforms

| Principle | How the plan meets it |
|---|---|
| Isolate every external dependency behind a thin adapter | The toolkit is a program, not a library. One adapter package runs it as a subprocess and is the only code that knows its command line and its JSON. A new toolkit version touches that package only. |
| A port belongs to the side that needs it | The ports exist: `ster.tui.lint.Lint` (what the TUI shows) and `ster.git.manager.CommitCheck` (what the commit flow asks). The plan adds an adapter behind each and **no new port**. |
| The core imports no adapter; the composition root chooses | `compose.wire()` swaps `SemanticLint` and `SemanticlintCommitCheck` for the toolkit adapters. Nothing else names them. |
| Null object when nothing is installed | The toolkit is private and ster is public, so it is optional like `ster[semanticlint]` is. The adapter reports "not active" when the binary is absent and `Lint` answers "nothing found", as it does today. |
| Minimal dependencies | No Python dependency is added. The binary is found on `PATH` or at a configured path, and ster never downloads a private release. |

### What the plan must change to conform

1. **Only the findings come from the toolkit; fixes and shape authoring do not.** `Lint` has four facets: `config`, `report`, `fixes`, `shapes`.
   The toolkit supplies findings, which is the `report` facet and the data behind `overview`. It supplies no `fixes` (`fix_for` and `commands_for`,
   keyed on the nine semanticlint codes in `fixes.py`) and no `shapes` authoring (`shapes_author.py`, the `enforce` feature). Retiring semanticlint
   would silently retire auto-fix and rule authoring. The plan now says: these two facets stay in ster as ster code (they edit ster's model through
   commands), keyed on the toolkit's rule IDs instead of semanticlint's, with a mapping table kept in one module. Where a rule has no fix,
   the port already refuses by name.
2. **The `Lint` port lives in a driving module.** It is defined in `ster/tui/lint.py`, so the plugin imports `ster.tui`, and `architecture.yaml`
   lists `ster.plugins.semanticlint.service -> ster.tui.lint` in `known_violations`. The toolkit adapter must not repeat that. Before it is written,
   move the four `Lint*` protocols and `current()`/`install()` to an application-layer module, as its own `tidy(move)` commit; the TUI imports it from
   there. This deletes a known violation instead of adding one, and `check_architecture_ratchet` requires that when a listed module is edited.
3. **Text-first save is an application use case, not a UI write.** `CLAUDE.md` says every mutation goes through `TaxonomyService` so it is validated
   and undoable. Saving a file from the web editor is therefore a command (`ReplaceFileText`) in `ster/core/commands/`: it asks the pure semantic
   comparison whether the graph changed, writes the text through the `FileRepository` port, and rebuilds the model only when the graph changed.
   The comparison (graphs equal modulo blank-node renaming) is pure and belongs in the domain layer; no I/O. The HTTP endpoint in `ster.api`
   only calls the service.
4. **The web editor must not need the LSP gateway.** The plan's option A (toolkit serves LSP) is the right answer for other editors, and it is toolkit
   work. ster's own editor page needs less: the page keeps turtle-lsp's engine in the browser, takes its files from ster's endpoints, and shows the
   toolkit's findings as editor markers read from the same JSON. This removes the WebSocket relay and the second LSP server from ster's scope
   (YAGNI), and ster does not depend on phase 4.
5. **Third-party assets follow the `vendored` convention.** If ster ships turtle-lsp's editor page and `engine.wasm`, they go in `ster/vendored/assets`
   with version and SHA-512 in `vendored.json`, never reformatted, and its MIT licence text ships with them. The size of `engine.wasm` has not been measured
   and decides whether it ships inside the wheel or is fetched on first use.
6. **Config stays in one place.** `quality.json` (semanticlint) becomes `ontology.yml` (toolkit). ster writes it only through a migration command
   and reads findings, never rule configuration, so ster keeps no second copy of the rules.

### What the gates will require (so each pull request is planned for them)

- **Before any code:** `CLAUDE.md` requires me to rephrase, ask 3 to 5 questions, apply YAGNI, write the `.feature` file and the test list, and wait for
  your confirmation. Each phase below starts there.
- **One pull request per scope**, in this order, each shippable alone: (a) this document; (b) move the `Lint` port to the application layer
  (`tidy(move)`); (c) the toolkit adapter, behind a setting that keeps semanticlint the default; (d) the fixes and shape-authoring facets keyed on the
  toolkit's rule IDs; (e) text-first save with the semantic comparison; (f) the web editor page and `ctrl+e`; (g) the switch of the default and the
  removal of the semanticlint plugin, which deletes about 1,500 lines of plugin code and the eight `known_violations` lines that name semanticlint.
- **Touched god-functions are refactored first.** `compose.wire()` and `ster/tui/app/_lint.py` are touched by (c); if either is over the complexity
  limit, the refactor comes before the feature, in its own commit.
- **Mutation gate:** each new function gets direct tests and the test file is listed in `pytest_add_cli_args_test_selection` with
  `pytest.mark.mutation`. The JSON-to-issue mapping is the main target: one row per code, per severity, per scope.
- **Where the tests go:** the adapter in `tests/plugins`, the semantic comparison in `tests/taxonomy_core`, the endpoint in `tests/api`, scenarios in
  `tests/features/`. No file goes in the emptied top-level test folders.
- **Documentation:** the adapter is a new package inside `ster.plugins` (no new top-level module), so `plugins.md` is updated; `check_knowledge` and
  `render_architecture --check` must stay green. No line is added to `known_violations`.
- **Contract test:** the adapter's tests run against a recorded `lint --format json` document and against the real binary when it is present, so a
  toolkit change that breaks the shape fails ster's tests, not a user.

### Open points for the phase 5 questions

Answered, see "Decisions taken" above: the toolkit may be optional and separately installed; auto-fix is kept by re-keying the fixers; the web editor ships inside ster. Still open: whether the web editor's text save refuses only new errors or any error.
