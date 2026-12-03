"""Skip a test that needs a diagnostic code the turtle-lsp program on this machine does not have yet."""

from __future__ import annotations

import functools
import subprocess

import pytest

from ster.plugins.turtle_lsp import binary


@functools.cache
def _codes() -> frozenset[str]:
    program = binary.find()
    if program is None:
        return frozenset()
    done = subprocess.run(  # noqa: S603  # the program is the one ster itself runs
        [str(program), "codes"], capture_output=True, text=True, timeout=30, check=False
    )
    return frozenset(line.split()[0] for line in done.stdout.splitlines() if line.strip())


def needs_code(code: str) -> pytest.MarkDecorator:
    """``@needs_code("skos-label-overlap")``: skipped while the program has no such code (it ships in a later release)."""
    return pytest.mark.skipif(
        code not in _codes(), reason=f"this turtle-lsp has no {code} code yet"
    )
