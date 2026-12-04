---
type: Package
title: tui
description: '``ster.tui`` — the Textual ontology browser & editor (the "New-TUI").'
code:
- ster/tui
relations:
  imports:
  - /application/core.md
  - /application/diagnosis-py.md
  - /application/edit-target-py.md
  - /application/graph-layout-py.md
  - /application/graph-origin-py.md
  - /application/link-opener-py.md
  - /application/project-py.md
  - /application/provenance-py.md
  - /application/session-files-py.md
  - /application/session-py.md
  - /application/sparql-types-py.md
  - /application/working-file-py.md
  - /domain/annotation-properties-py.md
  - /domain/domain.md
  - /domain/metadata-coverage-py.md
  - /domain/model-py.md
  - /domain/operations-py.md
  - /domain/source-lines-py.md
  - /domain/workspace-py.md
  - /driven/clipboard-py.md
  - /driven/entity-source-py.md
  - /driven/plugins.md
  - /driven/query-trace.md
  - /driven/server-settings-py.md
  - /driven/sparql-endpoint-py.md
  - /driven/sparql-presets-py.md
  - /driving/nav.md
  - /shared/editor-extension-py.md
  - /shared/editor-launch-py.md
  - /shared/file-stamps-py.md
  - /shared/init-py.md
  - /shared/lint-lines-py.md
  - /shared/lsp-setup-py.md
  - /shared/paths-py.md
  - /shared/rdf-files-py.md
  - /shared/version-py.md
---
# tui

``ster.tui`` — the Textual ontology browser & editor (the "New-TUI").

The menu bar (`menu_bar.py`, behaviour in `app/_menu_bar.py`) sits under the header: F10 or a click opens a menu, the arrows move, Enter runs the entry's action, Esc closes. Its menus and entries are read from `ster.nav.actions`, as are the help screen's key list and the footer (only the few keys flagged `in_footer`: search, actions, menu, help, quit); entries the app cannot run now (`check_action`) are greyed, with the reason under them. Three entries act on the project, not the ontology: File ▸ Save a copy as…, Settings ▸ Clear saved graphs and Check ▸ Create CI workflow (`app/_project_tools.py`); they call the `ProjectTools` port through `project_tools.py`, which the composition root fills (`compose_tools.py`).

The header chip and the Files menu (`working_file_chip.py`, behaviour in `app/_working_file.py`) show the open files and what each may do (`ster.session_files`): Enter locks or unlocks a file without re-reading it, `m` makes it the main file, and the choice is remembered in the project. A row from an editable context file names its file; a row from a read-only one has the lock. A new entity is saved in the file `edit_target` chooses, and the person is asked (`app/_placement.py`) only when no file stands out.

Explore ▸ "Open folder in editor" (e, `app/_open_editor.py`) hands the open file's project folder to the editor whose command is on `PATH` (VS Code, Cursor, Windsurf, VSCodium or Zed; `ster.editor_launch`), asks which one when several are, and says which it used; with no file open the entry is greyed out. When no editor command is on `PATH` but one of them is installed as an application, a window gives the command that puts it on `PATH`. (Expand all is `E`: `e` is the editor.) The folder opens as it is: turtle-lsp needs no project file, so ster writes nothing into it. For a VS Code editor (VS Code, Cursor, Windsurf, VSCodium) ster first asks it, off the UI thread, whether it has ster's turtle-lsp extension (`ster.editor_extension`); when it does not, a choice offers "Set up and open", which writes, builds and installs the extension (naming each step) and then opens the folder, or "Open as it is". Without Node.js or without the turtle-lsp program ster says so and opens the folder; a setup that fails says why and opens it too; Escape starts nothing. After a setup, a window that was already open needs "Developer: Reload Window". Zed and Neovim are not asked.

Settings ▸ "Language server for .ttl files…" asks which editor (VS Code, Zed, Neovim), writes that editor's extension into `<ster config>/lsp/<editor>/` (`ster.lsp_setup`) and shows the steps to finish the setup in a scrollable window, with the path of the turtle-lsp program ster carries filled in (the lint port's `server_program`).

The terminal editor watches its open files (`_file_watch`, every second, a `stat` each). When another program changes one, ster reads the files again off the UI thread, swaps the model in (staying on the entity being shown when it still exists) and says so: "Change on onto.ttl detected: updated in ster, no errors.", or "…with N errors: press ! to fix.", or that the file cannot be read and the previous version stays. Its own saves are recognised (the stamps are accepted after each write), and a tick is skipped while ster has an edit to write. Undo history does not survive a reload. The open graph, map and timeline pages are given the reloaded model too, with the names of the changed files, and each says so (`ster.reload_notice`); ster's own saves are not announced to them.

Imports: [core](../application/core.md), [diagnosis](../application/diagnosis-py.md), [edit_target](../application/edit-target-py.md), [graph_layout](../application/graph-layout-py.md), [graph_origin](../application/graph-origin-py.md), [link_opener](../application/link-opener-py.md), [project](../application/project-py.md), [provenance](../application/provenance-py.md), [session_files](../application/session-files-py.md), [session](../application/session-py.md), [sparql_types](../application/sparql-types-py.md), [working_file](../application/working-file-py.md), [annotation_properties](../domain/annotation-properties-py.md), [domain](../domain/domain.md), [metadata_coverage](../domain/metadata-coverage-py.md), [model](../domain/model-py.md), [operations](../domain/operations-py.md), [source_lines](../domain/source-lines-py.md), [workspace](../domain/workspace-py.md), [clipboard](../driven/clipboard-py.md), [entity_source](../driven/entity-source-py.md), [plugins](../driven/plugins.md), [query_trace](../driven/query-trace.md), [server_settings](../driven/server-settings-py.md), [sparql_endpoint](../driven/sparql-endpoint-py.md), [sparql_presets](../driven/sparql-presets-py.md), [nav](nav.md), [editor_extension](../shared/editor-extension-py.md), [editor_launch](../shared/editor-launch-py.md), [file_stamps](../shared/file-stamps-py.md), [__init__](../shared/init-py.md), [lint_lines](../shared/lint-lines-py.md), [lsp_setup](../shared/lsp-setup-py.md), [paths](../shared/paths-py.md), [rdf_files](../shared/rdf-files-py.md), [_version](../shared/version-py.md).
