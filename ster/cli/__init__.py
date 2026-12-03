"""Typer CLI — load, operate, save pattern for every mutating command.

Split across submodules by concern (bootstrap, file picker, workspace UI,
commands, export, publish, home screen). Every name that used to live
directly in ster/cli.py — including the underscore-prefixed helpers several
tests patch/import directly — is re-exported here unchanged, so
`from ster.cli import X` and `ster.cli.X` keep working. A patch aimed at one
of these names should target the submodule that actually calls it (e.g.
``ster.cli._home._print_welcome``), not this re-export surface — see the
individual submodules for where each name is defined and used.
"""

from __future__ import annotations

from rich.prompt import Confirm, Prompt

from .. import (  # noqa: F401  (re-exported for `ster.cli.store`/`ster.cli.operations`)
    operations,
    store,
)
from ..display import console  # noqa: F401  (re-exported for `ster.cli.console`)
from ._app import (
    _ANSI_BLUE,
    _ANSI_BOLD,
    _ANSI_BRIGHT_CYAN,
    _ANSI_CYAN,
    _ANSI_DIM,
    _ANSI_GREEN,
    _ANSI_INVERSE,
    _ANSI_MAGENTA,
    _ANSI_RED,
    _ANSI_RESET,
    _ANSI_YELLOW,
    _AUTHOR,
    _CANCELLED_MESSAGE,
    _CLEAR_LINE,
    _PYPI_URL,
    _SUBCOMMANDS,
    _TAXONOMY_FILE_HELP,
    _TAXONOMY_GLOBS,
    _TAXONOMY_SUFFIXES,
    _VERSION,
    _VERSION_CACHE,
    _app_callback,
    _check_new_version,
    _newer,
    _parse_changelog_section,
    _print_welcome,
    _version_callback,
    app,
    err,
)
from ._cache_cmd import cmd_cache_clear  # noqa: F401  (registers `ster cache clear`)
from ._commands_edit import (
    _validate_concept_issues,
    _validate_orphan_issues,
    cmd_add,
    cmd_convert,
    cmd_define,
    cmd_handles,
    cmd_label,
    cmd_move,
    cmd_relate,
    cmd_remove,
    cmd_rename,
    cmd_show,
    cmd_subclass,
    cmd_validate,
)
from ._constants import (
    _CHANGE_FILE_SENTINEL,
    _DEMO_FILE,
    _DEMO_SENTINEL,
    _GRAPH_SENTINEL,
    _MCP_SENTINEL,
    _MENU_COLOURS,
    _PICKER_RETRY,
    _QUIT_SENTINEL,
)
from ._examples import attach_examples
from ._export import (
    _collect_reachable,
    _free_graph_port,
    _humanize,
    _make_taxonomy_commit_msg,
    _run_graph_viz_interactive,
)
from ._file_picker import (
    _arrow_file_picker,
    _handle_arrow_escape,
    _handle_digit_key,
    _handle_enter_key,
    _handle_escape_key,
    _handle_picker_key,
    _load_session,
    _parse_typed_number,
    _pick_file,
    _pick_file_interactive,
    _pick_file_prompt_loop,
    _picker_item_label,
    _print_file_picker_prompt,
    _render_picker,
    _resolve_file,
    _resolve_picker_digit_choice,
    _resolve_picker_name_choice,
    _save_session,
    _session_cache_path,
)
from ._home import (
    _found_taxonomy_files,
    _home_obtain_action,
    _home_perform,
    _home_screen,
    _open_selected_in_viewer,
    _print_home_intro,
    main,
)
from ._inspect_cmd import cmd_inspect  # noqa: F401  (registers `ster inspect`)
from ._lint_cmd import cmd_lint  # noqa: F401  # registers `ster lint`
from ._publish import (
    _pause_until_acknowledged,
    _print_mcp_connection,
    _run_mcp_connect_interactive,
    mcp_connection_info,
)
from ._query_launcher import (
    _dispatch_menu_action,
    _load_demo_into_cwd,
    _offer_keep_demo_edits,
)
from ._rdfxml import (
    _maybe_backconvert,
    _maybe_prompt_rdfxml_convert,
)
from ._serve import (
    cmd_init_ci,
    cmd_serve,
)
from ._state import (
    ci_check_done as _ci_check_done,
)
from ._state import (
    converted_from as _converted_from,
)
from ._state import (
    rdfxml_checked as _rdfxml_checked,
)
from ._state import (
    session_file as _session_file,
)
from ._taxonomy_io import (
    _load,
    _load_safe,
    _resolve,
    _run,
    _save,
)
from ._viewer import (
    _finish_configured_git,
    _handle_viewer_git,
    _is_interactive_terminal,
    _offer_git_tracking,
    _open_viewer,
    _prewarm_lint,
    _start_git_fetch,
)
from ._viz_cmd import cmd_viz_new  # noqa: F401  (registers `ster viz new`)
from ._workspace_ui import (
    _CHECKBOX_MOVES,
    _context_checkbox_picker,
    _home_action_menu,
    _home_actions,
    _home_menu_fallback,
    _load_workspace,
    _read_checkbox_key,
    _render_arrow_menu,
    _render_checkboxes,
    _resolve_broken_mappings_at_load,
    _run_arrow_menu,
    _select_home_file,
    _select_home_file_numeric,
    _toggled,
    context_files_for,
    parse_context_choice,
    prompt_for_context_files,
)

__all__ = [
    "Confirm",
    "console",
    "Prompt",
    "_ANSI_BLUE",
    "_ANSI_BOLD",
    "_ANSI_BRIGHT_CYAN",
    "_ANSI_CYAN",
    "_ANSI_DIM",
    "_ANSI_GREEN",
    "_ANSI_INVERSE",
    "_ANSI_MAGENTA",
    "_ANSI_RED",
    "_ANSI_RESET",
    "_ANSI_YELLOW",
    "_AUTHOR",
    "_CANCELLED_MESSAGE",
    "_CHANGE_FILE_SENTINEL",
    "_CHECKBOX_MOVES",
    "_CLEAR_LINE",
    "_DEMO_FILE",
    "_DEMO_SENTINEL",
    "_GRAPH_SENTINEL",
    "_MCP_SENTINEL",
    "_MENU_COLOURS",
    "_PICKER_RETRY",
    "_PYPI_URL",
    "_QUIT_SENTINEL",
    "_SUBCOMMANDS",
    "_TAXONOMY_FILE_HELP",
    "_TAXONOMY_GLOBS",
    "_TAXONOMY_SUFFIXES",
    "_VERSION",
    "_VERSION_CACHE",
    "_app_callback",
    "_arrow_file_picker",
    "_check_new_version",
    "_ci_check_done",
    "_collect_reachable",
    "_context_checkbox_picker",
    "_converted_from",
    "_dispatch_menu_action",
    "_finish_configured_git",
    "_found_taxonomy_files",
    "_free_graph_port",
    "_handle_arrow_escape",
    "_handle_digit_key",
    "_handle_enter_key",
    "_handle_escape_key",
    "_handle_picker_key",
    "_handle_viewer_git",
    "_home_action_menu",
    "_home_actions",
    "_home_menu_fallback",
    "_home_obtain_action",
    "_home_perform",
    "_home_screen",
    "_humanize",
    "_is_interactive_terminal",
    "_load",
    "_load_demo_into_cwd",
    "_load_safe",
    "_load_session",
    "_load_workspace",
    "_make_taxonomy_commit_msg",
    "_maybe_backconvert",
    "_maybe_prompt_rdfxml_convert",
    "_newer",
    "_offer_git_tracking",
    "_offer_keep_demo_edits",
    "_open_selected_in_viewer",
    "_open_viewer",
    "_parse_changelog_section",
    "_parse_typed_number",
    "_pause_until_acknowledged",
    "_pick_file",
    "_pick_file_interactive",
    "_pick_file_prompt_loop",
    "_picker_item_label",
    "_prewarm_lint",
    "_print_file_picker_prompt",
    "_print_home_intro",
    "_print_mcp_connection",
    "_print_welcome",
    "_rdfxml_checked",
    "_read_checkbox_key",
    "_render_arrow_menu",
    "_render_checkboxes",
    "_render_picker",
    "_resolve",
    "_resolve_broken_mappings_at_load",
    "_resolve_file",
    "_resolve_picker_digit_choice",
    "_resolve_picker_name_choice",
    "_run",
    "_run_arrow_menu",
    "_run_graph_viz_interactive",
    "_run_mcp_connect_interactive",
    "_save",
    "_save_session",
    "_select_home_file",
    "_select_home_file_numeric",
    "_session_cache_path",
    "_session_file",
    "_start_git_fetch",
    "_toggled",
    "_validate_concept_issues",
    "_validate_orphan_issues",
    "_version_callback",
    "app",
    "cmd_add",
    "cmd_convert",
    "cmd_define",
    "cmd_handles",
    "cmd_init_ci",
    "cmd_label",
    "cmd_move",
    "cmd_relate",
    "cmd_remove",
    "cmd_rename",
    "cmd_serve",
    "cmd_show",
    "cmd_subclass",
    "cmd_validate",
    "context_files_for",
    "err",
    "main",
    "mcp_connection_info",
    "operations",
    "parse_context_choice",
    "prompt_for_context_files",
    "store",
]

# Every command module above has registered its commands by now, so their
# --help pages can be given the examples and the app its scripting notes.
attach_examples(app)
