"""Where ster keeps its files for the user: settings under ``config_dir()``, caches under ``cache_dir()``.

Every module that persists something asks here instead of spelling ``~/.config/ster`` itself, so the
location is decided in one place. ``STER_CONFIG_HOME`` and ``STER_CACHE_HOME`` move them (a sandbox, a
container, a test run): set them before ster is imported and nothing else needs to be told.
"""

from __future__ import annotations

import os
from pathlib import Path

CONFIG_HOME_ENV = "STER_CONFIG_HOME"
CACHE_HOME_ENV = "STER_CACHE_HOME"


def home() -> Path:
    """The user's home folder: the one place that asks, for things that live in it but are not ster's own files."""
    return Path.home()


def config_dir() -> Path:
    """The folder of the user's ster settings (default ``~/.config/ster``)."""
    override = os.environ.get(CONFIG_HOME_ENV)
    return Path(override) if override else Path.home() / ".config" / "ster"


def cache_dir() -> Path:
    """The folder of ster's caches (default ``~/.cache/ster``)."""
    override = os.environ.get(CACHE_HOME_ENV)
    return Path(override) if override else Path.home() / ".cache" / "ster"
