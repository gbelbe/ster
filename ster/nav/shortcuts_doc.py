"""The keyboard-shortcuts page, written from the catalog so it cannot drift from the app.

``python -m ster.nav.shortcuts_doc`` rewrites ``docs/engineering/keyboard-shortcuts.md``; a test fails when the
committed page differs from what this renders.
"""

from __future__ import annotations

from pathlib import Path

from .actions import ACTIONS, CLI_COMMANDS, IN_MENU, Menu, key_label, menu_entries

PAGE = Path("docs") / "engineering" / "keyboard-shortcuts.md"
_TABLE_RULE = "| --- | --- |"


def render() -> str:
    """The whole page, as Markdown."""
    lines = [
        "# Keyboard shortcuts and menus",
        "",
        "Generated from `ster/nav/actions.py` by `python -m ster.nav.shortcuts_doc`; do not edit by hand.",
        "F10 opens the menu bar. Every entry runs the same action as its key.",
        "",
    ]
    for menu in Menu:
        lines += [f"## {menu.value}", "", "| Entry | Key |", _TABLE_RULE]
        lines += [f"| {spec.label} | {_key(spec.keys)} |" for spec in menu_entries(menu)]
        lines.append("")
    lines += [
        "## Keys that are in no menu",
        "",
        "| Action | Key |",
        _TABLE_RULE,
        *[
            f"| {spec.label or spec.id} | {_key(spec.keys)} |"
            for spec in ACTIONS
            if spec.menu is None
        ],
        "",
        "## Command line",
        "",
        "| Command | In the app |",
        _TABLE_RULE,
        *[
            f"| `ster {name}` | {_where(kind, detail)} |"
            for name, (kind, detail) in CLI_COMMANDS.items()
        ],
        "",
    ]
    return "\n".join(lines)


def _key(keys: str) -> str:
    return f"`{key_label(keys)}`" if keys else ""


def _where(kind: str, detail: str) -> str:
    if kind != IN_MENU:
        return detail
    spec = next(spec for spec in ACTIONS if spec.id == detail)
    return f"{spec.menu.value if spec.menu else ''} ▸ {spec.label}"


def main() -> None:
    PAGE.write_text(render(), encoding="utf-8")


if __name__ == "__main__":  # pragma: no cover  # the command line entry
    main()
