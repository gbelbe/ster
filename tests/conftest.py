"""What every test needs, whatever brick it is in: nothing of the user's machine is read or written.

Three autouse fixtures, and nothing that imports ster at module level. The ones that patch ster by name
(the terminal, the viewer server, the update check, ...) are in ``tests/tangled/conftest.py``, for the
tests that are not yet in a brick; a brick takes only what it asks for.
"""

from __future__ import annotations

import shutil
import sys
import uuid
from pathlib import Path

import pytest

import tests


@pytest.fixture(scope="session")
def _scratch_root(tmp_path_factory) -> Path:
    """One folder for the whole run, in which each test makes its own cache folders.

    ``tmp_path_factory.mktemp`` numbers its folders by listing every folder already made, so two calls
    per test made a run quadratic: in one process, at 8,000 tests, that listing was a fifth of the time.
    """
    return tmp_path_factory.mktemp("ster-scratch")


def _scratch_dir(root: Path) -> Path:
    folder = root / uuid.uuid4().hex
    folder.mkdir()
    return folder


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _isolate_analysis_cache(_scratch_root, monkeypatch):
    """Redirect the on-disk analysis cache to a per-test tmp dir and disable binary cache.

    Without this, tests read/write the developer's real
    ~/.cache/ster/analysis_cache.json: every viewer-save test re-serialised the
    real home cache, causing both disk I/O noise and potential cross-pollination.
    Isolating it keeps the suite fast and side-effect-free.
    See tests/taxonomy_store/test_analysis_cache_isolation.py.
    """
    monkeypatch.setenv("STER_NO_CACHE", "1")
    cache = _scratch_dir(_scratch_root) / "analysis_cache.json"
    monkeypatch.setattr("ster.analysis_cache._cache_path", lambda: cache)
    # Also isolate the binary cache directory
    bin_cache_dir = _scratch_dir(_scratch_root)
    monkeypatch.setattr("ster.store._cache._bin_cache_dir", lambda: bin_cache_dir)
    # ...and the remembered warm-up durations, which a warm-up of any file with a path writes
    monkeypatch.setattr("ster.warmup._DURATIONS_FILE", bin_cache_dir / "warmup_durations.json")


class _StubLibraryReply:
    """What the CDN answers a fetch of a vendored library with: a small script, instantly."""

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def read(self) -> bytes:
        return b"/* vendored library stub */"


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _no_real_cdn_fetch(monkeypatch):
    """A page that inlines its vendored libraries must not go to the network to do it.

    Rendering a graph or treemap page downloads eight libraries on a cache miss, and the suite's cache
    starts empty: eight TLS handshakes (about two seconds) in every such test, and a suite that depends on
    the CDN. Only the vendored-library fetch is replaced, not ``urllib.request`` itself, so the tests that
    talk to a local fake server keep their real client.
    """
    import urllib.parse  # noqa: PLC0415
    from types import SimpleNamespace  # noqa: PLC0415

    from ster.viz_vowl import _js_assets  # noqa: PLC0415

    stub = SimpleNamespace(
        request=SimpleNamespace(urlopen=lambda *_a, **_k: _StubLibraryReply()), parse=urllib.parse
    )
    monkeypatch.setattr(_js_assets, "urllib", stub)


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _forbid_real_config_writes(monkeypatch):
    """Fail loudly if a test reaches the developer's real ~/.config/ster.

    ``tests/__init__.py`` moves every path ster reads (``ster/paths.py``), but a module that
    spells ~/.config/ster itself would not follow. A module that adds a new
    config file, or an autouse fixture that writes one before the redirect is
    in place, silently starts using the real thing — and then the suite passes
    or fails depending on whose machine it runs on, which is the worst kind of
    test failure to chase because it does not reproduce.

    Reads are left alone: a missing real file is the same as a default, and
    some code legitimately probes for one. Writes are the problem, so writes
    are what this catches.
    """
    import builtins

    real_open = builtins.open
    real_home = Path.home() / ".config" / "ster"

    def guarded_open(file, mode="r", *args, **kwargs):
        if any(flag in str(mode) for flag in ("w", "a", "x", "+")):
            try:
                target = Path(file).resolve()
            except (TypeError, ValueError, OSError):
                target = None
            if target is not None and real_home.resolve() in target.parents:
                raise AssertionError(
                    f"test wrote to the real user config: {target}\n"
                    "Ask ster.paths for the folder (see ster/paths.py) "
                    "rather than letting the suite depend on this machine."
                )
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded_open)

    original_write_text = Path.write_text

    def guarded_write_text(self, *args, **kwargs):
        if real_home.resolve() in self.resolve().parents:
            raise AssertionError(f"test wrote to the real user config: {self}")
        return original_write_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", guarded_write_text)


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _fresh_user_files(monkeypatch):
    """Start every test with empty ster settings and caches.

    They live in the run's own home (``tests/__init__.py``), so a test that reads or writes a preference,
    the plugin config, the git settings or an endpoint's credentials never touches the developer's real
    ~/.config/ster. Without this the suite read, and wrote, that folder: it polluted it and made tests
    order-dependent (the annotation picker's options come from ``load_metadata_props()``, so a leaked
    catalog changed what predicates were offered).

    No ster module is imported or patched here: the paths are decided in ``ster.paths``. The one piece of
    process-wide state is cleared if its module is loaded; a test that never imported it needs nothing.
    """
    for folder in (tests.SANDBOX_CONFIG, tests.SANDBOX_CACHE):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(
            parents=True, exist_ok=True
        )  # a straggling writer may have recreated it already
    graph_origin = sys.modules.get("ster.graph_origin")
    if graph_origin is not None:
        # no test may inherit another's endpoint (undone by monkeypatch after each test)
        monkeypatch.setattr(graph_origin, "_current", None)
