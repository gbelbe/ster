"""Optional-dependency guard for the semanticlint plugin.

``semanticlint`` is an *optional* dependency (``ster[semanticlint]``): the plugin,
not core ster, owns it. Nothing here imports the library at module load; callers ask
:func:`is_installed` first and only import the runner/checks when it returns True.
:func:`install` shells out to pip on demand (used by the config tab's Install button).
"""

from __future__ import annotations

import importlib
import importlib.util

# The pip requirement the plugin needs; kept in sync with the registry spec.
REQUIREMENT = "semanticlint>=0.2"


def is_installed() -> bool:
    """True when the ``semanticlint`` library can actually be **imported** in this env.

    A mere ``find_spec`` isn't enough: a present-but-broken install (the package is
    found, but importing it raises — e.g. a missing transitive dependency) must count
    as *not usable*, or ``is_active()`` goes True and the lint path crashes on the
    import. So confirm the spec exists (cheap) and that the import succeeds.
    """
    if importlib.util.find_spec("semanticlint") is None:
        return False
    try:
        importlib.import_module("semanticlint")
        return True
    except Exception:  # noqa: BLE001 — any import failure means "not usable"
        return False


def install(requirement: str = REQUIREMENT) -> tuple[bool, str]:
    """Install *requirement* into the running interpreter (pip, or uv where there is no pip); (ok, output)."""
    from ...dependencies import install as _install  # noqa: PLC0415

    return _install(requirement)
