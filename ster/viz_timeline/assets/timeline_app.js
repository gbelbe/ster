/* ster — timeline application layer.
 *
 * Reads everything from window.__STER_TIMELINE__ and talks to the same server
 * that served the page. Kept free of vis-timeline internals beyond the public
 * Timeline/DataSet constructors, so the vendored library can be swapped without
 * touching this file — the separation graph_app.js already keeps with Cytoscape.
 */
(function () {
  'use strict';

  var CFG = window.__STER_TIMELINE__ || {};
  /* The token is baked into the data blob by the legacy /timeline page, and put in a <meta> tag by the host that
     serves the tool's page (/views/timeline/); the data route differs the same way. */
  var META = document.querySelector('meta[name="ster-api-token"]');
  var TOKEN = CFG.token || (META && META.content) || '';
  var ITEMS_URL = CFG.itemsUrl || '/api/timeline';
  /* `chosen` holds the lanes the reader picked, never the ones they dropped —
     the map's model, and the reason its filter strip can be unclicked. An
     opt-out set cannot: the lane leaves the view, the button is rebuilt from
     what is left, and the only control that could bring it back has gone with
     it. Empty means no filter, so the page opens showing everything. */
  var state = {
    items: [], lanes: [], chosen: {}, showAuxiliary: false, timeline: null, groups: null, data: null,
    beside: {}, widths: {}, uris: [], after: CFG.after || '', before: CFG.before || '',
    /* Swimlanes: `groupBy` is the link the reader chose (an IRI, or ^IRI to follow it
       backwards); `folded` holds the swimlanes they closed, by group id, so a redraw
       (a filter, the range) opens the page the way they left it. */
    note: '', groupBy: CFG.group || '', laneBy: CFG.lane || 'class', groupings: [], folded: {},
    /* What a link says about folding: `all`, or the swimlanes' own keys. It is only a
       default: a swimlane the reader has since opened or closed is in `folded`, which wins. */
    foldDefault: CFG.fold === 'all',
    foldKeys: (CFG.fold && CFG.fold !== 'all' && CFG.fold !== 'none') ? CFG.fold.split(',').map(unkey) : []
  };
  /* A swimlane key may contain a comma ("Smith, John"), so each key is percent-encoded
     inside the comma-separated list. A key a person typed raw still works: a '%' that is
     not an escape is left as it is. */
  function unkey(k) { try { return decodeURIComponent(k); } catch (e) { return k; } }

  function el(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }
  function status(text) { el('status').textContent = text; }

  /* The loading cover. The percentage is honest about what it is: it moves through the
     steps (query, moments, drawing) and, while a response downloads, with the bytes that
     have arrived; while the server is working and nothing can be measured it creeps toward
     the end of that step without reaching it, beside a clock. It never goes backwards and
     never says 100% until the frieze is drawn. */
  var loading = { pct: 0, ceiling: 0, msg: 'Loading the timeline…', since: Date.now(), timer: null };
  function tick() {
    if (loading.pct < loading.ceiling) loading.pct += (loading.ceiling - loading.pct) * 0.1;
    el('loading-bar').style.width = loading.pct + '%';
    el('loading-pct').textContent = Math.round(loading.pct) + '%';
    el('loading-msg').textContent = loading.msg + ' · ' + ((Date.now() - loading.since) / 1000).toFixed(1) + ' s';
  }
  function busy(pct, msg, ceiling) {
    var box = el('loading');
    if (box.hidden) { box.hidden = false; loading.pct = 0; loading.since = Date.now(); }
    if (msg) loading.msg = msg;
    loading.pct = Math.max(loading.pct, Math.min(pct, 99));
    loading.ceiling = Math.max(loading.pct, Math.min(ceiling || 0, 99));
    if (!loading.timer) loading.timer = setInterval(tick, 250);
    tick();
  }
  function idle() {
    if (loading.timer) { clearInterval(loading.timer); loading.timer = null; }
    el('loading').hidden = true;
  }
  /* Lets the browser paint the cover before a long synchronous step (drawing a big
     frieze) takes the thread: without it the last message is never seen. A tab in the
     background (a link opened in a new tab) never runs animation frames, so waiting on
     one alone would leave the page stuck here until the reader switched to it; the timer
     is what lets the drawing go ahead there. */
  function paint() {
    return new Promise(function (done) {
      var finished = false;
      function go() { if (!finished) { finished = true; done(); } }
      requestAnimationFrame(function () { setTimeout(go, 0); });
      setTimeout(go, 100);
    });
  }
  /* A JSON body read as it arrives, so the bar can follow the download when the server says
     how big it is (Content-Length), and still works when it does not. */
  async function readJson(r, from, to) {
    var total = Number(r.headers.get('Content-Length')) || 0;
    if (!r.body || !r.body.getReader || !total) return r.json();
    var reader = r.body.getReader(), chunks = [], got = 0;
    for (;;) {
      var part = await reader.read();
      if (part.done) break;
      chunks.push(part.value); got += part.value.length;
      busy(from + (to - from) * Math.min(got / total, 1), null, to);
    }
    var all = new Uint8Array(got), at = 0;
    chunks.forEach(function (c) { all.set(c, at); at += c.length; });
    return JSON.parse(new TextDecoder().decode(all));
  }

  function headers() {
    var h = { 'Content-Type': 'application/json' };
    if (TOKEN) h.Authorization = 'Bearer ' + TOKEN;
    return h;
  }

  /* The query runs through the server's own read-only endpoint, not /mcp:
     MCP is how an agent talks to this server, a page is not an agent. */
  async function runQuery(sparql) {
    var r = await fetch('/api/sparql_query', {
      method: 'POST', headers: headers(), body: JSON.stringify({ query: sparql })
    });
    if (!r.ok) throw new Error('query failed: ' + r.status);
    return readJson(r, 5, 30);
  }

  /* after/before travel with every resolution, not just the first: they filter
     which *moments* of an already-selected entity come back (server-side, in
     ster.viz_timeline.time_shapes — see its docstring for why an entity dated twice cannot
     be split any other way), so changing the range has to ask again rather
     than hide rows the client already has. Empty means unbounded, same as the
     server's own default. */
  async function resolve(uris) {
    var r = await fetch(ITEMS_URL, {
      method: 'POST', headers: headers(),
      body: JSON.stringify({
        uris: uris, after: state.after || null, before: state.before || null,
        group_by: state.groupBy || null, lane_by: state.laneBy || 'class'
      })
    });
    if (!r.ok) throw new Error('timeline failed: ' + r.status);
    return readJson(r, 40, 80);
  }

  function urisOf(result) {
    var seen = {}, out = [];
    (result.rows || []).forEach(function (row) {
      row.forEach(function (cell) {
        if (typeof cell === 'string' && /^(https?:\/\/|urn:)/.test(cell) && !seen[cell]) {
          seen[cell] = 1; out.push(cell);
        }
      });
    });
    return out;
  }

  /* An item's body is HTML, which is the whole reason for choosing a DOM-based
     timeline: a thumbnail and a label come straight from the metadata with no
     rendering code of ster's own. */
  function content(item) {
    var img = item.image
      ? '<img class="thumb" src="' + esc(item.image) + '" alt="" loading="lazy">' : '';
    return img + '<span class="lbl">' + esc(item.label) + '</span>' +
      '<span class="pred">· ' + esc(item.predicateLabel) + '</span>';
  }

  function tooltip(item) {
    var when = item.end ? item.start + ' → ' + item.end : item.start;
    var note = item.note ? '\n\n' + item.note.slice(0, 400) : '';
    return item.label + '\n' + item.predicateLabel + ' : ' + when + note;
  }

  /* Provenance wins over the instant/interval pair it is drawn with: a reader
     scanning the frieze needs to see at a glance which marks are the record of
     a fact rather than the fact itself, and the shape already says which of the
     two it is. */
  function classOf(item) {
    return item.kind + (item.provenance ? ' provenance' : '') + (state.beside[item.id] ? ' beside' : '');
  }

  /* A label's width on screen, measured once in a hidden item so it picks up
     the same stylesheet the timeline draws with. */
  var measurer = null;
  function labelWidth(item) {
    if (!(item.id in state.widths)) {
      if (!measurer) {
        measurer = document.createElement('div');
        measurer.className = 'vis-item vis-range';
        measurer.style.visibility = 'hidden';
        measurer.innerHTML = '<div class="vis-item-content"></div>';
        document.body.appendChild(measurer);
      }
      measurer.firstChild.innerHTML = content(item);
      state.widths[item.id] = measurer.firstChild.offsetWidth;
    }
    return state.widths[item.id];
  }

  /* A period too short on screen for its label shows the label just past its
     right edge. The `beside` class lets the box overflow, which is
     vis-timeline's own mode for text wider than its item: stacking then
     reserves the label's room, so it never lands on the next item. Checked
     again after every zoom, since a box that was too narrow may now fit. */
  function placeLabels() {
    var win = state.timeline.getWindow();
    var panel = el('tl').querySelector('.vis-panel.vis-center');
    if (!panel) return;
    var pxPerMs = panel.clientWidth / (win.end - win.start);
    var changes = [];
    visible().forEach(function (i) {
      if (!i.end) return;
      var span = (vis.moment(i.end).valueOf() - vis.moment(i.start).valueOf()) * pxPerMs;
      var beside = span < labelWidth(i);
      if (beside !== Boolean(state.beside[i.id])) {
        state.beside[i.id] = beside;
        changes.push({ id: i.id, className: classOf(i) });
      }
    });
    if (changes.length) state.data.update(changes);
  }

  function anyChosen() { return Object.keys(state.chosen).length > 0; }

  /* The auxiliary switch and the lane filter are asked separately, because the
     lane buttons have to be built from everything the switch admits — including
     the lanes nobody picked, which is what keeps them clickable a second time. */
  function admitted() {
    return state.items.filter(function (i) { return state.showAuxiliary || !i.auxiliary; });
  }

  function visible() {
    var filtering = anyChosen();
    return admitted().filter(function (i) { return !filtering || state.chosen[i.group]; });
  }

  /* Without a grouping, one lane per class — the page as it always was. */
  function flatGroups(shown) {
    var list = [], seen = {};
    shown.forEach(function (i) {
      if (!seen[i.group]) { seen[i.group] = 1; list.push({ id: i.group, content: esc(i.groupLabel) }); }
    });
    return { list: list, lanes: list.length, swimlanes: 0 };
  }

  /* With one, each swimlane is a parent row holding its class lanes as nested
     groups: vis-timeline draws the fold control on the parent's label and hides
     the nested rows when it is closed. Stories linked to nothing are not dropped;
     they sit in a swimlane of their own, last, named for what they lack. */
  function isFolded(pid) {
    if (pid in state.folded) return state.folded[pid];
    return state.foldDefault || state.foldKeys.indexOf(pid.slice(3)) >= 0;
  }
  function swimlaneId(i) { return 'sw|' + (i.swimlane || ''); }
  function itemGroup(i) { return state.groupBy ? swimlaneId(i) + '|' + i.group : i.group; }

  function swimlaneGroups(shown) {
    var parents = {}, kids = {}, lanes = 0;
    shown.forEach(function (i) {
      var pid = swimlaneId(i);
      var cid = itemGroup(i);
      if (!parents[pid]) {
        parents[pid] = { id: pid, label: i.swimlaneLabel, none: !i.swimlane, nested: [], count: 0 };
      }
      parents[pid].count++;
      if (!kids[cid]) {
        kids[cid] = { id: cid, label: i.groupLabel };
        parents[pid].nested.push(kids[cid]);
        lanes++;
      }
    });
    var ordered = Object.keys(parents).map(function (k) { return parents[k]; }).sort(function (a, b) {
      return (a.none - b.none) || a.label.localeCompare(b.label);
    });
    var list = [], rank = 0;
    ordered.forEach(function (p) {
      p.nested.sort(function (a, b) { return a.label.localeCompare(b.label); });
      list.push({
        id: p.id, order: rank++, className: 'swimlane',
        content: esc(p.label) + ' <span class="cnt">(' + p.count + ')</span>',
        nestedGroups: p.nested.map(function (k) { return k.id; }),
        showNested: !isFolded(p.id)
      });
      p.nested.forEach(function (k) { list.push({ id: k.id, order: rank++, content: esc(k.label) }); });
    });
    return { list: list, lanes: lanes, swimlanes: ordered.length };
  }

  /* A folded swimlane would otherwise be an empty row. Its own row carries one
     bar from its first moment to its last, so closing it still says when and how
     much; the bar stays when it is open, as the summary line of a Gantt chart. */
  function summaries(shown) {
    var spans = {};
    shown.forEach(function (i) {
      var pid = swimlaneId(i);
      var end = i.end || i.start;
      var s = spans[pid] || (spans[pid] = { start: i.start, end: end, count: 0 });
      if (i.start < s.start) s.start = i.start;
      if (end > s.end) s.end = end;
      s.count++;
    });
    return Object.keys(spans).map(function (pid) {
      var s = spans[pid];
      var range = s.end > s.start;
      return {
        id: 'sum|' + pid, group: pid, start: s.start, end: range ? s.end : undefined,
        type: range ? 'range' : 'point', selectable: false, className: 'swimlane-summary',
        content: '<span class="lbl">' + s.count + ' moment' + (s.count === 1 ? '' : 's') + '</span>',
        title: s.count + ' moments, ' + s.start + (range ? ' → ' + s.end : '')
      };
    });
  }

  function draw() {
    var shown = visible();
    var groups = state.groupBy ? swimlaneGroups(shown) : flatGroups(shown);
    /* A period is a box spanning its dates; a single date is a `point` — a dot
       on the date with the label starting beside it. A `box` hung its line from
       the middle of the label and looked like a period of its own. */
    var items = shown.map(function (i) {
      return {
        id: i.id, group: itemGroup(i), start: i.start,
        end: i.end || undefined,
        type: i.end ? 'range' : 'point',
        content: content(i), title: tooltip(i),
        className: classOf(i)
      };
    });
    var container = el('tl');
    if (state.timeline) {
      state.timeline.off('rangechanged', placeLabels);
      state.timeline.destroy();
    }
    if (state.groupBy) items = items.concat(summaries(shown));
    state.groups = new vis.DataSet(groups.list);
    state.data = new vis.DataSet(items);
    /* The library folds a swimlane when its label is clicked and writes the new
       state back to the group; remembering it here is what keeps it folded
       through the next redraw. */
    state.groups.on('update', function (_event, props) {
      (props.data || []).forEach(function (g) {
        if (g.nestedGroups) state.folded[g.id] = g.showNested === false;
      });
    });
    /* min/max are vis-timeline's own bound: past a filtered range, the items
       are already gone (resolved server-side), but the reader could still drag
       or zoom the empty space beyond them as if more data were one pan away.
       Clamping the navigable range to the same bound removes that dead end
       instead of ster reimplementing what the library already does for it. */
    var opts = {
      /* vis-timeline sanitises item content and strips attributes it does not
         know, which silently removed every class and left the label and the
         predicate running together. Narrowing the filter rather than disabling
         it: ster escapes every value it interpolates, and the library still
         guards against anything a label smuggles in. */
      xss: {
        disabled: false,
        filterOptions: {
          whiteList: { span: ['class'], img: ['src', 'class', 'alt', 'loading'] }
        }
      },
      stack: true, zoomKey: '', orientation: 'top', groupOrder: 'order',
      margin: { item: 6, axis: 12 },
      tooltip: { followMouse: true, overflowMethod: 'flip' },
      zoomMin: 1000 * 60 * 60,            /* an hour */
      zoomMax: 1000 * 60 * 60 * 24 * 365 * 200  /* two centuries */
    };
    if (state.after) opts.min = state.after;
    if (state.before) opts.max = state.before;
    state.timeline = new vis.Timeline(container, state.data, state.groups, opts);
    state.timeline.on('select', function (props) {
      var id = props.items && props.items[0];
      if (!id) return;
      var hit = state.items.filter(function (i) { return i.id === id; })[0];
      if (hit) detail(hit);
    });
    state.timeline.on('rangechanged', placeLabels);
    if (items.length) state.timeline.fit({ animation: false });
    placeLabels();
    status(shown.length + ' moments · ' + groups.lanes + ' lanes' +
      (state.groupBy ? ' · ' + groups.swimlanes + ' swimlanes' : '') +
      (state.note ? ' · ' + state.note : ''));
    el('fold-all').hidden = el('unfold-all').hidden = !state.groupBy;
  }

  /* Every lane the auxiliary switch admits, picked or not. Counts are of what
     that lane would contribute, so they do not move as lanes are chosen — a
     count that changed with the selection would be counting the filter. */
  function lanes() {
    var box = el('lanes');
    box.innerHTML = '';
    if (state.laneBy === 'none') return;  /* one row per swimlane: no lanes to filter by */
    var counts = {};
    admitted().forEach(function (item) {
      if (!counts[item.group]) counts[item.group] = { uri: item.group, label: item.groupLabel, count: 0 };
      counts[item.group].count++;
    });
    Object.keys(counts).sort(function (a, b) {
      return counts[a].label.localeCompare(counts[b].label);
    }).forEach(function (uri) {
      var lane = counts[uri];
      var b = document.createElement('button');
      b.className = 'ftbtn' + (state.chosen[lane.uri] ? ' on' : '');
      b.textContent = lane.label + ' (' + lane.count + ')';
      b.onclick = function () {
        if (state.chosen[lane.uri]) delete state.chosen[lane.uri];
        else state.chosen[lane.uri] = 1;
        lanes(); draw();
      };
      box.appendChild(b);
    });
    if (anyChosen()) {
      var clear = document.createElement('button');
      clear.className = 'fclear';
      clear.textContent = 'clear filters';
      clear.onclick = function () { state.chosen = {}; lanes(); draw(); };
      box.appendChild(clear);
    }
  }

  /* Detail comes from /api/node-detail — the same endpoint the graph and map
     views use, so one entity reads the same way wherever it is clicked. */
  async function detail(item) {
    var panel = el('panel');
    panel.style.display = 'block';
    panel.innerHTML = '<div class="dp"><div class="dp-h2">' + esc(item.label) + '</div>' +
      '<div class="dp-uri">' + esc(item.uri) + '</div>' +
      '<div class="dp-row"><span>' + esc(item.predicateLabel) + '</span><span>' +
      esc(item.end ? item.start + ' → ' + item.end : item.start) + '</span></div>' +
      (item.note ? '<pre class="dp-note">' + esc(item.note) + '</pre>' : '') + '</div>';
    try {
      var r = await fetch('/api/node-detail?uri=' + encodeURIComponent(item.uri), { headers: headers() });
      if (!r.ok) return;
      var d = await r.json();
      if (d && d.html) panel.innerHTML += d.html;
    } catch (e) { /* the panel already says the useful part */ }
  }

  async function load() {
    status('querying…');
    busy(2, 'Running the query…', 30);
    try {
      var result = await runQuery(el('q').value);
      state.uris = urisOf(result);
      if (!state.uris.length) { idle(); status('no entity in the result'); return; }
      busy(35, 'Found ' + state.uris.length + ' entities · looking up their moments…', 80);
      await reresolve();
    } catch (e) {
      idle();
      status('error: ' + e.message);
    }
  }

  /* Re-asks /api/timeline for the same entities under the current after/before,
     without re-running the SPARQL query — the query decided *which* entities;
     the range decides which of their moments, so only the second needs redoing
     when a date input changes. */
  async function reresolve() {
    if (!state.uris.length) return;
    status('querying…');
    /* From load() the cover already says how many entities it found; keep that wording. */
    busy(10, el('loading').hidden ? 'Looking up the moments…' : null, 80);
    try {
      var data = await resolve(state.uris);
      state.items = data.items || [];
      state.beside = {};
      state.widths = {};
      state.lanes = data.lanes || [];
      state.groupings = data.groupings || [];
      groupSelect();
      state.chosen = {};
      state.showAuxiliary = false;
      el('toggle-auxiliary').classList.remove('active');
      busy(85, 'Drawing ' + state.items.length + ' moments…');
      await paint();
      lanes(); draw();
      idle();
    } catch (e) {
      idle();
      status('error: ' + e.message);
    }
  }

  /* Offered from what the data has, so there is no choice that gives one group: the
     server lists the classes, links, properties and time grains this result could be
     sorted by. A choice the new data no longer supports (a link that said so, an old
     URL) is dropped, and the page says it did instead of showing something else. */
  function option(value, text, chosen) {
    return '<option value="' + esc(value) + '"' + (chosen ? ' selected' : '') + '>' + esc(text) + '</option>';
  }
  function groupSelect() {
    var offered = {};
    state.groupings.forEach(function (g) { offered[g.by] = g; });
    if (state.groupBy && !offered[state.groupBy]) {
      state.note = 'cannot group by ' + state.groupBy + ' here';
      state.groupBy = ''; state.folded = {};
    }
    /* The lane inside a swimlane is the class unless the reader says otherwise; the class
       is always allowed even when only one exists, since that is today's page. */
    if (state.laneBy !== 'class' && state.laneBy !== 'none' && !offered[state.laneBy]) state.laneBy = 'class';
    if (state.laneBy === state.groupBy) state.laneBy = 'none';
    var count = function (g) { return g.label + ' (' + g.targets + ')'; };
    el('group-by').innerHTML = option('', 'none', !state.groupBy) + state.groupings.map(function (g) {
      return option(g.by, count(g), g.by === state.groupBy);
    }).join('');
    el('lane-by').innerHTML = option('class', 'class', state.laneBy === 'class') +
      option('none', 'none', state.laneBy === 'none') +
      state.groupings.filter(function (g) { return g.by !== 'class' && g.by !== state.groupBy; })
        .map(function (g) { return option(g.by, count(g), g.by === state.laneBy); }).join('');
    el('group').hidden = !state.groupings.length;
    el('copy-link').hidden = !state.groupBy;
  }

  function foldAll(folded) {
    if (!state.groups) return;
    var parents = state.groups.get().filter(function (g) { return g.nestedGroups; });
    parents.forEach(function (g) { state.folded[g.id] = folded; });
    state.groups.update(parents.map(function (g) { return { id: g.id, showNested: !folded }; }));
  }

  /* A new choice starts from open swimlanes: what a link or an earlier grouping said
     about folding was about those swimlanes, not these. */
  function regroup() {
    state.folded = {}; state.foldDefault = false; state.foldKeys = [];
    reresolve();
  }
  el('group-by').onchange = function () { state.groupBy = this.value; regroup(); };
  el('lane-by').onchange = function () { state.laneBy = this.value; regroup(); };

  /* The page's current state as a URL: the same parameters a link built by an agent
     carries, so copying one shows what a hand-written link looks like. */
  function linkFor() {
    var u = new URL(window.location.href), p = u.searchParams;
    var put = function (k, v) { if (v) p.set(k, v); else p.delete(k); };
    put('q', el('q').value); put('after', state.after); put('before', state.before);
    put('group', state.groupBy); put('lane', state.groupBy && state.laneBy !== 'class' ? state.laneBy : '');
    var parents = state.groups ? state.groups.get().filter(function (g) { return g.nestedGroups; }) : [];
    var closed = parents.filter(function (g) { return g.showNested === false; });
    put('fold', !closed.length ? '' : closed.length === parents.length ? 'all'
      : closed.map(function (g) { return encodeURIComponent(g.id.slice(3)); }).join(','));
    return u.toString();
  }
  el('copy-link').onclick = function () {
    var url = linkFor();
    this.title = url;  /* what was last copied, for hovering over the button */
    var done = function () { status('link copied'); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(url).then(done, function () { status(url); });
    else status(url);
  };
  el('fold-all').onclick = function () { foldAll(true); };
  el('unfold-all').onclick = function () { foldAll(false); };

  el('after').value = state.after;
  el('before').value = state.before;
  el('after').onchange = function () { state.after = this.value; reresolve(); };
  el('before').onchange = function () { state.before = this.value; reresolve(); };
  el('clear-range').onclick = function () {
    state.after = ''; state.before = '';
    el('after').value = ''; el('before').value = '';
    reresolve();
  };

  el('run').onclick = load;
  el('fit').onclick = function () { if (state.timeline) state.timeline.fit(); };
  /* Toggled through a class, not through style.display: the box is hidden by
     the stylesheet, so its inline display starts empty and the first click of
     a read-and-flip handler only ever wrote back the state it was already in —
     the button looked dead until it was pressed twice. */
  el('toggle-q').onclick = function () {
    this.classList.toggle('active', el('qbox').classList.toggle('open'));
  };
  el('toggle-auxiliary').onclick = function () {
    state.showAuxiliary = !state.showAuxiliary;
    this.classList.toggle('active', state.showAuxiliary);
    lanes(); draw();
  };
  el('panel-close').onclick = function () { el('panel').style.display = 'none'; };
  load();
})();
