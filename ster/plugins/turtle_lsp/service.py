"""turtle-lsp as the TUI's :class:`~ster.tui.lint.Lint`: the findings come from the program, the rest is ster's own.

The facets the TUI asks for besides the lint itself (the config, how issues are grouped, the quick fixes and the
SHACL rules ster writes) are the modules of ``ster.plugins.lint``; they hold no part of the program.
"""

from __future__ import annotations

from pathlib import Path

from ster import store
from ster.core import iri_check, quality_coverage
from ster.plugins.lint import config, fixes, lint_cache, report, shapes_author
from ster.plugins.lint.project_shapes import project_root_of

from . import binary, runner
from . import report as turtle_report


class TurtleLint:
    """The installed lint: what turtle-lsp finds, behind the port."""

    @property
    def config(self):  # type: ignore[no-untyped-def]  # the module is the facet; the port types it
        return config

    @property
    def report(self):  # type: ignore[no-untyped-def]  # the module is the facet; the port types it
        return report

    @property
    def fixes(self):  # type: ignore[no-untyped-def]  # the module is the facet; the port types it
        return fixes

    @property
    def shapes(self):  # type: ignore[no-untyped-def]  # the module is the facet; the port types it
        return shapes_author

    def is_active(self) -> bool:
        """Active when the program is there: it comes with ster's wheel, so it is required, not a choice."""
        return binary.find() is not None

    def server_program(self) -> Path | None:
        """The turtle-lsp program: the language server an editor can start, which ster's lint also runs."""
        return binary.find()

    def enforce_active(self) -> bool:
        """Writing SHACL rules is on when the lint is active and the ``enforce`` feature is."""
        return self.is_active() and config.feature_enabled("enforce")

    def overview(
        self, path: Path, context: tuple[Path, ...] = ()
    ) -> tuple[dict[str, int], list[dict[str, str]]]:
        """The lint of *path*, from the disk cache while the file, its *context*, the project's shapes files and
        the config are as they were."""
        program = binary.find()
        root = project_root_of(path)
        shapes = shapes_author_files(path)
        key = lint_cache.config_hash(
            {
                **config.load_config(),
                "with": lint_cache.files_hash([*context, *shapes]),
                "program": _program_stamp(program),
            }
        )
        return lint_cache.get_or_compute(path, key, compute=lambda: _lint(path, root))


def _program_stamp(program: Path | None) -> str:
    """The program's path and modification time: a new version of turtle-lsp makes a new cache key."""
    if program is None:
        return ""
    try:
        return f"{program}:{program.stat().st_mtime_ns}"
    except OSError:
        return f"{program}:"


def shapes_author_files(path: Path) -> list[Path]:
    """Every shapes file of the project *path* belongs to (turtle-lsp reads them from the folder on its own)."""
    from ster.rdf_files import shapes_files_under  # noqa: PLC0415

    return shapes_files_under(project_root_of(path))


def lint_issues(path: Path, root: Path, settings: dict | None = None) -> list[dict[str, str]]:
    """Every finding of *path*: what :func:`_lint` finds, without the counts."""
    return _lint(path, root, settings)[1]


def _lint(
    path: Path, root: Path, settings: dict | None = None
) -> tuple[dict[str, int], list[dict[str, str]]]:
    """What turtle-lsp finds in *path*, and what only ster can say from its model: the invalid IRIs and the coverage
    of labels and definitions."""
    _, issues = runner.lint_overview(path, root)
    taxonomy = store.load(path)
    issues = [
        *issues,
        *iri_check.issues_of(taxonomy),
        *iri_check.file_scheme_issues_of(taxonomy),
        *quality_coverage.issues_of(taxonomy, (settings or config.load_config())["quality"]),
    ]
    settings = settings or config.load_config()
    issues = turtle_report.filtered(issues, settings["select"], settings["ignore"])
    return turtle_report.counts_of(issues), issues
