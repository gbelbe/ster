"""Shared fixtures for all test modules.

Importing this package, which happens before conftest or any test module, gives the run its own
ster home: the user's settings and caches live in a temporary folder, named by the two environment
variables ster reads (see ster/paths.py), and the update check is switched off. Nothing in ster
needs to be patched one module at a time to keep a test off the developer's real ~/.config/ster.
"""

from __future__ import annotations

import atexit
import os
import shutil
import tempfile
from pathlib import Path

_HOME = Path(tempfile.mkdtemp(prefix="ster-tests-"))
SANDBOX_CONFIG = _HOME / "config"
SANDBOX_CACHE = _HOME / "cache"

os.environ["STER_CONFIG_HOME"] = str(SANDBOX_CONFIG)
os.environ["STER_CACHE_HOME"] = str(SANDBOX_CACHE)
os.environ["STER_NO_UPDATE_CHECK"] = "1"
atexit.register(shutil.rmtree, _HOME, ignore_errors=True)
