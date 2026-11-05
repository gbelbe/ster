"""The semanticlint plugin as the TUI's :class:`~ster.tui.lint.Lint`: its modules, handed over as the port's facets."""

from __future__ import annotations

from pathlib import Path

from ster.tui.lint import LintConfig, LintFixes, LintReport, LintShapes

from .. import semanticlint as plugin
from . import config, fixes, report, shapes_author


class SemanticLint:
    """The installed lint: what the plugin's modules answer, behind the port."""

    @property
    def config(self) -> LintConfig:
        return config

    @property
    def report(self) -> LintReport:
        return report

    @property
    def fixes(self) -> LintFixes:
        return fixes

    @property
    def shapes(self) -> LintShapes:
        return shapes_author

    def is_active(self) -> bool:
        return plugin.is_active()

    def enforce_active(self) -> bool:
        return plugin.enforce_active()

    def overview(self, path: Path) -> tuple[dict[str, int], list[dict[str, str]]]:
        """The file's lint, from the disk cache while the file and the config are unchanged.

        The runner imports the semanticlint library, so it is imported here and not when the root wires this in:
        a library that is present but broken must fail inside the caller's guard, not stop ster from starting.
        """
        from . import lint_cache  # noqa: PLC0415
        from .runner import lint_overview  # noqa: PLC0415

        key = lint_cache.config_hash(config.load_config())
        return lint_cache.get_or_compute(path, key, compute=lambda: lint_overview(path))
