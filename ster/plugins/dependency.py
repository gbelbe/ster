"""What a plugin needs installed, and whether it is: the plugin side of :mod:`ster.dependencies`.

A plugin that is switched on but whose package is missing used to vanish without a word: its menu item and its
features simply never appeared. Every surface now asks :func:`missing_dependency` and shows what it returns.
"""

from __future__ import annotations

import importlib

from .registry import get


def missing_dependency(plugin_id: str) -> str | None:
    """Why *plugin_id* cannot run for want of its package, with the command that fixes it; None when it can.

    The plugin's own ``deps.is_installed`` decides (a plugin may check more than that the import works), and nothing
    is imported unless the plugin names a package: one with no installable package has none to miss.
    """
    spec = get(plugin_id)
    needs = spec.requires if spec else None
    if spec is None or needs is None:
        return None
    if importlib.import_module(f"ster.plugins.{spec.id}.deps").is_installed():
        return None
    return needs.missing_message(spec.name)
