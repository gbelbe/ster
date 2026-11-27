"""The ids of the lint report lines that speak about SHACL shapes, shared by the lint and the screens that show it."""

from __future__ import annotations

from typing import Final

#: A shape and how many entities it applies to: information, not a problem.
SHAPE_APPLIES: Final = "SHAPE000"
#: A shape that applies to nothing, because no opened file defines the class it is aimed at.
SHAPE_MATCHES_NOTHING: Final = "SHAPE001"
SHAPE_LINES: Final = (SHAPE_APPLIES, SHAPE_MATCHES_NOTHING)
