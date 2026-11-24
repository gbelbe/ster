// Flat ESLint config for ster's browser-side JavaScript assets.
//
// Lints the graph application layer (ster/assets/*.js) and the browser
// extension (kai-extension/*.js). These are plain browser scripts (no bundler,
// no modules) that use the vendored Cytoscape/d3-hierarchy/vis-timeline globals, so the
// config declares browser + cytoscape/d3/vis globals and keeps the ruleset
// pragmatic: it catches real bugs (undeclared variables, unreachable code)
// without forcing a refactor of the existing IIFE style.

import js from "@eslint/js";
import globals from "globals";

export default [
  {
    // This config file is an ES module and is not part of the browser assets.
    ignores: [
      "node_modules/**",
      ".venv*/**",
      ".uv_cache/**",
      "dist/**",
      // mutmut's generated copies of the sources, including vendored minified JS.
      "mutants/**",
      "eslint.config.js",
      // Chart.js, vendored as shipped by its authors (ster/viz_charts/assets/vendored.json records its hash).
      "ster/viz_charts/assets/chart.umd.min.js",
      // Cytoscape, vendored the same way (ster/viz_graph/assets/vendored.json records its hash).
      "ster/viz_graph/assets/cytoscape.min.js",
      // The other third-party libraries the pages inline, as their authors ship them (vendored.json records the hashes).
      "ster/vendored/assets/**",
    ],
  },
  js.configs.recommended,
  {
    files: ["**/*.js"],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: "script",
      globals: {
        ...globals.browser,
        cytoscape: "readonly",
        d3: "readonly",
        // vis-timeline, vendored by ster/viz_timeline/timeline_html.py for the frieze view
        vis: "readonly",
        // Chart.js and the drawing core of the charts viz tool (ster/viz_charts/assets)
        Chart: "readonly",
        ChartsCore: "readonly",
        // charts_core.js also exports itself for node when it is tested there
        module: "readonly",
        chrome: "readonly",
      },
    },
    rules: {
      // The graph code intentionally swallows errors in best-effort paths
      // (e.g. catch(_){}), and leaves a couple of intentionally-unused catch
      // bindings — these are not bugs.
      "no-empty": ["error", { allowEmptyCatch: true }],
      "no-unused-vars": ["error", { caughtErrors: "none", args: "none" }],
    },
  },
  {
    // agent-app/: page scripts that also export for node when tested (UMD-style `module.exports`), and node's own test files.
    files: ["agent-app/**/*.js"],
    languageOptions: {
      sourceType: "commonjs",
      globals: { ...globals.browser, ...globals.node },
    },
  },
];
