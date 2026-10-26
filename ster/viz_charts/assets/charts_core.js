/* Drawing a chart for a SPARQL result table: the part of agent-app's viz.js that builds Chart.js configurations.
 *
 *   ChartsCore.profile(columns, rows)        -> what each column is (measure, category, date, ...)
 *   ChartsCore.candidates(profile)           -> the charts that fit, best first, with the reason
 *   ChartsCore.config(kind, profile, theme)  -> a Chart.js config (or {kpi} for a single figure)
 *
 * Which chart to start from is decided on the server, by ster.viz_charts.choice, from ster's ResultProfile; this
 * file still carries its own copy of the column typing and the chooser because the page needs them to draw any
 * chart but the first. They are the same rules as the Python ones (tests/viz/test_chart_choice.py ports the cases
 * of agent-app/tests/viz.test.js) and go when the answer carries the profile. Geography and time are the map's and
 * the timeline's, not this file's. No DOM here, so it can be tested under node.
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
  let T = k => k, LOC = "en", _nf = null;
  const NF = () => (_nf ||= new Intl.NumberFormat(LOC, { maximumFractionDigits: 2 }));
  function setI18n(t, loc) { T = t; LOC = loc; _nf = null; }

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

  const numAt = (r, c) => Number(r[c.i]);
  const catAt = (r, c) => (c.iri ? local(r[c.i]) : String(r[c.i] ?? ""));

  function candidates(p) {
    const out = [], add = (kind, why, rec) => out.push({ kind, label: T("kind." + kind), why, rec: !!rec });
    const { nums, cats, times, n } = p;
    if (!n) return out;
    if (nums.length && n === 1 && !times.length) {
      add("kpi", nums.length === 1 ? T("why.kpi_single") : T("why.kpi_many", { n: nums.length }), true);
    } else if (times.length && nums.length) {
      add("line", T("why.line"), n >= 3);
      add("bar", T("why.bar_period"), n < 3);
    } else if (cats.length === 1 && nums.length === 1) {
      const vals = p.rows.map(r => numAt(r, nums[0])), pos = vals.every(v => v >= 0) && vals.reduce((a, b) => a + b, 0) > 0;
      add("bar", n > 20 ? T("why.bar_many") : T("why.bar_cats", { n }), true);
      if (n >= 2 && n <= 6 && pos) add("donut", T("why.donut", { n }), false);
    } else if (cats.length === 1 && nums.length >= 2 && nums.length <= 4) {
      add("grouped", T("why.grouped_measures", { n: nums.length }), true);
      add("stacked", T("why.stacked_sum"), false);
    } else if (cats.length === 2 && nums.length === 1) {
      const [series, x] = [...cats].sort((a, b) => a.uniq - b.uniq);
      if (series.uniq <= 6 && x.uniq <= 30) {
        add("grouped", T("why.grouped_series", { series: series.name, x: x.name }), true);
        add("stacked", T("why.stacked_series", { series: series.name, x: x.name }), false);
      }
    }
    if (nums.length >= 2 && n >= 6 && !times.length && !out.some(c => c.kind === "scatter")) add("scatter", T("why.scatter", { a: nums[0].name, b: nums[1].name }), cats.length === 0);
    if (out.length && !out.some(c => c.rec)) out[0].rec = true;
    return out;
  }

  /* ---------------- Chart.js configs ---------------- */
  const NONE = "rgba(0,0,0,0)";

  function baseOptions(t, legend) {
    return {
      responsive: true, maintainAspectRatio: false, animation: false,
      layout: { padding: { top: 4, right: 30 } },
      plugins: {
        legend: { display: legend, position: "bottom", labels: { color: t.ink2, usePointStyle: true, pointStyle: "rect", boxWidth: 9, boxHeight: 9, padding: 14, font: { size: 12 } } },
        tooltip: { backgroundColor: t.ink, titleColor: t.bg, bodyColor: t.bg, padding: 8, cornerRadius: 6, boxPadding: 4, callbacks: { label: c => `${c.dataset.label ? c.dataset.label + ": " : ""}${NF().format(c.parsed.y ?? c.parsed.x ?? c.parsed)}` } }
      }
    };
  }
  const axis = (t, o = {}) => Object.assign({ ticks: { color: t.ink3, font: { size: 11 }, callback: v => typeof v === "number" ? NF().format(v) : v }, grid: { color: t.line, drawTicks: false }, border: { color: t.line } }, o);
  /** Category axis: no grid, and no number formatter (Chart.js hands it the index, not the label). */
  const noGrid = (t, o = {}) => { const a = axis(t, Object.assign({ grid: { display: false } }, o)); delete a.ticks.callback; return a; };

  /** Writes the value at the end of each bar when there are few enough bars to read. */
  const valueLabels = (t, horizontal) => ({
    id: "valueLabels",
    afterDatasetsDraw(chart) {
      if (chart.data.datasets.length !== 1 || chart.data.labels.length > 15) return;
      const { ctx } = chart; ctx.save(); ctx.fillStyle = t.ink2; ctx.font = "11px 'Instrument Sans', system-ui, sans-serif"; ctx.textBaseline = "middle";
      chart.getDatasetMeta(0).data.forEach((bar, i) => {
        const v = chart.data.datasets[0].data[i], s = NF().format(v);
        if (horizontal) { ctx.textAlign = "left"; ctx.fillText(s, bar.x + 6, bar.y); } else { ctx.textAlign = "center"; ctx.textBaseline = "bottom"; ctx.fillText(s, bar.x, bar.y - 4); }
      });
      ctx.restore();
    }
  });

  function foldTop(pairs, keep, t) {
    if (pairs.length <= keep + 5) return { pairs, colors: pairs.map(() => t.series[0]) };
    const top = pairs.slice(0, keep), rest = pairs.slice(keep);
    top.push([T("chart.others", { n: rest.length }), rest.reduce((a, b) => a + b[1], 0)]);
    return { pairs: top, colors: top.map((_, i) => i === keep ? t.ink3 : t.series[0]) };
  }

  function config(kind, p, t) {
    const { nums, cats, times, rows } = p, S = t.series;
    if (kind === "kpi") {
      const r = rows[0], lead = cats[0];
      return { kpi: nums.map(c => ({ label: lead ? `${catAt(r, lead)} · ${c.name}` : c.name, value: NF().format(numAt(r, c)) })) };
    }
    if (kind === "bar" && !times.length) {
      const c = cats[0], m = nums[0];
      const sorted = rows.map(r => [catAt(r, c), numAt(r, m)]).sort((a, b) => b[1] - a[1]);
      const { pairs, colors } = foldTop(sorted, 15, t);
      const horizontal = pairs.length > 5 || Math.max(...pairs.map(x => x[0].length)) > 10;
      const o = baseOptions(t, false);
      o.indexAxis = horizontal ? "y": "x";
      o.scales = horizontal ? { x: axis(t, { beginAtZero: true }), y: noGrid(t) } : { x: noGrid(t), y: axis(t, { beginAtZero: true }) };
      return { type: "bar", height: horizontal ? Math.max(120, pairs.length * 28 + 36) : 280, plugins: [valueLabels(t, horizontal)], options: o,
        data: { labels: pairs.map(x => x[0]), datasets: [{ label: m.name, data: pairs.map(x => x[1]), backgroundColor: colors, borderRadius: 4, borderSkipped: false, maxBarThickness: 22 }] } };
    }
    if (kind === "bar" && times.length) { // one bar per period
      const tc = times[0], sorted = [...rows].sort((a, b) => String(a[tc.i]).localeCompare(String(b[tc.i])));
      const o = baseOptions(t, nums.length > 1); o.scales = { x: noGrid(t), y: axis(t, { beginAtZero: true }) };
      return { type: "bar", height: 280, plugins: [valueLabels(t, false)], options: o,
        data: { labels: sorted.map(r => String(r[tc.i])), datasets: nums.slice(0, 4).map((m, i) => ({ label: m.name, data: sorted.map(r => numAt(r, m)), backgroundColor: S[i], borderRadius: 4, borderSkipped: false, maxBarThickness: 28 })) } };
    }
    if (kind === "donut") {
      const c = cats[0], m = nums[0], pairs = rows.map(r => [catAt(r, c), numAt(r, m)]).sort((a, b) => b[1] - a[1]), total = pairs.reduce((a, b) => a + b[1], 0);
      const o = baseOptions(t, true); o.cutout = "62%";
      o.plugins.legend.position = "right";
      o.plugins.tooltip.callbacks.label = ctx => `${ctx.label} : ${NF().format(ctx.parsed)} (${Math.round(ctx.parsed / total * 100)} %)`;
      const center = { id: "center", afterDraw(chart) {
        const a = chart.chartArea; if (!a) return; const { ctx } = chart; ctx.save(); ctx.textAlign = "center"; ctx.textBaseline = "middle";
        ctx.fillStyle = t.ink; ctx.font = "600 22px 'Instrument Sans', system-ui, sans-serif"; ctx.fillText(NF().format(total), (a.left + a.right) / 2, (a.top + a.bottom) / 2 - 6);
        ctx.fillStyle = t.ink3; ctx.font = "11px 'Instrument Sans', system-ui, sans-serif"; ctx.fillText(m.name, (a.left + a.right) / 2, (a.top + a.bottom) / 2 + 14); ctx.restore(); } };
      return { type: "doughnut", height: 260, plugins: [center], options: o,
        data: { labels: pairs.map(x => x[0]), datasets: [{ data: pairs.map(x => x[1]), backgroundColor: pairs.map((_, i) => S[i]), borderColor: t.surface, borderWidth: 2 }] } };
    }
    if (kind === "grouped" || kind === "stacked") {
      const stacked = kind === "stacked"; let labels, datasets;
      if (cats.length === 2) { // pivot: the category with fewer values becomes the series
        const [sc, xc] = [...cats].sort((a, b) => a.uniq - b.uniq), m = nums[0];
        labels = [...new Set(rows.map(r => catAt(r, xc)))];
        datasets = [...new Set(rows.map(r => catAt(r, sc)))].map((s, i) => ({ label: s, data: labels.map(l => rows.filter(r => catAt(r, xc) === l && catAt(r, sc) === s).reduce((a, r) => a + numAt(r, m), 0)), backgroundColor: S[i] }));
      } else {
        const c = cats[0]; labels = rows.map(r => catAt(r, c));
        datasets = nums.map((m, i) => ({ label: m.name, data: rows.map(r => numAt(r, m)), backgroundColor: S[i] }));
      }
      datasets.forEach(d => Object.assign(d, { borderRadius: stacked ? 2 : 4, borderSkipped: false, maxBarThickness: 26, borderColor: stacked ? t.surface : NONE, borderWidth: stacked ? 2 : 0 }));
      const horizontal = labels.length > 6 || Math.max(...labels.map(l => l.length)) > 10, o = baseOptions(t, true);
      o.indexAxis = horizontal ? "y": "x";
      const val = axis(t, { beginAtZero: true, stacked }), cat = noGrid(t, { stacked });
      o.scales = horizontal ? { x: val, y: cat } : { x: cat, y: val };
      return { type: "bar", height: horizontal ? Math.max(160, labels.length * (stacked ? 28 : 18 * datasets.length) + 70) : 300, options: o, data: { labels, datasets } };
    }
    if (kind === "line") {
      const tc = times[0], sorted = [...rows].sort((a, b) => String(a[tc.i]).localeCompare(String(b[tc.i]))), labels = [...new Set(sorted.map(r => String(r[tc.i])))];
      let datasets;
      if (cats.length === 1 && nums.length === 1) datasets = [...new Set(sorted.map(r => catAt(r, cats[0])))].slice(0, 6).map((s, i) => ({ label: s, data: labels.map(l => { const r = sorted.find(r => String(r[tc.i]) === l && catAt(r, cats[0]) === s); return r ? numAt(r, nums[0]) : null; }), color: S[i] }));
      else datasets = nums.slice(0, 4).map((m, i) => ({ label: m.name, data: labels.map(l => { const r = sorted.find(r => String(r[tc.i]) === l); return r ? numAt(r, m) : null; }), color: S[i] }));
      datasets.forEach(d => { const last = d.data.length - 1; Object.assign(d, { borderColor: d.color, backgroundColor: d.color, borderWidth: 2, tension: 0, spanGaps: true, pointRadius: d.data.map((_, i) => i === last ? 4 : 0), pointHoverRadius: 5 }); });
      const o = baseOptions(t, datasets.length > 1); o.scales = { x: noGrid(t), y: axis(t) }; o.interaction = { mode: "index", intersect: false };
      return { type: "line", height: 280, options: o, data: { labels, datasets } };
    }
    if (kind === "scatter") {
      const xc = nums[0], yc = nums[1], lc = cats[0];
      const pts = rows.map(r => ({ x: numAt(r, xc), y: numAt(r, yc), l: lc ? catAt(r, lc) : "" }));
      const o = baseOptions(t, false);
      o.plugins.tooltip.callbacks.label = c => `${c.raw.l ? c.raw.l + " · ": ""}${xc.name} ${NF().format(c.raw.x)}, ${yc.name} ${NF().format(c.raw.y)}`;
      o.scales = { x: axis(t, { title: { display: true, text: xc.name, color: t.ink3 } }), y: axis(t, { title: { display: true, text: yc.name, color: t.ink3 } }) };
      return { type: "scatter", height: 300, options: o, data: { datasets: [{ data: pts, backgroundColor: S[0], borderColor: t.surface, borderWidth: 1.5, pointRadius: 5, pointHoverRadius: 7 }] } };
    }
    return null;
  }

  const api = { profile, candidates, config, local, setI18n };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.ChartsCore = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
