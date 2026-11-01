/* The graph page: runs the CONSTRUCT or DESCRIBE it was given, has the server shape the triples into nodes and
 * edges, and draws them. It reads and never edits. Everything that comes from the data goes in with textContent or
 * as Cytoscape data, never as markup. */
(function () {
  "use strict";

  const root = document.getElementById("graph");
  const token = document.querySelector('meta[name="ster-api-token"]')?.content ?? "";
  const PAYLOAD_URL = root.dataset.payloadUrl;
  const box = document.getElementById("query");
  const status = document.getElementById("status");
  const detail = document.getElementById("detail");
  const find = document.getElementById("find");
  const PALETTE = [1, 2, 3, 4, 5, 6, 7, 8];
  let cy = null;

  const say = (text, isError) => {
    status.textContent = text;
    status.classList.toggle("error", Boolean(isError));
  };
  const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const authed = { "Content-Type": "application/json", Authorization: "Bearer " + token };

  async function post(url, body) {
    const response = await fetch(url, { method: "POST", headers: authed, body: JSON.stringify(body) });
    const parsed = await response.json();
    if (parsed.error) throw new Error(parsed.message || parsed.error);
    if (!response.ok) throw new Error(parsed.detail || "HTTP " + response.status);
    return parsed;
  }

  const kindIndex = new Map();
  const colourOf = node => {
    const kind = node.type === "class" ? "class" : node.kind || "";
    if (!kindIndex.has(kind)) kindIndex.set(kind, kindIndex.size % PALETTE.length);
    return css("--c" + PALETTE[kindIndex.get(kind)]);
  };

  function draw(payload) {
    if (cy) cy.destroy();
    kindIndex.clear();
    const nodes = payload.nodes.map(n => ({ data: { ...n, colour: colourOf(n) } }));
    const edges = payload.edges.map(e => ({ data: e }));
    cy = cytoscape({
      container: document.getElementById("cy"),
      maxZoom: 1.5,
      elements: [...nodes, ...edges],
      layout: { name: payload.layout === "cose" ? "cose" : "grid", animate: false, padding: 24 },
      style: [
        { selector: "node", style: { label: "data(label)", "background-color": "data(colour)", color: css("--ink"), "font-size": 10, "text-valign": "bottom", "text-margin-y": 4, width: 18, height: 18 } },
        { selector: 'node[type = "class"]', style: { shape: "diamond", width: 24, height: 24 } },
        { selector: "edge", style: { width: 1.2, "line-color": css("--ink-3"), "target-arrow-color": css("--ink-3"), "target-arrow-shape": "triangle", "curve-style": "bezier", label: "data(label)", "font-size": 8, color: css("--ink-3"), "text-rotation": "autorotate" } },
        { selector: ".found", style: { "border-width": 3, "border-color": css("--c8") } },
        { selector: ".dim", style: { opacity: 0.25 } },
      ],
    });
    cy.on("tap", "node", event => show(event.target));
    cy.on("tap", event => { if (event.target === cy) clearDetail(); });
  }

  const element = (tag, text) => {
    const made = document.createElement(tag);
    made.textContent = text;
    return made;
  };

  function show(node) {
    detail.replaceChildren(element("h2", node.data("label")), element("p", node.id()));
    const kind = node.data("kind");
    if (kind) detail.append(element("p", kind));
    const list = document.createElement("ul");
    node.connectedEdges().forEach(edge => {
      const outgoing = edge.source().id() === node.id();
      const other = outgoing ? edge.target() : edge.source();
      const relation = edge.data("type");
      list.append(element("li", (outgoing ? relation + " → " : "← " + relation + " ") + other.data("label")));
    });
    detail.append(list);
  }

  const clearDetail = () => detail.replaceChildren(element("p", "Select a node to see how it connects."));

  function highlight(term) {
    if (!cy) return;
    const needle = term.trim().toLowerCase();
    cy.elements().removeClass("found dim");
    if (!needle) return;
    const hits = cy.nodes().filter(n => n.data("label").toLowerCase().includes(needle) || n.id().toLowerCase().includes(needle));
    cy.elements().not(hits).addClass("dim");
    hits.addClass("found");
    say(hits.length + " of " + cy.nodes().length + " nodes match");
  }

  async function run() {
    const sparql = box.value.trim();
    if (!sparql) { say("Write a CONSTRUCT or DESCRIBE query to draw."); return; }
    say("Running the query…");
    try {
      const result = await post("/api/sparql_query", { query: sparql });
      const payload = await post(PAYLOAD_URL, { rows: result.rows, query_type: result.query_type, truncated: Boolean(result.truncated) });
      if (payload.error) { say(payload.error, true); if (cy) cy.destroy(); cy = null; return; }
      draw(payload);
      clearDetail();
      say(payload.nodes.length + " nodes · " + payload.edges.length + " edges" + (payload.truncated ? " · the result was cut short" : ""));
    } catch (failure) {
      say("The query failed: " + failure.message, true);
    }
  }

  document.getElementById("run").addEventListener("click", run);
  find.addEventListener("input", () => highlight(find.value));
  clearDetail();
  if (box.value.trim()) run();
})();
