"""A package ster can run without: whether it is there, what to say when it is not, and the command that fixes it."""

from __future__ import annotations

import importlib.util
import sys
from types import SimpleNamespace

import pytest

from ster import dependencies
from ster.dependencies import Dependency, MissingDependency, first_missing, require_all

RECEIPT = '[tool]\nrequirements = [\n    { name = "ster", editable = "/src/ster" },\n    { name = "rdfdiff" },\n]\n'
PLAIN_RECEIPT = '[tool]\nrequirements = [\n    { name = "ster" },\n]\n'
EXTRAS_RECEIPT = '[tool]\nrequirements = [\n    { name = "ster", extras = ["all"], editable = "/src/ster" },\n]\n'
DIFF = Dependency("semanticdiff", "rdfdiff>=0.1.1", "rdfdiff")
LINT = Dependency("semanticlint", "semanticlint>=0.2", "semanticlint")
PLAIN = Dependency("truststore", "truststore>=0.9")
ABSENT = Dependency("no_such_module_for_ster_tests", "no-such-package>=1.0")


@pytest.fixture
def uv_tool(tmp_path, monkeypatch):
    """An environment that ``uv tool install`` made: its prefix holds a receipt."""

    def make(receipt: str | None = RECEIPT):
        monkeypatch.setattr(sys, "prefix", str(tmp_path))
        if receipt is not None:
            (tmp_path / "uv-receipt.toml").write_text(receipt, encoding="utf-8")
        return tmp_path

    return make


# ── the command that fixes it ─────────────────────────────────────────────────


def test_an_ordinary_environment_is_told_to_pip_install_the_extra_or_the_package(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    assert dependencies.is_uv_tool_env() is False
    assert DIFF.install_command() == "pip install 'ster[rdfdiff]'"
    assert LINT.install_command() == "pip install 'ster[semanticlint]'"
    assert PLAIN.install_command() == "pip install truststore"


def test_a_uv_tool_environment_is_told_to_reinstall_the_tool_keeping_what_it_has(uv_tool):
    uv_tool()
    assert dependencies.is_uv_tool_env() is True
    assert LINT.install_command() == (
        "uv tool install --force --editable /src/ster --with rdfdiff --with semanticlint"
    )


def test_a_package_already_in_the_tool_is_not_listed_twice(uv_tool):
    uv_tool()
    assert DIFF.install_command().count("--with rdfdiff") == 1


def test_the_extras_the_tool_was_installed_with_are_kept(uv_tool):
    uv_tool(EXTRAS_RECEIPT)
    assert PLAIN.install_command() == (
        "uv tool install --force --editable '/src/ster[all]' --with truststore"
    )


def test_a_tool_installed_from_the_index_names_ster_not_a_path(uv_tool):
    uv_tool(PLAIN_RECEIPT)
    assert DIFF.install_command() == "uv tool install --force ster --with rdfdiff"


def test_a_tool_whose_receipt_cannot_be_read_still_gets_a_command(uv_tool):
    uv_tool("this is = not toml [")
    assert DIFF.install_command() == "uv tool install --force ster --with rdfdiff"


def test_the_package_name_has_no_version_extra_or_marker():
    assert Dependency("m", "rdfdiff>=0.1.1").package == "rdfdiff"
    assert Dependency("m", "pkg[extra]==2; python_version>'3'").package == "pkg"
    assert Dependency("m", "plain").package == "plain"


# ── whether it is there, and what is said when it is not ──────────────────────


def test_a_package_that_imports_is_installed():
    assert Dependency("json", "json").is_installed() is True


def test_an_absent_package_is_not_installed():
    assert ABSENT.is_installed() is False


def test_a_package_that_is_found_but_cannot_be_imported_counts_as_missing(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", lambda _name, *a: object())

    def broken(_name):
        raise RuntimeError("half-installed")

    monkeypatch.setattr(importlib, "import_module", broken)
    assert ABSENT.is_installed() is False


def test_the_message_says_what_needs_it_what_is_missing_and_the_command(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    assert ABSENT.missing_message("The graph server") == (
        "The graph server needs the no-such-package package, which is not installed. "
        "Run: pip install no-such-package"
    )


def test_require_raises_a_catchable_import_error_carrying_the_message():
    with pytest.raises(MissingDependency) as caught:
        ABSENT.require("Reading this endpoint")
    assert isinstance(caught.value, ImportError)
    assert "Reading this endpoint needs the" in str(caught.value)
    assert "Run: " in str(caught.value)


def test_require_is_silent_when_the_package_is_there():
    Dependency("json", "json").require("anything")


def test_the_first_missing_package_is_found_in_order():
    there = Dependency("json", "json")
    assert first_missing(there, ABSENT, PLAIN) is ABSENT
    assert first_missing(there) is None
    assert first_missing() is None


def test_require_all_names_the_first_one_missing():
    there = Dependency("json", "json")
    with pytest.raises(MissingDependency) as caught:
        require_all("The graph server", there, ABSENT)
    assert "no-such-package" in str(caught.value)
    require_all("The graph server", there)


# ── installing ────────────────────────────────────────────────────────────────


class _Run:
    def __init__(self, code=0):
        self.commands: list[list[str]] = []
        self.code = code

    def __call__(self, command, **_kw):
        self.commands.append(command)
        return SimpleNamespace(returncode=self.code, stdout="out ", stderr="err")


def _no_pip(monkeypatch, has_pip: bool, uv: str | None):
    real = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda name, *a: (
            object() if name == "pip" and has_pip else (None if name == "pip" else real(name, *a))
        ),
    )
    monkeypatch.setattr(dependencies.shutil, "which", lambda _name: uv)


def test_pip_is_used_when_this_interpreter_has_it(monkeypatch):
    run = _Run()
    monkeypatch.setattr(dependencies.subprocess, "run", run)
    _no_pip(monkeypatch, has_pip=True, uv="/bin/uv")
    assert dependencies.install("rdfdiff>=0.1.1") == (True, "out err")
    assert run.commands == [[sys.executable, "-m", "pip", "install", "rdfdiff>=0.1.1"]]


def test_uv_pip_is_used_where_there_is_no_pip(monkeypatch):
    run = _Run()
    monkeypatch.setattr(dependencies.subprocess, "run", run)
    _no_pip(monkeypatch, has_pip=False, uv="/bin/uv")
    ok, _out = dependencies.install("rdfdiff>=0.1.1")
    assert ok is True
    assert run.commands == [
        ["/bin/uv", "pip", "install", "--python", sys.executable, "rdfdiff>=0.1.1"]
    ]


def test_with_neither_the_result_says_so_instead_of_failing_unseen(monkeypatch):
    run = _Run()
    monkeypatch.setattr(dependencies.subprocess, "run", run)
    _no_pip(monkeypatch, has_pip=False, uv=None)
    ok, out = dependencies.install("rdfdiff>=0.1.1")
    assert ok is False
    assert "neither pip nor uv" in out
    assert run.commands == []


def test_a_failed_install_reports_failure_with_its_output(monkeypatch):
    monkeypatch.setattr(dependencies.subprocess, "run", _Run(code=1))
    _no_pip(monkeypatch, has_pip=True, uv=None)
    assert dependencies.install("x") == (False, "out err")


@pytest.mark.parametrize("module", ["semanticdiff", "semanticlint"])
def test_each_plugins_installer_goes_through_the_shared_one(monkeypatch, module):
    seen: list[str] = []
    monkeypatch.setattr(
        "ster.dependencies.install", lambda requirement: seen.append(requirement) or (True, "")
    )
    deps = __import__(f"ster.plugins.{module}.deps", fromlist=["install"])
    assert deps.install("pkg>=1") == (True, "")
    assert seen == ["pkg>=1"]


# ── the graph server says what is missing ─────────────────────────────────────


def test_a_graph_server_that_cannot_import_names_the_missing_package(monkeypatch, tmp_path):
    from ster.cli import _serve

    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    monkeypatch.setattr(_serve, "_GRAPH_SERVER", (ABSENT,))
    message = _serve._graph_server_problem(ImportError("boom"))
    assert "The graph server needs the no-such-package package" in message
    assert "Run: pip install no-such-package" in message


def test_a_graph_server_that_imports_badly_for_another_reason_says_to_reinstall(monkeypatch):
    from ster.cli import _serve

    monkeypatch.setattr(_serve, "_GRAPH_SERVER", (Dependency("json", "json"),))
    assert "reinstall ster" in _serve._graph_server_problem(ImportError("boom"))
