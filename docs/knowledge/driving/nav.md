---
type: Package
title: nav
description: Shared taxonomy detail/flatten logic for the New-TUI.
code:
- ster/nav
relations:
  imports:
  - /application/project-py.md
  - /domain/analysis-base-py.md
  - /domain/domain.md
  - /domain/metadata-coverage-py.md
  - /domain/model-py.md
  - /domain/operations-py.md
  - /domain/owl-analysis-py.md
  - /domain/taxonomy-analysis-py.md
  - /domain/workspace-py.md
  - /driven/server-settings-py.md
  - /shared/init-py.md
  - /shared/paths-py.md
---
# nav

Shared taxonomy detail/flatten logic for the New-TUI.

`actions.py` is the catalog of keyed actions: one `ActionSpec` per thing the user can do from the keyboard (id, menu, keys, footer word). `OntologyApp.BINDINGS` is built from it, and the menu bar, footer and help screen will be. To add or change a key, edit the spec; nothing else lists keys by hand. It also holds the sentence shown under a greyed-out menu entry (`WHEN_UNAVAILABLE`), so nobody has to guess what to turn on. `CLI_COMMANDS` says where each command-line command is in the app (a menu entry, the context menu, or "for scripts"), and a scenario fails when a command is missing from it. `shortcuts_doc.py` writes `docs/engineering/keyboard-shortcuts.md` from the catalog (`python -m ster.nav.shortcuts_doc`); a scenario fails when the committed page is stale. It is plain data and imports no toolkit.

Imports: [project](../application/project-py.md), [analysis_base](../domain/analysis-base-py.md), [domain](../domain/domain.md), [metadata_coverage](../domain/metadata-coverage-py.md), [model](../domain/model-py.md), [operations](../domain/operations-py.md), [owl_analysis](../domain/owl-analysis-py.md), [taxonomy_analysis](../domain/taxonomy-analysis-py.md), [workspace](../domain/workspace-py.md), [server_settings](../driven/server-settings-py.md), [__init__](../shared/init-py.md), [paths](../shared/paths-py.md).
