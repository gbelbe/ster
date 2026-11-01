"use strict";
// Column profile, map hint and frise model (viz.js); the charts are ster's own view, tested there. Run: node --test agent-app/tests/*.test.js
const test = require("node:test");
const assert = require("node:assert/strict");
const Viz = require("../agent_app/static/viz.js");

const NS = "https://example.org/onto#";
const table = (columns, rows) => Viz.profile(columns, rows);
const seq = (n, f) => Array.from({ length: n }, (_, i) => f(i));

test.beforeEach(() => Viz.setI18n(k => k, "en"));

test("columns are typed from their values", () => {
  const p = table(["name", "n", "postalCode", "opened", "lat", "long", "empty", "code0"],
    [["A", "3", "59000", "2020-05-01", "50.1", "3.2", "", "007"], ["B", "-4.5", "62000", "2021-01-02", "49.9", "2.1", "", "012"]]);
  const type = Object.fromEntries(p.cols.map(c => [c.name, c.type]));
  assert.deepEqual(type, { name: "cat", n: "num", postalCode: "cat", opened: "time", lat: "lat", long: "lon", empty: "empty", code0: "cat" });
});

test("digits that name something are not measures", () => {
  for (const name of ["postal_code", "zip", "siret", "phone", "id", "uri"]) {
    assert.equal(table([name], [["12345"], ["67890"]]).cols[0].type, "cat", name);
  }
});

test("a year column is time only when its name says so, a number otherwise", () => {
  assert.equal(table(["year"], [["2020"], ["2021"]]).cols[0].type, "time");
  assert.equal(table(["stores"], [["2020"], ["2021"]]).cols[0].type, "num");
});

test("an IRI column that pairs one to one with a plain text column is an id, not something to plot", () => {
  const p = table(["s", "whatever", "n"], [[NS + "a", "A", "3"], [NS + "b", "B", "5"], [NS + "c", "C", "2"]]);
  assert.equal(p.cols[0].hidden, true);
  assert.deepEqual(p.cats.map(c => c.name), ["whatever"]);
});

test("an IRI column is kept when nothing labels it", () => {
  const p = table(["s", "n"], [[NS + "a", "3"], [NS + "b", "5"]]);
  assert.equal(p.cols[0].hidden, false);
});

test("map hint: coordinates, or two located places, never one", () => {
  const withCoords = table(["l", "lat", "long"], [["A", "50", "3"], ["B", "49", "2"]]);
  assert.equal(Viz.mapHint(withCoords, 0), true);
  const iris = table(["s"], [[NS + "a"], [NS + "b"]]);
  assert.equal(Viz.mapHint(iris, 2), true);
  assert.equal(Viz.mapHint(iris, 1), false);   // one place repeated on every row is a filter echoed back
  assert.equal(Viz.mapHint(iris, 0), false);
  assert.equal(Viz.mapHint(iris, undefined), false);
});

// ---------------------------------------------------------------- frise
test("dated rows become frise items; one date is an instant, two are an interval", () => {
  const inst = Viz.friseItems(table(["store", "opened"], [["Lille", "2004-05-12"], ["Lyon", "2009-03-01"]]), "SELECT");
  assert.deepEqual(inst.map(i => [i.label, i.start, i.end]), [["Lille", "2004-05-12", null], ["Lyon", "2009-03-01", null]]);
  const span = Viz.friseItems(table(["project", "from", "to"], [["A", "2020-01-01", "2021-06-30"]]), "SELECT");
  assert.equal(span[0].end, "2021-06-30");
  assert.equal(span[0].note, "from → to");
});

test("a second category column becomes the lane", () => {
  const items = Viz.friseItems(table(["store", "country", "opened"], [["Lille", "FR", "2004-05-12"], ["Madrid", "ES", "2011-02-10"]]), "");
  assert.deepEqual(items.map(i => i.lane), ["FR", "ES"]);
});

test("annotation dates are recognised from the vocabulary the query uses", () => {
  const p = table(["b", "t"], [[NS + "b1", "2026-09-04T19:12:43+00:00"], [NS + "b2", "2026-09-14T20:20:10+00:00"]]);
  for (const q of ["SELECT ?b ?t WHERE { ?b prov:startedAtTime ?t }", "?x dcterms:modified ?t", "http://www.w3.org/ns/prov#generatedAtTime"]) {
    assert.equal(Viz.friseItems(p, q)[0].provenance, true, q);
  }
  assert.equal(Viz.friseItems(p, "SELECT ?b ?t WHERE { ?b ex:openedOn ?t }")[0].provenance, false);
});

test("ster's own provenance flags are honoured for entity dates", () => {
  const items = Viz.entityItems([{ label: "a", start: "2026-01-01", provenance: true }, { label: "b", start: "2026-01-02", auxiliary: true }, { label: "c", start: "2026-01-03" }]);
  assert.deepEqual(items.map(i => i.provenance), [true, true, false]);
});

test("no dates, no frise items", () => {
  assert.deepEqual(Viz.friseItems(table(["a", "n"], [["x", "1"]]), ""), []);
  assert.equal(Viz.friseModel([]), null);
  assert.equal(Viz.friseModel([{ label: "x", start: "not a date" }]), null);
});

test("the axis scale follows the span", () => {
  const model = (a, b) => Viz.friseModel([{ label: "a", start: a }, { label: "b", start: b }]);
  const labels = m => m.ticks.map(t => t.label);
  assert.deepEqual(labels(model("2004-01-01", "2021-01-01")).slice(0, 2), ["2005", "2010"]);        // years
  assert.match(labels(model("2020-01-01", "2021-06-30"))[0], /2020/);                                  // months
  assert.ok(model("2026-09-04", "2026-09-14").ticks.length >= 3);                                      // days
  assert.ok(model("2026-09-04T08:00:00Z", "2026-09-04T17:45:00Z").ticks.length >= 3);                  // hours
});

test("ticks sit inside the axis and are in order", () => {
  const m = Viz.friseModel([{ label: "a", start: "2004-05-12" }, { label: "b", start: "2021-01-15" }]);
  assert.ok(m.ticks.every(t => t.pos >= 0 && t.pos <= 100));
  assert.deepEqual(m.ticks.map(t => t.ms), [...m.ticks.map(t => t.ms)].sort((a, b) => a - b));
});

test("lanes keep the order they first appear in and count their items", () => {
  const m = Viz.friseModel([{ label: "a", start: "2020-01-01", lane: "FR" }, { label: "b", start: "2021-01-01", lane: "ES" }, { label: "c", start: "2022-01-01", lane: "FR" }]);
  assert.deepEqual(m.lanes.map(l => [l.label, l.count]), [["FR", 2], ["ES", 1]]);
});

test("crowded labels are packed into extra rows instead of overlapping", () => {
  const items = seq(12, i => ({ label: "Store number " + i, start: `2020-01-${String(i + 1).padStart(2, "0")}` }));
  const lane = Viz.friseModel(items).lanes[0];
  assert.ok(lane.rows > 1);
  for (let r = 0; r < lane.rows; r++) {
    const row = lane.items.filter(i => i.row === r).sort((a, b) => a.left - b.left);
    for (let i = 1; i < row.length; i++) assert.ok(row[i].left > row[i - 1].left);
  }
});

test("items near the right edge put their label on the left", () => {
  const m = Viz.friseModel([{ label: "early", start: "2000-01-01" }, { label: "late", start: "2020-01-01" }]);
  const [early, late] = m.lanes[0].items;
  assert.equal(early.flip, false);
  assert.equal(late.flip, true);
});

test("an interval has a width, an instant does not, and an end before the start is an instant", () => {
  const m = Viz.friseModel([{ label: "span", start: "2020-01-01", end: "2021-01-01" }, { label: "dot", start: "2020-06-01" }, { label: "odd", start: "2020-09-01", end: "2020-01-01" }]);
  const by = Object.fromEntries(m.lanes[0].items.map(i => [i.label, i]));
  assert.ok(by.span.width > 0);
  assert.equal(by.dot.width, null);
  assert.equal(by.odd.width, null);
});

test("a single date is given room around it, and the real first and last dates are reported", () => {
  const one = Viz.friseModel([{ label: "x", start: "2020-05-01" }]);
  assert.ok(one.max > one.min);
  const m = Viz.friseModel([{ label: "a", start: "2004-05-12" }, { label: "b", start: "2021-01-15" }]);
  assert.deepEqual([m.from, m.to], ["2004-05-12", "2021-01-15"]);
});

test("a very long list is cut and says how long it was", () => {
  const m = Viz.friseModel(seq(250, i => ({ label: "i" + i, start: "2020-01-01" })));
  assert.equal(m.lanes[0].count, 200);
  assert.equal(m.truncated, 250);
});

test("dates are written for the active language", () => {
  Viz.setI18n(k => k, "en");
  assert.match(Viz.fmtT("2021-05-12"), /May 12, 2021/);
  Viz.setI18n(k => k, "fr");
  assert.match(Viz.fmtT("2021-05-12"), /12 mai 2021/);
  assert.equal(Viz.fmtT("2021"), "2021");
  assert.equal(Viz.fmtT("junk"), "junk");
});

test("local names are read out of IRIs", () => {
  assert.equal(Viz.local(NS + "store-1"), "store-1");
  assert.equal(Viz.local("https://example.org/a/b/c"), "c");
  assert.equal(Viz.local("plain"), "plain");
});

test("names where an IRI belonged are the text cells, once each", () => {
  const rows = [["Store Lille", "Lille", "12", NS + "x"], ["Store Lille", "Arras", "3,5", ""], ["ab", null, "2026-09-01", "  Roubaix  "]];
  assert.deepEqual(Viz.labelsOf(rows), ["Store Lille", "Lille", "Arras", "2026-09-01", "Roubaix"]);
});

test("names are bounded: too short, too long, and more than 300 are dropped", () => {
  assert.deepEqual(Viz.labelsOf([["a", "x".repeat(81)]]), []);
  assert.equal(Viz.labelsOf([Array.from({ length: 400 }, (_, i) => "name " + i)]).length, 300);
  assert.deepEqual(Viz.labelsOf(undefined), []);
});
