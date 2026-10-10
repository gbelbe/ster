"""Low-level ``git`` subprocess wrapper shared by every manager mixin.

Kept as a separate module (rather than folded into a mixin) so tests can patch
the actual call site: every mixin reaches these through ``_subprocess._git(...)``
/ ``_subprocess._git_available()`` — a qualified attribute access resolved at
call time — rather than a bare name copied in at import time, so
``patch("ster.git.manager._subprocess._git", ...)`` reliably intercepts calls
made from any mixin, not just this module.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Final

# Anything that talks to the remote gets a deadline: a VPN that has dropped, or a host that
# accepts the connection and never answers, otherwise holds the terminal for as long as the
# server cares to. 30 s is long for a healthy remote and short for a person who is waiting.
NETWORK_TIMEOUT_S: Final = 30.0
_TIMED_OUT: Final = 124  # the exit status timeout(1) uses, so it is recognisable as one


def _git(
    *args: str, cwd: Path | None = None, timeout: float | None = None
) -> subprocess.CompletedProcess:
    """Run ``git *args``. With *timeout*, a git that has not finished by then is killed and the
    result is a failed one (status 124) saying so, so callers handle it like any other failure."""
    try:
        return subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            ["git", *args],
            _TIMED_OUT,
            "",
            f"git {args[0]} timed out after {timeout:g}s: the remote did not answer",
        )


def _git_available() -> bool:
    try:
        r = subprocess.run(["git", "--version"], capture_output=True)
        return r.returncode == 0
    except FileNotFoundError:
        return False
