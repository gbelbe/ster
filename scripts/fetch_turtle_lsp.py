#!/usr/bin/env python3
"""Put the pinned turtle-lsp program for one wheel platform into ``ster/_bin/``, ready to be packed in the wheel.

    python3 scripts/fetch_turtle_lsp.py --platform macosx_11_0_arm64

The release asset is downloaded from the repository named in ``packaging/turtle_lsp.json`` and is used only when its
SHA-256 is the one recorded there: a file that differs is deleted and the script fails. Nothing else is trusted
(not the release page, not a ``SHA256SUMS`` file fetched from the same place).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import platform
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "packaging" / "turtle_lsp.json"
TARGET = ROOT / "ster" / "_bin"
_TIMEOUT_S = 120


def program_name(platform: str) -> str:
    """The file name of the program on *platform*: ``turtle-lsp.exe`` on Windows, else ``turtle-lsp``."""
    return "turtle-lsp.exe" if platform.startswith("win") else "turtle-lsp"


_HERE = {
    ("darwin", "arm64"): "macosx_11_0_arm64",
    ("darwin", "x86_64"): "macosx_10_13_x86_64",
    ("linux", "x86_64"): "manylinux_2_35_x86_64",
    ("linux", "aarch64"): "manylinux_2_35_aarch64",
    ("linux", "arm64"): "manylinux_2_35_aarch64",
    ("windows", "amd64"): "win_amd64",
    ("windows", "arm64"): "win_arm64",
}


def platform_here(system: str, machine: str) -> str:
    """The wheel platform tag of a machine, from ``platform.system()`` and ``platform.machine()``; SystemExit when unknown."""
    try:
        return _HERE[(system.lower(), machine.lower())]
    except KeyError:
        raise SystemExit(f"no turtle-lsp is pinned for {system} {machine}") from None


def asset_url(lock: dict, platform: str) -> str:
    """Where the pinned asset of *platform* is."""
    version, repository = lock["version"], lock["repository"]
    asset = lock["platforms"][platform]["asset"]
    return f"https://github.com/{repository}/releases/download/v{version}/{asset}"


def verified(data: bytes, expected: str) -> bool:
    """Whether *data* has the SHA-256 *expected*."""
    return hashlib.sha256(data).hexdigest() == expected.lower()


def program_in(archive: bytes, name: str, asset: str) -> bytes:
    """The bytes of the file called *name* in the tar.gz or zip *archive* (*asset* says which it is)."""
    if asset.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
            for entry in zipped.namelist():
                if Path(entry).name == name:
                    return zipped.read(entry)
    else:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tarred:
            for member in tarred.getmembers():
                if member.isfile() and Path(member.name).name == name:
                    extracted = tarred.extractfile(member)
                    if extracted is not None:
                        return extracted.read()
    raise SystemExit(f"{asset} holds no file called {name}")


def fetch(platform: str, lock: dict, target: Path, download=None) -> Path:  # type: ignore[no-untyped-def]  # noqa: ANN001
    """Download, check and unpack the program of *platform* into *target*; the path it was written to.

    *download* is how a URL is read (a test gives its own); by default it is read over HTTPS.
    """
    if platform not in lock["platforms"]:
        known = ", ".join(sorted(lock["platforms"]))
        raise SystemExit(f"no turtle-lsp is pinned for {platform}; the platforms are: {known}")
    entry = lock["platforms"][platform]
    url = asset_url(lock, platform)
    if not url.startswith("https://"):
        raise SystemExit(f"refusing to fetch {url}: not HTTPS")
    read = download or _download
    archive = read(url)
    if not verified(archive, entry["sha256"]):
        raise SystemExit(
            f"{entry['asset']} does not have the SHA-256 pinned in {LOCK.name}: not used"
        )
    name = program_name(platform)
    program = program_in(archive, name, entry["asset"])
    target.mkdir(parents=True, exist_ok=True)
    out = target / name
    out.write_bytes(program)
    out.chmod(0o755)
    return out


def _download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=_TIMEOUT_S) as response:  # noqa: S310  # https only, checked by the caller
        return response.read()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--platform", help="a wheel platform tag from packaging/turtle_lsp.json")
    which.add_argument("--here", action="store_true", help="the platform of this machine")
    args = parser.parse_args(argv)
    platform_tag = args.platform or platform_here(platform.system(), platform.machine())
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    written = fetch(platform_tag, lock, TARGET)
    print(f"turtle-lsp {lock['version']} for {platform_tag}: {written}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
