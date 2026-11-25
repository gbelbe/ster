"""``packaging/dotnet_config.py``: the files that let a downloaded Windows build load its own DLLs."""

from __future__ import annotations

import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path
from types import ModuleType

import pytest

SOURCE = Path(__file__).parents[2] / "packaging" / "dotnet_config.py"


def _load() -> ModuleType:
    # By path: a folder named "packaging" would otherwise be taken for the PyPI package of that name.
    spec = importlib.util.spec_from_file_location("dotnet_config", SOURCE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def dotnet_config() -> ModuleType:
    return _load()


def test_the_config_lets_dotnet_load_dlls_that_carry_the_downloaded_mark_regression(
    dotnet_config,
) -> None:
    # Root cause: an unzipped download keeps its "from the internet" mark, and .NET Framework then refuses
    # pythonnet's Python.Runtime.dll, so the window never opened. This setting makes it load them.
    root = ET.fromstring(dotnet_config.CONFIG_XML)  # noqa: S314  # our own constant, not untrusted input
    setting = root.find("runtime/loadFromRemoteSources")
    assert root.tag == "configuration"
    assert setting is not None
    assert setting.attrib == {"enabled": "true"}


def test_a_config_is_written_beside_each_executable_named_for_it(dotnet_config, tmp_path) -> None:
    written = dotnet_config.write_runtime_configs(tmp_path, ["ster", "ster-console"])

    assert written == [tmp_path / "ster.exe.config", tmp_path / "ster-console.exe.config"]
    for path in written:
        assert path.read_text(encoding="utf-8") == dotnet_config.CONFIG_XML


def test_no_executable_means_no_file(dotnet_config, tmp_path) -> None:
    assert dotnet_config.write_runtime_configs(tmp_path, []) == []
    assert list(tmp_path.iterdir()) == []


def test_a_config_already_there_is_replaced(dotnet_config, tmp_path) -> None:
    (tmp_path / "ster.exe.config").write_text("stale", encoding="utf-8")

    dotnet_config.write_runtime_configs(tmp_path, ["ster"])

    assert (tmp_path / "ster.exe.config").read_text(encoding="utf-8") == dotnet_config.CONFIG_XML


SPEC = Path(__file__).parents[2] / "packaging" / "ster-desktop.spec"
PYPROJECT = Path(__file__).parents[2] / "pyproject.toml"


def test_the_desktop_build_collects_the_semantic_diff_engine_regression() -> None:
    # Root cause: semanticdiff is loaded by the history screen only when asked for, which PyInstaller cannot see.
    assert (
        '"semanticdiff"'
        in SPEC.read_text(encoding="utf-8").split("PACKAGES =", 1)[1].splitlines()[0]
    )


def test_the_semantic_diff_engine_is_not_an_optional_extra_regression() -> None:
    # Root cause: rdfdiff lived in the `rdfdiff` extra, which the desktop build never installed.
    import tomllib  # noqa: PLC0415

    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]

    assert any(spec.startswith("rdfdiff") for spec in project["dependencies"])
    assert "rdfdiff" not in project["optional-dependencies"]
