"""ster.viz_kit.testing: the suite passes a good tool and fails a broken one, check by check."""

from __future__ import annotations

import importlib
import socket
import time
from unittest.mock import MagicMock

import pytest

from ster.viz_kit.testing import _EXTERNAL, VizToolConformance, schema_problems
from tests.support import broken_viz as broken
from tests.support.broken_viz_model import LoadsTheModel
from tests.support.fake_viz import EscapingTool
from tests.support.viz_conformance import CHECKS, DISCOVERY, MOUNT, OFFER, UNTRUSTED

SCAN_BUDGET_S = 2.0
OBJECT = "object"
PROPERTIES = "properties"
STRING = "string"


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def no_real_network(monkeypatch):
    """A tool that phones home does it in every check that offers, not only the one that blocks the network.

    Reaching a real host there fails on the name lookup when the machine is offline and waits on a stranger when
    it is not, so each test gets a connection that opens and does nothing. The offer check blocks it itself.
    """
    monkeypatch.setattr(socket, "create_connection", MagicMock())


def suite_for(tool_class, name="fake"):
    class Suite(VizToolConformance):
        tool = name

        def make_tool(self):
            return tool_class()

    return Suite()


class TestAGoodToolPassesEveryCheck(VizToolConformance):
    """The suite as an author writes it, here over a fake."""

    tool = "fake"

    def make_tool(self):
        return EscapingTool()


# (broken tool, the one check it must fail, what the failure says)
BROKEN = [
    (broken.BadSchema, DISCOVERY, "bad-schema", "no valid JSON type"),
    (broken.WrongName, DISCOVERY, "wrong-name", "named 'other-name'"),
    (LoadsTheModel, "test_isolation", "loads-model", "ster.model"),
    (broken.IgnoresBaseUrl, OFFER, "fake", "ignores the public base URL"),
    (broken.NeverRefuses, OFFER, "fake", "expected a reason"),
    (broken.PhonesHome, OFFER, "fake", "network connection"),
    (broken.TwoRoutes, MOUNT, "fake", "declared twice"),
    (broken.MissingAssets, MOUNT, "fake", "does not exist"),
    (broken.LoadsFromCdn, MOUNT, "fake", "external address"),
    (broken.NotHtml, "test_pages", "fake", "is not HTML"),
    (broken.Unescaped, UNTRUSTED, "fake", "unescaped"),
    (broken.NoHostileSample, UNTRUSTED, "fake", "hostile sample"),
    (broken.NeedsArguments, "test_projections", "needs-args", "no arguments"),
    (broken.FailsAlone, "test_clean_start", "fails-alone", "does not start alone"),
]


@pytest.mark.parametrize(("tool_class", "check", "name", "message"), BROKEN)
def test_a_broken_tool_fails_its_check_with_a_message_that_says_why(
    tool_class, check, name, message
):
    with pytest.raises(AssertionError, match=message):
        getattr(suite_for(tool_class, name), check)()


@pytest.mark.parametrize(("tool_class", "check", "name", "message"), BROKEN)
def test_a_broken_tool_fails_only_the_check_it_was_built_to_break(tool_class, check, name, message):
    suite, failed = suite_for(tool_class, name), set()
    for each in CHECKS:
        try:
            getattr(suite, each)()
        except AssertionError:
            failed.add(each)
    assert failed == {check}


def test_there_is_a_broken_tool_for_every_check():
    assert {check for _, check, _, _ in BROKEN} == set(CHECKS)


def test_the_suite_has_exactly_the_eight_checks():
    names = [n for n in dir(VizToolConformance) if n.startswith("test_")]
    assert sorted(names) == sorted(CHECKS)


def test_a_suite_with_no_tool_name_and_no_loader_says_what_to_set():
    with pytest.raises(AssertionError, match="set `tool"):
        VizToolConformance().make_tool()


def test_a_suite_naming_an_entry_point_that_is_not_installed_says_so():
    class Suite(VizToolConformance):
        tool = "nothing-installed-here"

    with pytest.raises(AssertionError, match="no entry point 'nothing-installed-here'"):
        Suite().make_tool()


@pytest.mark.parametrize(
    "schema",
    [
        {"type": OBJECT},
        {"type": OBJECT, PROPERTIES: {"a": {"type": STRING}, "b": {"enum": [1, 2]}}},
        {"type": OBJECT, PROPERTIES: {"a": {"type": [STRING, "null"]}}, "required": ["a"]},
    ],
)
def test_a_real_parameter_schema_has_no_problem(schema):
    assert schema_problems(schema) == []


@pytest.mark.parametrize(
    ("schema", "problem"),
    [
        ("text", "'object'"),
        ({"type": "array"}, "'object'"),
        ({"type": OBJECT, PROPERTIES: []}, "object of schemas"),
        ({"type": OBJECT, PROPERTIES: {"a": {"type": "strng"}}}, "'a' has no valid"),
        ({"type": OBJECT, PROPERTIES: {"a": {}}}, "'a' has no valid"),
        ({"type": OBJECT, PROPERTIES: {"a": {"type": STRING}}, "required": ["b"]}, "'b'"),
    ],
)
def test_a_bad_parameter_schema_is_described(schema, problem):
    (found,) = schema_problems(schema)
    assert problem in found


def test_a_tool_is_loaded_from_its_entry_point(tmp_path, monkeypatch):
    info = tmp_path / "ster_fake_viz-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: ster-fake-viz\nVersion: 1.0\n")
    (info / "entry_points.txt").write_text(
        "[ster.viz_tools]\nfake = tests.support.fake_viz:FakeTool\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    importlib.invalidate_caches()

    class Suite(VizToolConformance):
        tool = "fake"

    assert Suite().make_tool().descriptor.name == "fake"


@pytest.mark.parametrize(
    "text",
    [
        '<script src="https://cdn.example/x.js">',
        "<link href = '//cdn.example/x.css'>",
        "background: url( http://cdn.example/a.png )",
        "src =  //cdn.example/x.js",
        "SRC=HTTPS://CDN.EXAMPLE/X.JS",
    ],
)
def test_an_address_outside_the_page_is_found(text):
    assert _EXTERNAL.search(text)


@pytest.mark.parametrize(
    "text",
    ['<script src="app.js">', "<a href='/local/page'>", "url(data:image/png;base64,AAAA)", "src ="],
)
def test_a_local_address_is_not_found(text):
    assert _EXTERNAL.search(text) is None


def test_a_long_run_of_spaces_is_scanned_in_linear_time_regression():
    # Root cause (SonarQube S5852): three adjacent \s* runs could be split many ways, so a long run of spaces
    # that never reached "//" backtracked polynomially. A page a tool serves is not trusted to be short.
    started = time.perf_counter()
    for text in ("src" + " " * 50_000 + "x", "href=" + " " * 50_000 + "'" + " " * 50_000 + "x"):
        assert _EXTERNAL.search(text) is None
    assert time.perf_counter() - started < SCAN_BUDGET_S
