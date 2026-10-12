"""A package ster can run without, and the words for when something needs it.

Whatever needs an optional package declares it once as a :class:`Dependency` and asks it: is it there, and if not,
what to say and which command fixes it where ster is running. A plugin, an HTTPS call and the graph server all go
through the same three methods, so a missing package reads the same everywhere and nobody writes an install command
by hand. The command follows how ster was installed (``pip`` in an ordinary environment, ``uv tool install`` in a
``uv tool`` one, which has no pip) and keeps what that installation already had.
"""

from __future__ import annotations

import importlib
import importlib.util
import re
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

_NAME_END = re.compile(r"[<>=!~\[; ]")


class MissingDependency(ImportError):
    """A feature asked for a package that is not installed; the message says which, and how to install it."""


@dataclass(frozen=True)
class Dependency:
    """One installable package: the name it is imported by, the requirement that installs it, and optionally the
    ster extra (``ster[<extra>]``) that brings it."""

    module: str
    requirement: str
    extra: str = ""

    @property
    def package(self) -> str:
        """The distribution name, without any version."""
        return _NAME_END.split(self.requirement, maxsplit=1)[0]

    def is_installed(self) -> bool:
        """True when the package can be imported (found, and importable: a broken install counts as missing)."""
        if importlib.util.find_spec(self.module) is None:
            return False
        try:
            importlib.import_module(self.module)
        except Exception:  # noqa: BLE001 - whatever stops the import makes the package unusable
            return False
        return True

    def install_command(self) -> str:
        """The command that adds this package to the environment ster is running in."""
        if is_uv_tool_env():
            return _uv_tool_command(self.package)
        return f"pip install 'ster[{self.extra}]'" if self.extra else f"pip install {self.package}"

    def missing_message(self, needed_for: str) -> str:
        """What to tell the user when *needed_for* (a feature, in words) cannot run for want of this package."""
        return (
            f"{needed_for} needs the {self.package} package, which is not installed. "
            f"Run: {self.install_command()}"
        )

    def require(self, needed_for: str) -> None:
        """Raise :class:`MissingDependency` with the message above unless the package is installed."""
        if not self.is_installed():
            raise MissingDependency(self.missing_message(needed_for))


def first_missing(*dependencies: Dependency) -> Dependency | None:
    """The first of *dependencies* that is not installed, or None when all are."""
    return next((d for d in dependencies if not d.is_installed()), None)


def require_all(needed_for: str, *dependencies: Dependency) -> None:
    """Raise :class:`MissingDependency` for the first of *dependencies* that is not installed."""
    if (missing := first_missing(*dependencies)) is not None:
        raise MissingDependency(missing.missing_message(needed_for))


def is_uv_tool_env() -> bool:
    """True when ster runs from a ``uv tool`` environment: it has no pip and is changed with ``uv tool install``."""
    return (Path(sys.prefix) / "uv-receipt.toml").is_file()


def _tool_requirements() -> list[dict]:
    """The requirements ``uv tool install`` recorded for this environment: ster itself first, then each --with."""
    try:
        receipt = tomllib.loads((Path(sys.prefix) / "uv-receipt.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return list(receipt.get("tool", {}).get("requirements", []))


def _uv_tool_command(package: str) -> str:
    """``uv tool install`` for the environment ster runs in, with *package* added.

    It reproduces how ster was installed (an editable checkout stays editable, the extras it was installed with
    stay, or reinstalling would quietly drop what they brought) and keeps the packages already added with
    ``--with``: ``uv tool install --force`` replaces them, it does not add.
    """
    first, *others = _tool_requirements() or [{"name": "ster"}]
    where = first.get("editable") or first.get("name", "ster")
    extras = f"[{','.join(first['extras'])}]" if first.get("extras") else ""
    target = f"'{where}{extras}'" if extras else where
    source = f"--editable {target}" if first.get("editable") else target
    withs = dict.fromkeys([r["name"] for r in others if r.get("name")] + [package])
    return " ".join(["uv tool install --force", source, *(f"--with {name}" for name in withs)])


def install(requirement: str) -> tuple[bool, str]:
    """Install *requirement* into the interpreter ster runs in; ``(ok, output)``.

    pip is used when this interpreter has it. A ``uv tool`` environment has none, so ``uv pip`` is used there; when
    neither exists the output says so instead of failing in a way nobody sees.
    """
    if importlib.util.find_spec("pip") is not None:
        command = [sys.executable, "-m", "pip", "install", requirement]
    elif uv := shutil.which("uv"):
        command = [uv, "pip", "install", "--python", sys.executable, requirement]
    else:
        return (
            False,
            f"No installer found: this environment has neither pip nor uv. Install {requirement} yourself.",
        )
    proc = subprocess.run(command, capture_output=True, text=True, check=False)
    return proc.returncode == 0, proc.stdout + proc.stderr
