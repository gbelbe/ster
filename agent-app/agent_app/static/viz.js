/* What the chat page knows about a SPARQL result table, with no chart in it.
 *
 *   Viz.profile(columns, rows)   -> what each column is (measure, category, date, ...)
 *
 * Charts are not drawn here: the chat page embeds ster's own charts view (/ster-charts), which decides which chart
 * fits the rows and says when none does, exactly as it embeds the map, the timeline and the graph.
 *
 * What is left is what the page still needs to place a result beside its answer:
 *   latitude + longitude, or places ster can locate ... the ster map is embedded (mapHint)
 *   dates ..................................... friseItems/friseModel build a time frise
 * No DOM here, so it can be tested under node.
 */
(function (root) {
  "use strict";

  const isNum = v => /^-?\d+(\.\d+)?$/.test(String(v).trim()) && !/^-?0\d/.test(String(v).trim());
  const ISO = /^\d{4}(-\d{2}(-\d{2})?)?(T.*)?$/;
  const CODEISH = /(postal|postcode|zip|code|phone|siret|siren|ean|(^|_)id$|uri|iri)/i; // digits that name, not count
  const TIMEISH = /(year|annee|année|date|month|mois|time|jour|day|week|semaine|quarter|trimestre)/i;
  const LAT = /^(lat|latitude)$/i, LON = /^(lon|lng|long|longitude)$/i;
  const isIri = v => /^https?:\/\//.test(String(v));

  /** Readable end of an IRI: ...#store-brico-depot-fr-lille -> store-brico-depot-fr-lille */
  function local(v) {
    let s = String(v ?? "");
    if (isIri(s)) { s = s.split("#").pop(); if (s.includes("/")) s = s.split("/").pop(); try { s = decodeURIComponent(s); } catch { /* keep raw */ } }
    return s;
  }

  /* Words and number/date formats come from the page: Viz.setI18n(t, locale). Without it keys are shown as they are. */
  let T = k => k, LOC = "en";
  function setI18n(t, loc) { T = t; LOC = loc; }

  function profile(columns, rows) {
    const cols = columns.map((name, i) => {
      const vals = rows.map(r => r[i]).filter(v => v !== "" && v != null);
      const iso = vals.length && vals.every(v => ISO.test(String(v)));
      let type = "cat";
      if (!vals.length) type = "empty";
      else if (LAT.test(name) && vals.every(isNum)) type = "lat";
      else if (LON.test(name) && vals.every(isNum)) type = "lon";
      else if (iso && (TIMEISH.test(name) || vals.some(v => /^\d{4}-\d{2}/.test(String(v))))) type = "time";
      else if (vals.every(isNum) && !CODEISH.test(name)) type = "num";
      return { name, i, type, uniq: new Set(vals).size, iri: vals.length > 0 && vals.every(isIri), hidden: false };
    });
    // an IRI column that only repeats a label column is an id, not something to plot; the label
    // is whichever plain-text category column pairs one-to-one with it, whatever it is called
    const plain = cols.filter(c => c.type === "cat" && !c.iri);
    cols.forEach(c => { if (c.iri && c.uniq > 1 && plain.some(l => l.uniq === c.uniq)) c.hidden = true; });
    const pick = t => cols.filter(c => c.type === t && !c.hidden);
    return { columns, rows, cols, nums: pick("num"), cats: pick("cat"), times: pick("time"), lat: pick("lat")[0], lon: pick("lon")[0], n: rows.length };
  }

  /** Rows that sit on a map: lat/long columns, or at least two distinct entities ster could locate
   *  (`located`, counted by the bridge through ster's /api/locate). One place repeated on every row
   *  is a filter echoed back, not a result: the map would draw a single dot. */
  function mapHint(p, located) {
    return !!(p.lat && p.lon) || (located || 0) >= 2;
  }

  /** Names where an IRI belonged: the text cells that are neither numbers nor addresses, once each. ster looks them
   *  up as labels, to say whether the rows name places or dated things that an IRI-less query hid. */
  function labelsOf(rows) {
    const set = new Set();
    for (const r of rows || []) for (const c of r) {
      const v = String(c ?? "").trim();
      if (v.length >= 3 && v.length <= 80 && !isIri(v) && !/^-?[\d.,\s]+$/.test(v)) set.add(v);
    }
    return [...set].slice(0, 300);
  }

  /* ---------------- time frise ---------------- */
  const DAY = 864e5;
  // Annotation dates: who made the data and when, not what the data is about. Shown only on request.
  const PROV = /(www\.w3\.org\/ns\/prov#|\b(prov|dcterms|dct|dc):(startedAtTime|endedAtTime|generatedAtTime|invalidatedAtTime|created|modified|issued|date|available))/i;
  const parseT = v => { if (v == null || v === "") return NaN; const s = String(v).trim(); return /^\d{4}$/.test(s) ? Date.UTC(+s, 0, 1) : Date.parse(s); };
  const hasTime = v => /T\d\d:/.test(String(v));

  /** Dated rows of a result table: one date column is an instant, two are a start and an end. */
  function friseItems(p, query) {
    if (!p.times.length) return [];
    const prov = PROV.test(query || ""), [a, b] = p.times;
    const label = p.cats[0] || p.cols.find(c => c.iri && !c.hidden), lane = p.cats.length > 1 && p.cats[1].uniq <= 8 ? p.cats[1] : null;
    return p.rows.map((r, i) => ({
      label: label ? (label.iri ? local(r[label.i]) : String(r[label.i] ?? "")) : (p.nums[0] ? `${p.nums[0].name} ${r[p.nums[0].i]}` : T("chart.row", { n: i + 1 })),
      lane: lane ? String(r[lane.i] ?? "") : "", start: r[a.i], end: b ? r[b.i] : null, provenance: prov, note: b ? `${a.name} → ${b.name}` : a.name
    })).filter(x => !Number.isNaN(parseT(x.start)));
  }
  /** Dates ster found on the result's entities (/api/timeline items). */
  function entityItems(items) {
    return (items || []).map(it => ({ label: it.label, lane: it.groupLabel || "", start: it.start, end: it.end, provenance: !!(it.provenance || it.auxiliary), note: it.predicateLabel || "", uri: it.uri }));
  }

  function ticks(min, max) {
    const span = max - min, out = [], d0 = new Date(min);
    const push = (ms, label) => { if (ms >= min && ms <= max) out.push({ ms, pos: (ms - min) / span * 100, label }); };
    if (span > 2.5 * 365 * DAY) {
      const yrs = span / (365 * DAY), step = [1, 2, 5, 10, 20, 50, 100, 200].find(s => yrs / s <= 8) || 500;
      for (let y = Math.ceil(d0.getUTCFullYear() / step) * step; Date.UTC(y, 0, 1) <= max; y += step) push(Date.UTC(y, 0, 1), String(y));
    } else if (span > 75 * DAY) {
      const step = [1, 2, 3, 6].find(s => span / (30 * DAY) / s <= 8) || 12;
      let y = d0.getUTCFullYear(), m = Math.ceil(d0.getUTCMonth() / step) * step;
      for (;;) { y += Math.floor(m / 12); m %= 12; const ms = Date.UTC(y, m, 1); if (ms > max) break; push(ms, new Date(ms).toLocaleDateString(LOC, { month: "short", year: "numeric", timeZone: "UTC" })); m += step; }
    } else if (span > 3 * DAY) {
      const step = [1, 2, 7, 14].find(s => span / DAY / s <= 8) || 30;
      for (let ms = Math.ceil(min / (step * DAY)) * step * DAY; ms <= max; ms += step * DAY) push(ms, new Date(ms).toLocaleDateString(LOC, { day: "numeric", month: "short", timeZone: "UTC" }));
    } else {
      const H = 36e5, step = [1, 2, 3, 6, 12].find(s => span / H / s <= 8) || 24;
      for (let ms = Math.ceil(min / (step * H)) * step * H; ms <= max; ms += step * H) push(ms, new Date(ms).toLocaleTimeString(LOC, { hour: "2-digit", minute: "2-digit" }));
    }
    return out;
  }

  /** Positions for a frise: lanes by group, items packed into rows so labels do not overlap (W = assumed pixel width). */
  function friseModel(items, W = 700) {
    let pts = items.map(it => { const s = parseT(it.start); let e = it.end ? parseT(it.end) : NaN; if (!(e > s)) e = NaN; return Object.assign({}, it, { s, e }); }).filter(x => !Number.isNaN(x.s));
    if (!pts.length) return null;
    const truncated = pts.length > 200 ? pts.length : 0; pts = pts.slice(0, 200);
    const first = pts.reduce((a, b) => b.s < a.s ? b : a), lastP = pts.reduce((a, b) => (Number.isNaN(b.e) ? b.s : b.e) > (Number.isNaN(a.e) ? a.s : a.e) ? b : a);
    const from = first.start, to = Number.isNaN(lastP.e) ? lastP.start : lastP.end;
    let min = Math.min(...pts.map(x => x.s)), max = Math.max(...pts.map(x => Number.isNaN(x.e) ? x.s : x.e));
    if (max === min) { min -= DAY / 2; max += DAY / 2; } else { const pad = (max - min) * 0.04; min -= pad; max += pad; }
    const span = max - min, order = [], byLane = new Map();
    pts.forEach(x => { const k = x.lane || T("chart.dates"); if (!byLane.has(k)) { byLane.set(k, []); order.push(k); } byLane.get(k).push(x); });
    const lanes = order.map(label => {
      const list = byLane.get(label).sort((a, b) => a.s - b.s), ends = [];
      const placed = list.map(x => {
        const left = (x.s - min) / span, x0 = left * W, x1 = Number.isNaN(x.e) ? x0 + 10 : Math.max((x.e - min) / span * W, x0 + 6);
        const txt = String(x.label).length * 6.3 + 8, flip = left > 0.78, lo = flip ? x0 - txt : x0, hi = flip ? x1 : x1 + txt;
        let row = ends.findIndex(e => e + 6 < lo); if (row < 0) { row = ends.length; ends.push(0); } ends[row] = hi;
        return { label: x.label, note: x.note, start: x.start, end: x.end, provenance: x.provenance, uri: x.uri, left: left * 100, width: Number.isNaN(x.e) ? null : (x.e - x.s) / span * 100, row, flip };
      });
      return { label, count: list.length, rows: ends.length, items: placed };
    });
    return { min, max, from, to, ticks: ticks(min, max), lanes, truncated };
  }
  const fmtT = (v) => { const t = parseT(v); if (Number.isNaN(t)) return String(v); const s = String(v).trim(); return /^\d{4}$/.test(s) ? s : new Date(t).toLocaleString(LOC, hasTime(v) ? { dateStyle: "medium", timeStyle: "short" } : { dateStyle: "medium", timeZone: "UTC" }); };

  const api = { profile, mapHint, labelsOf, friseItems, entityItems, friseModel, fmtT, local, setI18n };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.Viz = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
