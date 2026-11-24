"""The ``/timeline`` page — a navigable frieze of everything the graph dates.

Three layers, the separation :mod:`ster.viz_vowl` already keeps with Cytoscape:

* the **vendored library**, vis-timeline, downloaded once to ``~/.cache/ster``;
* the **application layer**, ``ster/viz_timeline/assets/timeline_app.js``, versioned here and
  never overwritten by a library bump;
* the **data layer**, injected as ``window.__STER_TIMELINE__``.

vis-timeline rather than a charting library because a frieze is what it *is*:
zoom from the hour to the century, lanes, overlap stacking and — the reason it
wins for a knowledge graph — an item body that is plain HTML, so a thumbnail and
a label arrive from the metadata with no rendering code of ster's own.

It is also the first dependency ster vendors that needs a stylesheet, hence
:func:`_vis_style_tag` beside :func:`_vis_script_tag`.
"""

from __future__ import annotations

import functools
import html
import json
from typing import TypedDict, Unpack

from ..viz_shared import bundled_text, embed_style, vendored

# Pinned, like the Cytoscape vendoring: a library that changes under a cached
# file is a bug report nobody can reproduce.
_VIS_VERSION = "8.5.6"
_VIS_JS_CDN = (
    f"https://cdnjs.cloudflare.com/ajax/libs/vis-timeline/{_VIS_VERSION}/"
    "vis-timeline-graph2d.min.js"
)
_VIS_CSS_CDN = (
    f"https://cdnjs.cloudflare.com/ajax/libs/vis-timeline/{_VIS_VERSION}/"
    "vis-timeline-graph2d.min.css"
)
_VIS_JS_FILE = "vendored/assets/vis-timeline-graph2d.min.js"  # shipped inside ster
_VIS_CSS_FILE = "vendored/assets/vis-timeline-graph2d.min.css"
_VIS_JS_CACHE = f"vis-timeline-{_VIS_VERSION}.js"
_VIS_CSS_CACHE = f"vis-timeline-{_VIS_VERSION}.css"


# The query the page opens with when none is given. Mirrors the map's default:
# ask for anything carrying the datatypes that announce a time, and let the
# server decide what each one means.
def _safe_json_for_script(data: object) -> str:
    """*data* as JSON, safe to splice straight into an inline ``<script>`` tag.

    ``json.dumps`` never escapes ``<``, ``>`` or ``&`` — a string value
    containing ``"</script>"`` would close the tag early and let whatever
    follows run as markup. *after*/*before* reach here from a query string
    the API layer already validates against a strict date/dateTime shape
    (``ster/api.py``'s ``timeline_page``), but that check belongs to one
    caller; a value that closes a `<script>` tag must be impossible to embed
    here regardless of who calls this function; a second caller with no such
    guard must not reopen the hole caught by CodeQL as a reflected XSS on
    this exact sink. The escapes are valid JSON either way — a JSON string
    may contain any ``\\uXXXX`` — so this changes nothing about what the page
    reads back, only what a browser's HTML parser sees on the way there.
    U+2028/U+2029 are escaped too: legal JSON, but a bare line separator
    inside a `<script>` block breaks some engines' parsing of the statement.
    """
    encoded = json.dumps(data)
    for unsafe, escaped in (
        ("<", "\\u003c"),
        (">", "\\u003e"),
        ("&", "\\u0026"),
        (" ", "\\u2028"),
        (" ", "\\u2029"),
    ):
        encoded = encoded.replace(unsafe, escaped)
    return encoded


DEFAULT_TIMELINE_QUERY = """\
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?thing ?name
WHERE {
  ?thing ?whenProperty ?when .
  FILTER (datatype(?when) IN (xsd:date, xsd:dateTime, xsd:dateTimeStamp,
                              xsd:gYear, xsd:gYearMonth))
  OPTIONAL { ?thing rdfs:label ?name }
}
LIMIT 5000
"""


def _vis_script_tag() -> str:
    """Inline vis-timeline, or a CDN tag when it could not be cached."""
    source = bundled_text(_VIS_JS_FILE) or vendored(_VIS_JS_CACHE, _VIS_JS_CDN)
    return f"<script>{source}</script>" if source else f'<script src="{_VIS_JS_CDN}"></script>'


def _vis_style_tag() -> str:
    """Inline vis-timeline's stylesheet, or a CDN link when it could not be cached."""
    source = bundled_text(_VIS_CSS_FILE) or vendored(_VIS_CSS_CACHE, _VIS_CSS_CDN)
    if source:
        return f"<style>{source}</style>"
    return f'<link rel="stylesheet" href="{_VIS_CSS_CDN}">'


@functools.lru_cache(maxsize=1)
def _app_js() -> str:
    """ster's own timeline application layer, from the versioned repo asset."""
    from importlib.resources import files  # noqa: PLC0415

    return (files("ster") / "viz_timeline" / "assets" / "timeline_app.js").read_text(
        encoding="utf-8"
    )


# What the page shows around the frieze itself; hidden when it is embedded in another page.
_EMBED_HIDDEN = ("header", "#qbox")


class PageOptions(TypedDict, total=False):
    """What opens the timeline page already narrowed or grouped; each is optional."""

    after: str | None
    before: str | None
    embed: bool
    group: str | None
    lane: str | None
    fold: str | None  # noqa: V107  # read through the page options


def render_timeline_html(query: str, items_url: str, **options: Unpack[PageOptions]) -> str:
    """The timeline page, primed with *query* and able to re-run it.

    The host that serves the page puts the token in a ``<meta>`` tag, so it stays out of browser
    history while letting the page call the server's own endpoints.

    *after*/*before* go into the same data blob rather than into the two
    ``<input>`` values directly: the app layer owns reading them from
    ``window.__STER_TIMELINE__``, so there is one place — not two markup spots
    plus the JSON — that can drift from what the page actually does with them.

    *items_url* is where the page asks for its dated items.

    *embed* hides the header and the query box, for showing the frieze inside another page: the
    frieze, its lanes and its item panel are unchanged.

    *group*, *lane* and *fold* open the page already grouped into swimlanes: the dimension of the
    swimlanes, the dimension of the lanes inside them, and which swimlanes start folded (``all`` or
    their keys). They go into the same data blob as the date bounds, for the same reason, and
    are validated before they get here (``ster.viz_timeline.time_shapes.is_dimension``).
    """
    return (
        _PAGE.replace("__QUERY__", html.escape(query, quote=True))
        .replace("__VIS_CSS__", _vis_style_tag())
        .replace("__VIS_JS__", _vis_script_tag())
        .replace(
            "__DATA__",
            "<script>window.__STER_TIMELINE__="
            + _safe_json_for_script(
                {
                    "after": options.get("after"),
                    "before": options.get("before"),
                    "group": options.get("group"),
                    "lane": options.get("lane"),
                    "fold": options.get("fold"),
                    "itemsUrl": items_url,
                }
            )
            + ";</script>",
        )
        .replace("__APP_JS__", _app_js())
        .replace("__EMBED__", embed_style(_EMBED_HIDDEN) if options.get("embed") else "")
    )


_PAGE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>ster — timeline</title>
__VIS_CSS__
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{background:#f1f5f9;color:#1e293b;font-family:system-ui,-apple-system,sans-serif;height:100vh;display:flex;flex-direction:column}
header{display:flex;align-items:center;gap:8px;padding:8px 12px;background:#f8fafc;border-bottom:1px solid #e2e8f0;flex-wrap:wrap}
header button{background:#fff;border:1px solid #cbd5e1;color:#475569;cursor:pointer;font-size:12px;padding:4px 10px;border-radius:5px}
header button:hover{background:#e2e8f0}
#range{display:flex;align-items:center;gap:5px;font-size:11px;color:#475569}
#range input{border:1px solid #cbd5e1;border-radius:5px;padding:3px 6px;font:inherit;color:inherit}
#status{font-size:11px;color:#64748b;margin-left:auto}
#lanes{display:flex;gap:5px;flex-wrap:wrap;padding:6px 12px;background:#f8fafc;border-bottom:1px solid #e2e8f0}
.ftbtn{background:transparent;border:1px solid #cbd5e1;color:#1e293b;border-radius:999px;cursor:pointer;font:inherit;font-size:11px;padding:2px 9px}
.ftbtn:hover{border-color:#1f5b80}
.ftbtn.on{background:#1f5b80;border-color:#1f5b80;color:#fff}
.fclear{border:0;background:none;color:#64748b;cursor:pointer;font:inherit;font-size:11px;text-decoration:underline}
#qbox{display:none;padding:8px 12px;background:#f8fafc;border-bottom:1px solid #e2e8f0}
#qbox.open{display:block}
header button.active{background:#1f5b80;border-color:#1f5b80;color:#fff}
#q{width:100%;height:120px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;border:1px solid #cbd5e1;border-radius:5px;padding:6px}
#main{flex:1;display:flex;min-height:0;position:relative}
/* The loading cover: over the frieze, under nothing else, gone when the data is drawn. */
#loading{position:absolute;inset:0;z-index:20;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;background:rgba(241,245,249,.94);color:#475569;font-size:12px}
#loading[hidden]{display:none}
#loading .spin{width:30px;height:30px;border:3px solid #cbd5e1;border-top-color:#1f5b80;border-radius:50%;animation:spin .9s linear infinite}
#loading-track{width:min(320px,70vw);height:8px;border-radius:999px;background:#e2e8f0;overflow:hidden}
#loading-bar{display:block;height:100%;width:0;background:#1f5b80;border-radius:999px;transition:width .25s ease-out}
#loading-pct{font-variant-numeric:tabular-nums;font-weight:600;color:#1f5b80}
@keyframes spin{to{transform:rotate(360deg)}}
@media (prefers-reduced-motion:reduce){#loading .spin{animation:none}#loading-bar{transition:none}}
#tl{flex:1;background:#fff;min-width:0}
#panel{display:none;width:26vw;min-width:220px;max-width:400px;overflow-y:auto;background:#f8fafc;border-left:1px solid #e2e8f0;position:relative}
#panel-close{position:absolute;top:6px;right:6px;background:#f8fafc;border:1px solid #e2e8f0;color:#64748b;cursor:pointer;border-radius:4px;padding:2px 7px}
.dp{padding:14px}
.dp-h2{font-size:15px;font-weight:600;color:#0f172a;margin-bottom:3px}
.dp-uri{font-size:10px;color:#94a3b8;word-break:break-all;margin-bottom:10px}
.dp-row{display:flex;justify-content:space-between;padding:3px 0;border-bottom:1px solid #f1f5f9;font-size:11px}
.dp-row span:first-child{color:#64748b}
.dp-note{white-space:pre-wrap;font-size:11px;line-height:1.45;margin-top:10px;color:#334155;font-family:inherit}
.vis-item .thumb{height:22px;width:22px;object-fit:cover;border-radius:3px;vertical-align:middle;margin-right:5px}
.vis-item .lbl{font-weight:600}
.vis-item .pred{color:#64748b;font-size:10px;margin-left:6px}
.vis-item.interval{background:#dbeafe;border-color:#60a5fa}
.vis-item.instant{background:#fef3c7;border-color:#fbbf24}
/* PROV-O moments, last so they win over the instant/interval pair: the shape
   still says instant or interval, the colour says this is the record of a fact
   rather than the fact. */
.vis-item.provenance{background:#ede9fe;border-color:#a78bfa;color:#3b0764}
.vis-item.provenance .pred{color:#6d28d9}
/* A single date is a dot and a bare label, so only periods read as boxes. Last,
   so it wins over the kind colours above; the dot keeps the colour instead. */
.vis-item.vis-point{background:transparent;border:none}
.vis-item.vis-dot.instant{border-color:#f59e0b}
.vis-item.vis-dot.provenance{border-color:#8b5cf6}
/* Swimlanes: a parent row per group, folded and unfolded from its label. */
#group{display:flex;align-items:center;gap:8px;font-size:11px;color:#475569}
#group[hidden]{display:none}
#group label{display:flex;align-items:center;gap:5px}
#group select{border:1px solid #cbd5e1;border-radius:5px;padding:3px 6px;font:inherit;color:inherit;background:#fff}
.vis-label.swimlane{font-weight:600;background:#eef2f7;cursor:pointer}
.vis-label.swimlane .cnt{font-weight:400;color:#64748b}
.vis-item.swimlane-summary{background:#cbd5e1;border-color:#94a3b8;color:#334155;opacity:.9}
.vis-item.swimlane-summary.vis-point{background:transparent}
.vis-item.swimlane-summary .lbl{font-weight:500}
/* A period too narrow for its label: the label sits past the box's right edge. */
.vis-item.vis-range.beside .vis-item-overflow{overflow:visible}
.vis-item.vis-range.beside .vis-item-content{margin-left:100%}
</style>
__EMBED__
</head>
<body>
<header>
  <strong style="font-size:13px">Timeline</strong>
   <button id="fit">Fit to data</button>
   <button id="toggle-q">Query</button>
   <button id="toggle-auxiliary">Provenance &amp; annotations</button>
   <span id="group" hidden>
     <label>Group by <select id="group-by"></select></label>
     <label>Lanes <select id="lane-by"></select></label>
   </span>
   <button id="fold-all" type="button" hidden>Fold all</button>
   <button id="unfold-all" type="button" hidden>Unfold all</button>
   <button id="copy-link" type="button" hidden>Copy link</button>
   <button id="run">Run</button>
   <span id="range">
     <label>After <input id="after" type="date"></label>
     <label>Before <input id="before" type="date"></label>
     <button id="clear-range" type="button">clear</button>
   </span>
  <span id="status"></span>
</header>
<div id="qbox"><textarea id="q">__QUERY__</textarea></div>
<div id="lanes"></div>
<div id="main">
  <div id="tl"></div>
  <!-- In the markup, not drawn by the script: the page inlines a large library and the first
       paint comes before any of ster's code runs, so this is what a slow load shows. -->
  <div id="loading" role="status" aria-live="polite">
    <div class="spin" aria-hidden="true"></div>
    <div id="loading-msg">Loading the timeline…</div>
    <div id="loading-track"><i id="loading-bar"></i></div>
    <div id="loading-pct">0%</div>
  </div>
  <div id="panel"><button id="panel-close">×</button></div>
</div>
__VIS_JS__
__DATA__
<script>__APP_JS__</script>
</body>
</html>
"""
