"""The conformance suite: what any viz tool must pass to plug into ster.

A tool's whole test file can be::

    from ster.viz_kit.testing import VizToolConformance

    class TestCharts(VizToolConformance):
        tool = "charts"          # its entry point in the group ``ster.viz_tools``

Each ``test_*`` method is one check, and each fails with a message that says what to fix. A test
that has no entry point to load (the kit's own tests, a tool still being written) overrides
:meth:`VizToolConformance.make_tool` instead.

Conformance is not visual correctness: it proves a tool plugs in, stays isolated and escapes the
data it is given. Whether a map looks right is for the tool's own tests.

Where this suite is thinner than the design (``docs/architecture/target-architecture.md`` 6.1):
a page handler is given only its request, never an API client, so "the page used only the
declared read contract" has nothing to observe yet; and the MCP ``show_<view>`` tool and the TUI
action do not exist yet, so *projections* checks what they will be built from. Both grow with
the phases that add them.
"""

from __future__ import annotations

import html
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any, ClassVar, Final
from unittest import mock

from ster.result_profile import ResultProfile, profile_of
from ster.viz_registry import VizRegistry
from ster.viz_tool import (
    CONTRACT_VERSION,
    ApiHandler,
    PageHandler,
    PageRequest,
    Sample,
    ViewRequest,
    VizTool,
)

ENTRY_POINT_GROUP: Final = "ster.viz_tools"
PUBLIC_BASE_URL: Final = "https://ster.example.org"
# What a tool must not load: the terminal UI, the MCP server and the editor model.
FORBIDDEN_MODULES: Final = (
    "ster.tui",
    "ster.nav",
    "ster.mcp_server",
    "ster.mcp_context",
    "ster.mcp_views",
    "ster.model",
    "ster.store",
)
_JSON_TYPES: Final = frozenset(
    {"string", "number", "integer", "boolean", "array", "object", "null"}
)
# Possessive quantifiers: the adjacent \s* runs could otherwise be split many ways, so a long run of spaces
# that does not end in "//" cost quadratic or worse time. None of what follows a run can be whitespace, so
# giving nothing back changes no match.
_EXTERNAL = re.compile(r"""(?:src|href|url\()\s*+=?+\s*+["']?+\s*+(?:https?:)?//""", re.I)


def _profile(sample: Sample) -> ResultProfile:
    return profile_of(sample.columns, sample.rows, sample.query_type)


def _request(options: dict[str, Any] | None = None) -> ViewRequest:
    return ViewRequest("SELECT * WHERE { ?s ?p ?o }", PUBLIC_BASE_URL, options or {})


def schema_problems(schema: object) -> list[str]:
    """What is wrong with *schema* as the parameters of a tool (structural, not the full meta-schema)."""
    if not isinstance(schema, dict) or schema.get("type") != "object":
        return ["the parameters are a JSON Schema whose type is 'object'"]
    properties = schema.get("properties", {})
    if not isinstance(properties, dict):
        return ["'properties' is an object of schemas"]
    problems = [
        f"property {name!r} has no valid JSON type"
        for name, spec in properties.items()
        if not isinstance(spec, dict) or not _has_json_type(spec)
    ]
    required = schema.get("required", [])
    unknown = [r for r in required if r not in properties] if isinstance(required, list) else []
    return problems + [f"required {name!r} is not a property" for name in unknown]


def _has_json_type(spec: dict[str, Any]) -> bool:
    declared = spec.get("type")
    if declared is None:
        return any(key in spec for key in ("enum", "anyOf", "oneOf", "const"))
    kinds = declared if isinstance(declared, list) else [declared]
    return all(kind in _JSON_TYPES for kind in kinds)


class BarePageHost:
    """A :class:`~ster.viz_tool.PageHost` over dicts: records what a tool mounted."""

    def __init__(self) -> None:
        self.pages: dict[str, PageHandler] = {}
        self.duplicates: list[str] = []
        self.asset_dirs: list[Path] = []
        self.apis: dict[str, ApiHandler] = {}

    def page(self, path: str, handler: PageHandler) -> None:
        if path in self.pages:
            self.duplicates.append(path)
        self.pages[path] = handler

    def assets(self, directory: Path) -> None:
        self.asset_dirs.append(directory)

    def api(self, path: str, handler: ApiHandler) -> None:
        if path in self.apis:
            self.duplicates.append(f"api {path}")
        self.apis[path] = handler

    def render(self, path: str, query: dict[str, str] | None = None, embed: bool = False) -> str:
        return self.pages[path](PageRequest(query or {}, embed))


@contextmanager
def network_blocked() -> Iterator[None]:
    """Make any socket connection fail, to prove a call is pure."""

    def refuse(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("the tool opened a network connection")

    with (
        mock.patch.object(socket.socket, "connect", refuse),
        mock.patch.object(socket, "create_connection", refuse),
        mock.patch.object(socket, "getaddrinfo", refuse),
    ):
        yield


def _run_python(code: str) -> subprocess.CompletedProcess[str]:
    """Run *code* in a fresh interpreter that sees the same modules as this one."""
    env = {"PYTHONPATH": os.pathsep.join(p for p in sys.path if p), "PATH": ""}
    with tempfile.TemporaryDirectory() as empty:  # not the project folder: nothing there to import
        return subprocess.run(
            [sys.executable, "-s", "-c", code],
            capture_output=True,
            text=True,
            env=env,
            cwd=empty,
            check=False,
        )


def _factory_code(tool: VizTool) -> str:
    cls = type(tool)
    return f"import importlib; make = getattr(importlib.import_module({cls.__module__!r}), {cls.__qualname__!r})"


class VizToolConformance:
    """Subclass it, name the tool, and every check below runs against it."""

    tool: ClassVar[str | None] = None
    """The tool's entry point name in ``ster.viz_tools``."""

    def make_tool(self) -> VizTool:
        """The tool under test: loaded from its entry point, or built by an override."""
        assert self.tool, "set `tool = '<entry point name>'` or override make_tool()"
        found = entry_points(group=ENTRY_POINT_GROUP, name=self.tool)
        assert found, f"no entry point {self.tool!r} in the group {ENTRY_POINT_GROUP!r}"
        return next(iter(found)).load()()

    def _mounted(self) -> tuple[VizTool, BarePageHost]:
        tool, host = self.make_tool(), BarePageHost()
        tool.mount(host)
        return tool, host

    def test_discovery(self) -> None:
        """The tool loads, its descriptor is valid and it targets a supported contract."""
        tool = self.make_tool()
        assert isinstance(tool, VizTool), "the tool lacks descriptor, offer, mount or samples"
        descriptor = tool.descriptor
        if self.tool:
            assert descriptor.name == self.tool, (
                f"the entry point is {self.tool!r} but the descriptor is named {descriptor.name!r}"
            )
        assert descriptor.contract_version == CONTRACT_VERSION, (
            f"targets contract version {descriptor.contract_version}, ster supports {CONTRACT_VERSION}"
        )
        assert not (problems := schema_problems(dict(descriptor.parameters))), "; ".join(problems)
        VizRegistry([tool])  # refuses what the registry would refuse at startup

    def test_isolation(self) -> None:
        """Importing the tool loads no TUI, MCP server or editor model."""
        tool = self.make_tool()
        code = (
            f"import sys, importlib; importlib.import_module({type(tool).__module__!r})\n"
            f"bad = [m for m in sys.modules if any(m == f or m.startswith(f + '.') "
            f"for f in {FORBIDDEN_MODULES!r})]\n"
            "print(','.join(sorted(bad)))"
        )
        done = _run_python(code)
        assert done.returncode == 0, f"the tool's module does not import alone:\n{done.stderr}"
        assert not done.stdout.strip(), f"importing the tool loads {done.stdout.strip()}"

    def test_offer(self) -> None:
        """A positive sample gets a link on the public base URL, a negative one a reason, offline."""
        tool = self.make_tool()
        samples = tool.samples()
        assert samples.shows and samples.does_not_show, "give at least one sample of each kind"
        with network_blocked():
            for sample in samples.shows:
                offer = tool.offer(_profile(sample), _request())
                assert offer.url, f"{sample.name}: expected a link, got {offer.reason!r}"
                assert offer.url.startswith(PUBLIC_BASE_URL), (
                    f"{sample.name}: the link {offer.url!r} ignores the public base URL"
                )
            for sample in samples.does_not_show:
                offer = tool.offer(_profile(sample), _request())
                assert offer.url is None and offer.reason, f"{sample.name}: expected a reason"

    def test_mount(self) -> None:
        """Routes are well formed and unique, assets exist, nothing loads from a CDN."""
        _, host = self._mounted()
        assert host.pages or host.asset_dirs or host.apis, "the tool mounted nothing"
        assert not host.duplicates, f"routes declared twice: {host.duplicates}"
        for path in (*host.pages, *host.apis):
            assert path.startswith("/") and ".." not in path, f"bad route {path!r}"
        for directory in host.asset_dirs:
            assert directory.is_dir(), f"asset directory {directory} does not exist"
            self._assert_no_cdn(directory)

    @staticmethod
    def _assert_no_cdn(directory: Path) -> None:
        for file in directory.rglob("*"):
            if file.suffix in {".html", ".css", ".js"}:
                match = _EXTERNAL.search(file.read_text(encoding="utf-8", errors="ignore"))
                assert not match, f"{file.name} loads from an external address ({match.group(0)!r})"

    def test_pages(self) -> None:
        """Every page renders HTML in normal and embedded mode."""
        _, host = self._mounted()
        for path in host.pages:
            for embed in (False, True):
                page = host.render(path, embed=embed)
                assert isinstance(page, str) and "<" in page, f"{path} (embed={embed}) is not HTML"

    def test_untrusted_data(self) -> None:
        """Cells built to break a page come out escaped: results can come from anywhere."""
        tool, host = self._mounted()
        hostile = [c for s in tool.samples().hostile for row in s.rows for c in row]
        assert hostile, "give a hostile sample (markup, quotes in cells)"
        for path in host.pages:
            for cell in hostile:
                page = host.render(path, query={"q": cell})
                assert html.escape(cell) == cell or cell not in page, (
                    f"{path} writes {cell!r} unescaped"
                )

    def test_projections(self) -> None:
        """What the MCP tool and the TUI action are built from works: arguments, listing, offer."""
        tool = self.make_tool()
        registry = VizRegistry([tool])
        assert [c["name"] for c in registry.capabilities()] == [tool.descriptor.name]
        required = tool.descriptor.parameters.get("required", [])
        assert not required, f"a tool must work with no arguments, but requires {required}"
        sample = tool.samples().shows[0]
        offers = registry.offers(_profile(sample), _request())
        assert offers[tool.descriptor.name].url, "the registry does not offer the positive sample"

    def test_clean_start(self) -> None:
        """Alone, with only the platform minimum, the tool starts and answers one call."""
        tool = self.make_tool()
        sample = tool.samples().shows[0]
        code = (
            f"{_factory_code(tool)}\n"
            "import json\n"
            "from ster.result_profile import profile_of\n"
            "from ster.viz_registry import VizRegistry\n"
            "from ster.viz_tool import ViewRequest\n"
            "registry = VizRegistry([make()])\n"
            f"profile = profile_of({list(sample.columns)!r}, {[list(r) for r in sample.rows]!r}, "
            f"{sample.query_type!r})\n"
            f"offer = registry.offers(profile, ViewRequest('SELECT 1', {PUBLIC_BASE_URL!r}))\n"
            "print(json.dumps([o.url for o in offer.values()]))"
        )
        done = _run_python(code)
        assert done.returncode == 0, f"the tool does not start alone:\n{done.stderr}"
        assert json.loads(done.stdout)[0], "the started tool did not answer the positive sample"
