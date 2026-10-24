"""A viz tool whose module imports the editor model: the isolation check must catch it."""

from __future__ import annotations

from ster import model  # noqa: F401
from tests.support.fake_viz import EscapingTool


class LoadsTheModel(EscapingTool):
    def __init__(self) -> None:
        super().__init__("loads-model")
