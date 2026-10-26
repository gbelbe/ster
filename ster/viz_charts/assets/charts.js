/* The charts page: runs the query it was given, offers the charts that fit and draws the chosen one.
 *
 * The server decides which chart to start from (ster.viz_charts.choice, in the link's `chart`); this file draws it
 * and lets the reader pick another of the ones that fit. Everything that comes from the data goes in with
 * textContent or setAttribute, never as markup. */
(function () {
  "use strict";

  const EN = {
    "kind.kpi": "Key figure", "kind.bar": "Bars", "kind.donut": "Doughnut", "kind.line": "Line",
    "kind.grouped": "Grouped bars", "kind.stacked": "Stacked bars", "kind.scatter": "Scatter plot",
    "why.kpi_single": "A single value", "why.kpi_many": "{n} values on one row", "why.line": "Change over time",
    "why.bar_period": "Compare each period", "why.bar_many": "The 15 largest values, the rest grouped",
    "why.bar_cats": "{n} categories compared", "why.donut": "Parts of a total ({n} parts)",
    "why.grouped_measures": "{n} measures side by side", "why.stacked_sum": "The measures add up",
    "why.grouped_series": "{series} side by side for each {x}", "why.stacked_series": "{series} stacked in each {x}",
    "why.scatter": "Link between {a} and {b}", "chart.others": "Others ({n})", "chart.row": "row {n}",
    "chart.dates": "Dates", "page.title": "Charts", "page.none": "No chart fits these columns: a chart needs a number to plot beside a category or a date.",
    "page.empty": "The query returned no rows.", "page.failed": "The query failed: {message}", "page.running": "Running the query…",
  };
  const say = (key, params) => (EN[key] ?? key).replace(/\{(\w+)\}/g, (_, name) => String(params?.[name] ?? ""));
  const lang = document.documentElement.lang || "en";
  ChartsCore.setI18n(say, lang);

  const root = document.getElementById("charts");
  const token = document.querySelector('meta[name="ster-api-token"]')?.content ?? "";
  const requested = root.dataset.chart;
  const plain = v => String(v ?? "").replace(/@[a-zA-Z]{2,3}(-[a-zA-Z0-9]+)*$/, "");

  const theme = () => {
    const css = getComputedStyle(document.documentElement), read = name => css.getPropertyValue(name).trim();
    return {
      ink: read("--ink"), ink2: read("--ink-2"), ink3: read("--ink-3"), line: read("--line"), surface: read("--surface"), bg: read("--bg"),
      series: [1, 2, 3, 4, 5, 6, 7, 8].map(i => read("--c" + i)),
    };
  };

  async function runQuery(sparql) {
    const response = await fetch("/api/sparql_query", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
      body: JSON.stringify({ query: sparql }),
    });
    const parsed = await response.json();
    if (parsed.error) throw new Error(parsed.message || parsed.error);
    if (!response.ok) throw new Error("HTTP " + response.status);
    return parsed;
  }

  const element = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const message = text => { root.replaceChildren(element("p", "message", text)); };

  let chart = null;
  function draw(stage, kind, profile) {
    chart?.destroy(); chart = null;
    const cfg = ChartsCore.config(kind, profile, theme());
    if (cfg.kpi) {
      const tiles = element("div", "kpis");
      for (const item of cfg.kpi) {
        const tile = element("div", "kpi");
        tile.append(element("b", "", item.value), element("span", "", item.label));
        tiles.append(tile);
      }
      stage.replaceChildren(tiles);
      return;
    }
    const box = element("div", "chart-box"), canvas = document.createElement("canvas");
    box.style.height = cfg.height + "px";
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", say("kind." + kind) + ": " + profile.columns.join(", "));
    box.append(canvas);
    stage.replaceChildren(box);
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.color = theme().ink2;
    chart = new Chart(canvas, { type: cfg.type, data: cfg.data, options: cfg.options, plugins: cfg.plugins || [] });
  }

  function render(payload) {
    const columns = payload.columns || [], rows = (payload.rows || []).map(row => row.map(plain));
    if (!rows.length) return message(say("page.empty"));
    const profile = ChartsCore.profile(columns, rows), fitting = ChartsCore.candidates(profile);
    if (!fitting.length) return message(say("page.none"));
    const start = fitting.find(c => c.kind === requested) || fitting.find(c => c.rec) || fitting[0];
    const kinds = element("div", "kinds"), stage = element("div"), why = element("p", "why");
    kinds.setAttribute("role", "group");
    const pick = candidate => {
      for (const button of kinds.children) button.setAttribute("aria-pressed", String(button.dataset.kind === candidate.kind));
      why.textContent = candidate.why;
      draw(stage, candidate.kind, profile);
    };
    for (const candidate of fitting) {
      const button = element("button", "", candidate.label);
      button.type = "button";
      button.dataset.kind = candidate.kind;
      button.addEventListener("click", () => pick(candidate));
      kinds.append(button);
    }
    root.replaceChildren(kinds, stage, why);
    pick(start);
  }

  message(say("page.running"));
  runQuery(root.dataset.query).then(render).catch(error => message(say("page.failed", { message: error.message })));
})();
