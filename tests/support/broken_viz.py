"""One broken viz tool per conformance check: each shows the check can fail."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from ster.result_profile import ResultProfile
from ster.viz_tool import (
    PageHost,
    Sample,
    ToolSamples,
    ViewDescriptor,
    ViewOffer,
    ViewRequest,
)
from tests.support.fake_viz import EscapingTool, FakeTool

ROWS = (("a",),)
HOSTILE = '<script>alert("x")</script>'


class BadSchema(EscapingTool):
    """discovery: the parameters are not a JSON Schema."""

    def __init__(self) -> None:
        super().__init__("bad-schema")
        self.descriptor = ViewDescriptor(
            "bad-schema", "table", "Bad", parameters={"type": "object", "properties": {"x": 3}}
        )


class WrongName(EscapingTool):
    """discovery: the descriptor is not named as its entry point."""

    def __init__(self) -> None:
        super().__init__("other-name")


class IgnoresBaseUrl(EscapingTool):
    """offer: the link is built on localhost, not on the public base URL."""

    def offer(self, profile: ResultProfile, request: ViewRequest) -> ViewOffer:
        return ViewOffer.link("http://localhost:8000/views/x", profile.row_count or 1)


class NeverRefuses(EscapingTool):
    """offer: no reason when there is nothing to draw."""

    def offer(self, profile: ResultProfile, request: ViewRequest) -> ViewOffer:
        return ViewOffer.link(f"{request.base_url}/views/x", 0)


class PhonesHome(EscapingTool):
    """offer: it opens a network connection to decide."""

    def offer(self, profile: ResultProfile, request: ViewRequest) -> ViewOffer:
        import socket  # noqa: PLC0415

        # A closed port on this machine: no traffic leaves it, and the answer never depends on the network being up
        # (a real address failed a second check, test_clean_start, whenever the network blinked). The guard that
        # forbids connections raises AssertionError, which is not an OSError, so it still reaches the test.
        try:
            socket.create_connection(("127.0.0.1", 9), timeout=1)
        except OSError:
            pass
        return super().offer(profile, request)


class TwoRoutes(EscapingTool):
    """mount: the same route declared twice."""

    def mount(self, host: PageHost) -> None:
        host.page("/", lambda request: "<p>a</p>")
        host.page("/", lambda request: "<p>b</p>")


class MissingAssets(EscapingTool):
    """mount: the asset directory does not exist."""

    def mount(self, host: PageHost) -> None:
        host.page("/", lambda request: "<p>x</p>")
        host.assets(Path("/no/such/directory"))


class LoadsFromCdn(EscapingTool):
    """mount: an asset loads a script from a CDN."""

    def mount(self, host: PageHost) -> None:
        folder = Path(tempfile.mkdtemp())
        (folder / "index.html").write_text('<script src="https://cdn.example.org/lib.js"></script>')
        host.page("/", lambda request: "<p>x</p>")
        host.assets(folder)


class NotHtml(EscapingTool):
    """pages: a page that is not HTML."""

    def mount(self, host: PageHost) -> None:
        host.page("/", lambda request: "just text")


class Unescaped(FakeTool):
    """untrusted data: it writes the query into the page as it is."""

    def mount(self, host: PageHost) -> None:
        host.page("/", lambda request: f"<p>{request.query.get('q', '')}</p>")

    def samples(self) -> ToolSamples:
        base = super().samples()
        return ToolSamples(
            base.shows, base.does_not_show, (Sample("hostile", ("x",), ((HOSTILE,),)),)
        )


class NoHostileSample(FakeTool):
    """untrusted data: it gives no hostile sample to test with."""


class NeedsArguments(EscapingTool):
    """projections: it cannot be called with no arguments."""

    def __init__(self) -> None:
        super().__init__("needs-args")
        self.descriptor = ViewDescriptor(
            "needs-args",
            "table",
            "Needs",
            parameters={
                "type": "object",
                "properties": {"a": {"type": "string"}},
                "required": ["a"],
            },
        )


class FailsAlone(EscapingTool):
    """clean start: it only works inside a pytest process."""

    def __init__(self) -> None:
        if "pytest" not in sys.modules:
            raise RuntimeError("needs pytest, which a clean install does not have")
        super().__init__("fails-alone")
