"""Everything the TUI needs from outside itself, as one object the composition root builds.

The TUI depends on these ports only (see the module of each for its null object). :func:`install` fills every slot
the TUI reads from; ``None`` empties them all, so a test can start from nothing and a root cannot forget one by
installing seven things by hand.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..core.ports import (
    FileActivity,
    ProjectTools,
    TaxonomyGraphs,
    TaxonomyRepository,
    ViewCatalog,
    ViewerServer,
)
from . import (
    agent,
    endpoints,
    file_activity,
    graphs,
    lint,
    plugin_screens,
    project_tools,
    repository,
    sparql,
    view_catalog,
    viewer_server,
)
from .agent import Agent
from .endpoints import EndpointSessions, NoEndpoints
from .lint import Lint
from .plugin_screens import LintScreens, TraceScreens
from .project_tools import NoProjectTools
from .sparql import SparqlRunner


@dataclass(frozen=True)
class Ports:  # noqa: V102  # a record of what the root hands the TUI
    """The driven ports of the TUI, each filled with the adapter the root chose."""

    repository: TaxonomyRepository
    graphs: TaxonomyGraphs
    view_catalog: ViewCatalog
    viewer_server: ViewerServer
    file_activity: FileActivity
    lint: Lint
    agent: Agent
    sparql: SparqlRunner
    lint_screens: LintScreens
    trace_screens: TraceScreens
    project_tools: ProjectTools = field(default_factory=NoProjectTools)
    endpoints: EndpointSessions = field(default_factory=NoEndpoints)


def install(ports: Ports | None) -> None:
    """Fill every slot of the TUI from *ports*; None empties them all."""
    repository.install(ports.repository if ports else None)
    graphs.install(ports.graphs if ports else None)
    view_catalog.install(ports.view_catalog if ports else None)
    viewer_server.install(ports.viewer_server if ports else None)
    file_activity.install(ports.file_activity if ports else None)
    lint.install(ports.lint if ports else None)
    agent.install(ports.agent if ports else None)
    project_tools.install(ports.project_tools if ports else None)
    sparql.install(ports.sparql if ports else None)
    endpoints.install(ports.endpoints if ports else None)
    plugin_screens.install(
        ports.lint_screens if ports else None, ports.trace_screens if ports else None
    )
