"""scripts/fetch_turtle_lsp.py and hatch_build.py: the program a wheel carries is the pinned one, and only that."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import re
import sys
import tarfile
import types
import zipfile
from pathlib import Path

import pytest

EXECUTABLE = 0o111
ROOT = Path(__file__).resolve().parents[3]


def _load(name: str, path: Path):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fetch = _load("fetch_turtle_lsp", ROOT / "scripts" / "fetch_turtle_lsp.py")
LOCK = json.loads((ROOT / "packaging" / "turtle_lsp.json").read_text(encoding="utf-8"))


def _tar(files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as archive:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return out.getvalue()


def _zip(files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return out.getvalue()


def _lock_for(platform: str, archive: bytes, asset: str) -> dict:
    return {
        "version": "1.2.3",
        "repository": "o/r",
        "platforms": {platform: {"asset": asset, "sha256": hashlib.sha256(archive).hexdigest()}},
    }


def test_the_pinned_platforms_each_name_an_asset_and_a_sha256() -> None:
    assert set(LOCK["platforms"]) == {
        "macosx_11_0_arm64",
        "macosx_10_13_x86_64",
        "manylinux_2_35_x86_64",
        "manylinux_2_35_aarch64",
        "win_amd64",
        "win_arm64",
    }
    for platform, entry in LOCK["platforms"].items():
        assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]), platform
        assert LOCK["version"] in entry["asset"], platform
        assert entry["asset"].endswith(".zip" if platform.startswith("win") else ".tar.gz"), (
            platform
        )


def test_the_program_is_named_for_its_platform() -> None:
    assert fetch.program_name("win_amd64") == "turtle-lsp.exe"
    assert fetch.program_name("win_arm64") == "turtle-lsp.exe"
    assert fetch.program_name("macosx_11_0_arm64") == "turtle-lsp"
    assert fetch.program_name("manylinux_2_35_x86_64") == "turtle-lsp"


def test_the_url_is_the_release_of_the_pinned_version() -> None:
    lock = _lock_for("win_amd64", b"x", "a.zip")
    assert (
        fetch.asset_url(lock, "win_amd64")
        == "https://github.com/o/r/releases/download/v1.2.3/a.zip"
    )


def test_a_digest_is_checked_whatever_the_case() -> None:
    digest = hashlib.sha256(b"abc").hexdigest()
    assert fetch.verified(b"abc", digest)
    assert fetch.verified(b"abc", digest.upper())
    assert not fetch.verified(b"abd", digest)


def test_the_program_is_read_out_of_a_tar_or_a_zip_whatever_the_folder() -> None:
    assert (
        fetch.program_in(
            _tar({"pkg/turtle-lsp": b"BIN", "LICENSE": b"L"}), "turtle-lsp", "a.tar.gz"
        )
        == b"BIN"
    )
    assert (
        fetch.program_in(
            _zip({"turtle-lsp.exe": b"EXE", "LICENSE": b"L"}), "turtle-lsp.exe", "a.zip"
        )
        == b"EXE"
    )
    with pytest.raises(SystemExit, match="holds no file called turtle-lsp"):
        fetch.program_in(_tar({"LICENSE": b"L"}), "turtle-lsp", "a.tar.gz")


def test_a_verified_download_is_written_executable(tmp_path: Path) -> None:
    archive = _tar({"turtle-lsp": b"BIN"})
    lock = _lock_for("macosx_11_0_arm64", archive, "a.tar.gz")
    asked: list[str] = []

    def download(url: str) -> bytes:
        asked.append(url)
        return archive

    out = fetch.fetch("macosx_11_0_arm64", lock, tmp_path / "bin", download)
    assert out == tmp_path / "bin" / "turtle-lsp"
    assert out.read_bytes() == b"BIN"
    assert out.stat().st_mode & EXECUTABLE == EXECUTABLE
    assert asked == ["https://github.com/o/r/releases/download/v1.2.3/a.tar.gz"]


def test_a_download_with_another_digest_is_not_used_regression(tmp_path: Path) -> None:
    # The wheel carries a program that runs on every user's machine: a file that is not the pinned one must stop
    # the build, and leave nothing behind.
    pinned = _tar({"turtle-lsp": b"BIN"})
    lock = _lock_for("macosx_11_0_arm64", pinned, "a.tar.gz")
    with pytest.raises(SystemExit, match="does not have the SHA-256 pinned"):
        fetch.fetch(
            "macosx_11_0_arm64", lock, tmp_path / "bin", lambda _url: _tar({"turtle-lsp": b"EVIL"})
        )
    assert not (tmp_path / "bin").exists()


def test_an_unpinned_platform_is_refused_and_the_known_ones_are_named(tmp_path: Path) -> None:
    lock = _lock_for("win_amd64", b"x", "a.zip")
    with pytest.raises(SystemExit, match="no turtle-lsp is pinned for linux_riscv.*win_amd64"):
        fetch.fetch("linux_riscv", lock, tmp_path, lambda _url: b"")


def test_a_url_that_is_not_https_is_refused(tmp_path: Path) -> None:
    lock = _lock_for("win_amd64", b"x", "a.zip")
    lock["repository"] = "o/r"
    original = fetch.asset_url
    fetch.asset_url = lambda _lock, _platform: "http://example.org/a.zip"
    try:
        with pytest.raises(SystemExit, match="not HTTPS"):
            fetch.fetch("win_amd64", lock, tmp_path, lambda _url: b"")
    finally:
        fetch.asset_url = original


def test_the_wheel_is_tagged_for_a_platform_only_when_it_carries_the_program(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # hatchling is a build requirement, not a dev one: a stand-in gives the hook its base class.
    interface = types.ModuleType("hatchling.builders.hooks.plugin.interface")
    interface.BuildHookInterface = type("BuildHookInterface", (), {})  # type: ignore[attr-defined]
    for name in (
        "hatchling",
        "hatchling.builders",
        "hatchling.builders.hooks",
        "hatchling.builders.hooks.plugin",
    ):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    monkeypatch.setitem(sys.modules, interface.__name__, interface)
    hook = _load("hatch_build", ROOT / "hatch_build.py")
    assert hook.tag_for("macosx_11_0_arm64", True) == "py3-none-macosx_11_0_arm64"
    assert hook.tag_for("macosx_11_0_arm64", False) is None
    assert hook.tag_for(None, True) is None
    assert hook.tag_for("", True) is None


@pytest.mark.parametrize(
    ("system", "machine", "tag"),
    [
        ("Darwin", "arm64", "macosx_11_0_arm64"),
        ("Darwin", "x86_64", "macosx_10_13_x86_64"),
        ("Linux", "x86_64", "manylinux_2_35_x86_64"),
        ("Linux", "aarch64", "manylinux_2_35_aarch64"),
        ("Linux", "arm64", "manylinux_2_35_aarch64"),
        ("Windows", "AMD64", "win_amd64"),
        ("Windows", "ARM64", "win_arm64"),
    ],
)
def test_the_platform_of_a_machine_is_a_pinned_wheel_tag(
    system: str, machine: str, tag: str
) -> None:
    assert fetch.platform_here(system, machine) == tag
    assert tag in LOCK["platforms"]


def test_a_platform_with_no_pinned_program_stops_and_says_which() -> None:
    with pytest.raises(SystemExit, match="FreeBSD riscv64"):
        fetch.platform_here("FreeBSD", "riscv64")
