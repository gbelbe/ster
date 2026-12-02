"""Notice that a file was changed by someone else: what each watched file held when last looked at.

A file is compared by its size and modification time first, which costs one ``stat``; only when those moved is
the content read and compared, so a file that was touched but not changed is not reported, and a large file that
did not move costs nothing to watch.
"""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Iterable
from pathlib import Path

_Stamp = tuple[
    int, int, str
]  # (modification time in ns, size, digest of the content); size -1 when missing
_MISSING: _Stamp = (0, -1, "")


def _stamp_of(path: Path, known: _Stamp | None = None) -> _Stamp:
    """The stamp of *path* now, reading the content only when its size or time differ from *known*."""
    try:
        info = path.stat()
    except OSError:
        return _MISSING
    if known is not None and known[:2] == (info.st_mtime_ns, info.st_size):
        return known
    try:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return _MISSING
    return (info.st_mtime_ns, info.st_size, digest)


class FileStamps:
    """The files being watched and what they held when :meth:`accept` last ran (or at the start)."""

    def __init__(self, paths: Iterable[Path]) -> None:
        self._lock = threading.Lock()
        self._known: dict[Path, _Stamp] = {Path(p): _stamp_of(Path(p)) for p in paths}

    def changed(self) -> list[Path]:
        """The files whose content is not what was last accepted, in the order they were given."""
        with self._lock:
            found = []
            for path, known in self._known.items():
                now = _stamp_of(path, known)
                if now[2] != known[2]:
                    found.append(path)
                else:
                    self._known[path] = now  # touched but not changed: remember the new time
            return found

    def accept(self) -> None:
        """Take what the files hold now as the state that is known: ster wrote it, or has read it."""
        with self._lock:
            self._known = {path: _stamp_of(path) for path in self._known}
