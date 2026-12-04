# ster

**Software**
[![CI](https://github.com/RDFLib/ster/actions/workflows/ci.yml/badge.svg)](https://github.com/RDFLib/ster/actions/workflows/ci.yml)
[![codecov](https://codecov.io/gh/RDFLib/ster/branch/main/graph/badge.svg)](https://codecov.io/gh/RDFLib/ster/branch/main)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![PyPI](https://img.shields.io/pypi/v/ster)](https://pypi.org/project/ster/)
[![Python](https://img.shields.io/pypi/pyversions/ster)](https://pypi.org/project/ster/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**Built with**
[![rdflib](https://img.shields.io/pypi/v/rdflib?label=rdflib&color=orange)](https://github.com/RDFLib/rdflib)
[![pyoxigraph](https://img.shields.io/pypi/v/pyoxigraph?label=pyoxigraph&color=8a63d2)](https://github.com/oxigraph/oxigraph)
[![Textual](https://img.shields.io/pypi/v/textual?label=Textual&color=5a4fcf)](https://github.com/textualize/textual)
[![turtle-lsp](https://img.shields.io/github/v/release/abhishekkundu25/turtle-lsp?label=turtle-lsp&color=e56b6f)](https://github.com/abhishekkundu25/turtle-lsp)
[![Cytoscape.js](https://img.shields.io/github/v/tag/cytoscape/cytoscape.js?label=Cytoscape.js&color=00a6a6)](https://github.com/cytoscape/cytoscape.js)
[![Leaflet](https://img.shields.io/github/v/release/Leaflet/Leaflet?label=Leaflet&color=199900)](https://leafletjs.com)
[![vis-timeline](https://img.shields.io/npm/v/vis-timeline?label=vis-timeline&color=3a86ff)](https://github.com/visjs/vis-timeline)

```
   _____ ______ ______ ____
  / ___//_  __// ____// __ \
  \__ \  / /  / __/  / /_/ /
 ___/ / / /  / /___ / _, _/
/____/ /_/  /_____//_/ |_|

  [ Breton: "Meaning" or "Sense" ]
  [  Semantic Knowledge Editor  ]
```

**ster** is a terminal editor for semantic knowledge bases. Build and explore
[SKOS](https://www.w3.org/TR/skos-reference/) taxonomies and
[OWL](https://www.w3.org/TR/owl2-overview/) ontologies together in one
full-screen app, check them as you type, and see them as graphs, maps and
timelines in your browser. No database required.

> *ster* is the Breton word for *meaning*, with homonyms for *river* and *star* —
> keep the flow, and follow your star.

## Main features

- **One tree for SKOS and OWL.** Concept schemes, concepts, classes, individuals and properties side by side.
  Create, rename, move, delete and edit anything in place; a concept can also be a class (a pun).
- **Live quality checks.** [turtle-lsp](https://github.com/abhishekkundu25/turtle-lsp) marks each entity by its worst
  problem. Your own **SHACL rules** (any shapes file in the project) are reported as errors too.
- **Use your own editor.** Press `e` to open the project in VS Code, Cursor, Windsurf, VSCodium or Zed. ster can
  set up the turtle-lsp extension for you, and follows what the editor saves.
- **Views in the browser.** Graph (`g`), map (`m`) and timeline (`t`), drawn from the file and refreshed when it changes.
- **SPARQL.** A query editor with autocomplete, results you can open as a map or a timeline, export to CSV.
- **Ask your AI agent.** A read-only [MCP](https://modelcontextprotocol.io) endpoint lets the agent you already use
  answer questions about your ontology. You bring the agent and the keys.
- **Browse a SPARQL endpoint.** Read-only, with a cost estimate before anything is fetched.
- **Big files, no fuss.** A Rust parser and a binary cache; Turtle, N-Triples, RDF/XML, JSON-LD and OWL/XML.
- **History and CI.** A visual diff of a file's Git history, and `ster lint` and `ster init-ci` for your pipeline.

## Screenshots

<p align="center"><img src="https://raw.githubusercontent.com/RDFLib/ster/main/docs/images/ster-tree.svg" alt="The ster tree editor: one tree of classes and individuals, with the detail and quality panel of the selected class" width="100%"></p>
<p align="center"><em>One tree for SKOS and OWL, with a detail panel and quality and coverage of the selected entity.</em></p>

<p align="center"><img src="https://raw.githubusercontent.com/RDFLib/ster/main/docs/images/ster-problems.svg" alt="The Problems window listing four SHACL violations: a class needs a comment" width="100%"></p>
<p align="center"><em>A SHACL rule from the project's <code>shapes</code> folder, reported as errors when the file opens.</em></p>

<p align="center"><img src="https://raw.githubusercontent.com/RDFLib/ster/main/docs/images/ster-graph.jpg" alt="The graph view in the browser: classes as circles, individuals around them" width="100%"></p>
<p align="center"><em>The graph view (<code>g</code>), with the detail panel and search.</em></p>

## Installation

ster is a command-line app, so the cleanest install is as an isolated
[uv](https://docs.astral.sh/uv/) tool: no virtualenv to manage, and `ster` goes straight on your `PATH`.
It needs Python 3.12 or later.

```bash
uv tool install ster        # install
uv tool upgrade ster        # update to the latest release
uvx ster                    # or run once, without installing
```

Prefer pip? `pip install ster` works too (`pip install -U ster` to upgrade).

The release wheels for macOS, Linux and Windows carry the [turtle-lsp](https://github.com/abhishekkundu25/turtle-lsp)
program that does the checks, so there is nothing else to install. Setting up the editor extension (the `e` key) builds
it with [Node.js](https://nodejs.org), which ster asks for only then.

**Installing from a source checkout:** the checks run on the `turtle-lsp` program, which the release wheels carry. A
plain `uv tool install --from . ster` builds through an sdist and leaves it out, so the checks stay off unless
`turtle-lsp` is on your `PATH`. To bundle it, fetch the pinned program and build the wheel for your platform directly:

```bash
python3 scripts/fetch_turtle_lsp.py --here
STER_WHEEL_PLATFORM=macosx_11_0_arm64 uv build --wheel      # your platform's wheel tag
uv tool install --force --reinstall dist/ster-*.whl
```

### Windows

Use [Windows Terminal](https://aka.ms/terminal) (the old `cmd.exe` window draws the screen badly). In PowerShell,
install uv once, then open a new tab so `uv` is on your `PATH`:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Then install ster the same way as elsewhere:

```powershell
uv tool install ster        # install
uv tool upgrade ster        # update to the latest release
ster path\to\file.ttl
```

- `pip install ster` works too if Python is already on your machine.
- `ster desktop` (the native window) needs the `desktop` extra: `uv tool install "ster[desktop]"`. It uses
  WebView2, which comes with Windows 11 and recent Windows 10.
- The `e` key opens your folder in VS Code, Cursor, Windsurf, VSCodium or Zed, so the editor's command (`code`,
  `cursor`, `windsurf`, `codium` or `zed`) must be on your `PATH` (the VS Code installer offers to add it).

## Quick start

```bash
ster                          # a home screen with the ontology files in this folder
ster my-ontology.ttl          # open a file (or a folder, opened whole)
```

Inside the editor, press `?` for the full keymap. The essentials:

| Key | Does |
|---|---|
| `/` | Search for an entity |
| `.` | Actions for the selected item (add, rename, move, delete…) |
| `F10` | The menu bar |
| `g` `m` `t` | Open the graph, the map or the timeline in the browser |
| `s` | The SPARQL query screen |
| `!` | The problems list, with fixes where there is one |
| `e` | Open the project folder in your code editor |
| `a` | Ask your AI agent |
| `o` | Open another file |
| `q` | Quit |

## More on the features

### The editor

- **Puns (class ⇔ concept).** An entity can be both an OWL class and a SKOS concept; promote or demote it with one action.
- **Tag individuals with concepts.** Link named individuals to SKOS concepts (`dcterms:subject`), one at a time or in bulk.
- **Markdown notes.** Attach notes to any entity with a full-screen editor and a live preview.
- **Quality and coverage.** Hover a node for its issue count; open it for the full list and its label, comment and
  property-fill coverage.

### Check your ontology

turtle-lsp checks every Turtle file under the project folder. SHACL shapes found there are applied too, and a
violation shows up like any other problem: in ster, in your editor and in `ster lint`. `ster init-ci` writes a
GitHub Actions workflow that runs the same checks.

### Edit in your own editor

Press `e` and pick an editor if several are installed. For a VS Code editor without ster's turtle-lsp extension, ster
offers to write, build and install it for you (it needs Node.js), then opens the folder. When the editor saves a file,
ster reloads it, and the open graph, map and timeline pages follow and say which file changed.

### In the browser

| Key | View | What it draws |
|---|---|---|
| `g` | **Graph** | The class and property graph (Cytoscape) |
| `m` | **Map** | Everything the file locates, read from GeoSPARQL literals, with the tile layers the file declares |
| `t` | **Timeline** | Everything the file dates, as a zoomable frieze: one lane per class, thumbnails and notes from the metadata |

Each view refuses to open on a file that has nothing to show, rather than presenting an empty canvas. From the SPARQL
screen the same views open on the current result: `ctrl+g` for the map, `ctrl+t` for the timeline.

---

## Ask your AI agent about your ontology

ster exposes a **read-only [MCP](https://modelcontextprotocol.io) endpoint**, so
whichever AI agent you already use can answer questions about the ontology you
are editing. ster provides the
context; you bring your own agent, your own model and your own keys. No AI
provider is bundled, and nothing is sent anywhere by ster itself.

The endpoint comes up on its own when you open a file in the TUI (or run
`ster serve`). Point an agent at it once:

```bash
claude mcp add --transport http ster http://127.0.0.1:8765/mcp \
  --header "Authorization: Bearer $(cat ~/.config/ster/api_token)"
```

Any MCP-capable client works the same way — the endpoint is plain JSON-RPC over
HTTP, guarded by the same bearer token as the rest of the API.

| Tool | Answers |
|---|---|
| `get_overview` | "What is in this file?" — counts, schemes, languages |
| `get_entity` | Full detail for one URI (SKOS concepts *and* OWL classes) |
| `search_entities` | Resolve a name you mention into a URI |
| `get_vocabulary` | "What predicates does this file actually use?" — prefixes, types and language tags, so a query is built on the real vocabulary instead of a guess |
| `run_sparql` | Anything else — `SELECT` / `ASK` only |

**Grounded queries, any agent.** Ontologies differ in vocabulary: labels sit on
`skos:prefLabel` or `rdfs:label`, hierarchy on `skos:broader` or
`rdfs:subClassOf`, and the labels may be tagged `@fr` rather than `@en`. An agent
that assumes wrong writes a query that parses cleanly and returns nothing. ster
answers those questions from the file itself via `get_vocabulary`, and tells
every client to ask them first through the MCP `instructions` field — so this
works with any MCP-capable agent, not only the one you happen to use.

**Read-only by design.** There are no write tools, SPARQL update forms are
refused, and the endpoint rejects browser requests from foreign origins (the
DNS-rebinding defence the MCP spec requires). An agent can read your ontology
and answer questions about it; it cannot change it.

---

## Browse a SPARQL endpoint

No file? Point ster at a triple store (GraphDB, Fuseki, …) and browse, query and
draw what it holds, read-only:

```bash
ster show --endpoint https://graphdb.example/repositories/arch          # default graph
ster show -e https://graphdb.example/repositories/arch --graph https://example.org/graphs/arch
ster show -e https://graphdb.example/repositories/arch --query my.rq    # your own CONSTRUCT
ster show -e URL --limit 20000 --header 'Authorization: Bearer …'
ster inspect URL                                                        # look, read nothing
```

Before reading, ster can ask the endpoint about itself (`ster inspect URL`, and the menu does it
for you): how many triples it holds and which named graphs, in about a second, with what
reading would take in **time and memory** (about 2 s + 0.15 ms and 120 MB + 4 KB per
triple, measured on a 228 761-triple endpoint: 35 s and 1.0 GB) next to how much memory
this machine has to spare. The menu then offers a quick preview, everything, a time budget
("as much as loads in a minute") or a number of your own, and refuses what would not fit
rather than failing halfway. An explicit `--limit` too large for the machine is refused
before anything is read, with the number that fits.

ster sends one CONSTRUCT and keeps the answer in memory, so it is a **snapshot**:
press `R` in the viewer to fetch again, and editing is refused (there is no file
to save to). `--limit` caps the triples fetched for the default and named-graph
forms (default 100,000, or the last value you chose in the menu), and ster tells
you when it was reached. Headers are sent as given and never saved. The same
flow is in the file list as *Open a SPARQL endpoint*.

For scripts and CI, a failure prints one line to stderr, leaves stdout empty and
uses ster's exit codes: **2** for a URL, header or option that cannot be sent (a
malformed URL, a `user:password@` in the URL, a bad `--header`), **3** when the
endpoint cannot be reached or refuses (DNS, refused, an HTTP error with the
server's own message, a redirect, a timeout, a dropped connection), **4** when it
answers with something that is not RDF. `--timeout SECONDS` (default 600) bounds
both the wait for an answer and the whole transfer. ster never follows a
redirect (a header would travel to the new host); the error names the new URL.
Credentials and query strings are left out of every message, so pass tokens with
`--header`, never in the URL.

## Supported formats

| Extension | Format |
|---|---|
| `.ttl` | Turtle (recommended) |
| `.nt` | N-Triples (fastest for large files) |
| `.rdf` / `.xml` | RDF/XML |
| `.jsonld` / `.json` | JSON-LD |
| `.owl` | OWL/XML |

### Large Files & Performance
For large ontologies or taxonomies (over 100k triples), `ster` provides several performance boosts out of the box:
- **Fast Rust Parsing**: `ster` uses the high-performance Oxigraph engine automatically for near-instant RDF parsing.
- **N-Triples Acceleration**: Reading `.nt` files is significantly faster than Turtle for massive datasets. Use `ster convert large.ttl large.nt` to switch.
- **Binary Caching**: After the first successful parse, a secure binary cache is created. Subsequent loads are near-instant (typically under 2s for 150MB+ files).

## Key dependencies

| Package | Role |
|---|---|
| [rdflib](https://github.com/RDFLib/rdflib) | RDF serialisation and the SPARQL engine |
| [pyoxigraph](https://github.com/oxigraph/oxigraph) | Fast Rust parser for large files |
| [Textual](https://github.com/textualize/textual) | The terminal UI framework |
| [turtle-lsp](https://github.com/abhishekkundu25/turtle-lsp) | The checks (Turtle, SPARQL, SHACL); bundled in the release wheels |
| [FastAPI](https://fastapi.tiangolo.com) and [uvicorn](https://www.uvicorn.org) | The local server behind the browser views, the API and the MCP endpoint |
| [Cytoscape.js](https://github.com/cytoscape/cytoscape.js) | The graph view |
| [Leaflet](https://leafletjs.com) | The map view |
| [vis-timeline](https://github.com/visjs/vis-timeline) | The timeline view |

---

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for the full workflow.

```bash
git clone https://github.com/RDFLib/ster.git
cd ster
uv sync --extra dev
bash scripts/install-hooks.sh   # git pre-push hook (once per clone)
bash scripts/ci.sh              # full local gate: lint · types · security · tests · coverage
```

The local gate mirrors GitHub Actions (ruff · mypy · bandit + pip-audit ·
pytest; CI runs them on Python 3.13), and a pre-push hook blocks any push
without a passing run in the last 24 hours. Coverage is reported to
[Codecov](https://codecov.io/gh/RDFLib/ster).

Release notes live in the [GitHub releases](https://github.com/RDFLib/ster/releases).

## Optional plugins

- Live ontology-quality checks come with ster: the platform wheels carry the pinned `turtle-lsp` program.
- Semantic History reads a tracked RDF file's Git history as additions, modifications, renames,
  deprecations, and removals. It ships with ster (and with the desktop apps); it needs `git` on the path.

### Semantic History keybindings

When viewing history in TUI mode (`🕘 Semantic History`):

| Key | Action |
|---|---|
| `h` | Open interactive visual HTML diff in browser (all changes) |
| `a` | Open visual diff for added elements only |
| `d` | Open visual diff for deleted elements only |
| `u` | Open visual diff for updated elements only |
| `r` | Toggle raw unified git diff hunk |
| `q` / `Esc` | Close history screen |

## License

[MIT](LICENSE)
