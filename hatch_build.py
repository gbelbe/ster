"""Build hook: a wheel that carries the turtle-lsp program is a wheel for one platform, not a pure Python one.

``scripts/fetch_turtle_lsp.py`` puts the program in ``ster/_bin/``. When the program is there and the build is told
the platform (``STER_WHEEL_PLATFORM``, a wheel platform tag such as ``macosx_11_0_arm64``), the wheel is tagged
``py3-none-<platform>``, so pip picks the one made for the machine. Without the program, or without a platform,
nothing changes: the wheel stays pure Python, and ster looks for turtle-lsp on ``PATH``.
"""

from __future__ import annotations

import os
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

PLATFORM_ENV = "STER_WHEEL_PLATFORM"


def tag_for(platform: str | None, program_present: bool) -> str | None:
    """The wheel tag to force, or None to leave the wheel as it is."""
    if platform and program_present:
        return f"py3-none-{platform}"
    return None


class CustomBuildHook(BuildHookInterface):  # noqa: V102  # hatch loads it by name
    def initialize(self, version: str, build_data: dict) -> None:  # noqa: V105  # hatch calls it
        bin_dir = Path(self.root) / "ster" / "_bin"
        present = bin_dir.is_dir() and any(
            p.name.startswith("turtle-lsp") for p in bin_dir.iterdir()
        )
        tag = tag_for(os.environ.get(PLATFORM_ENV), present)
        if tag:
            build_data["pure_python"] = False
            build_data["tag"] = tag
            build_data["force_include"][str(bin_dir)] = "ster/_bin"
