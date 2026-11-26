"""Project file management — .ster/project.json tied to the git root.

A Project records which taxonomy files belong to the current editing session
and stores display preferences (language).  The project file is the only
ster-managed file in the repository; all taxonomy data stays in the .ttl files.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from . import graph_origin

# ──────────────────────────── git helpers ────────────────────────────────────


STER_DIR = ".ster"  # a project's state folder, beside its files
PROJECT_FILE = "project.json"  # what marks a folder as a ster project
_METAMODEL_KEY = "metamodel"  # absent from project.json until the person has answered


def home_of(file: Path) -> Path:
    """The folder a file's project keeps its ``.ster/`` in: the nearest parent that already has a ``project.json``
    there, else the file's own folder. Query traces and the Talk to graph page's history live in that folder, so
    a file in ``data/`` of a project whose ``.ster/`` is one level up still shares it."""
    here = file.resolve().parent
    for folder in (here, *here.parents):
        if (folder / STER_DIR / PROJECT_FILE).is_file():
            return folder
    return here


def session_home(file: Path | None) -> Path:
    """The folder a session keeps its ``.ster/`` in: the file's project; for a SPARQL endpoint a folder of its own
    (``.ster/endpoints/<key>`` under the current folder), so its traces and the agent's history never mix with a
    file's or another endpoint's; else the current folder. One answer for the query traces and the Talk to graph
    page, so the page finds the traces the server writes."""
    if file is not None:
        return home_of(file)
    origin = graph_origin.current()
    if origin is not None:
        return Path.cwd() / STER_DIR / "endpoints" / origin.key
    return Path.cwd()


def _git_root(cwd: Path) -> Path | None:
    """Return the git root for *cwd*, or None if not inside a repository."""
    try:
        r = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=str(cwd),
            capture_output=True,
            text=True,
        )
        if r.returncode == 0:
            return Path(r.stdout.strip())
    except Exception:
        pass
    return None


# ──────────────────────────── Project ────────────────────────────────────────


@dataclass
class Project:
    """Persistent session settings tied to a git repository (or directory)."""

    root: Path  # git root or CWD
    files: list[Path] = field(default_factory=list)  # paths relative to *root*
    lang: str = "en"
    # Whether to offer RDF files one level down. None until the user answers,
    # which is what lets ster ask exactly once.
    include_subfolders: bool | None = None
    # The read-only context last chosen for each editable file, all relative to
    # *root*: ``{"gear.ttl": ["vocab/labels.ttl"]}``. Offered pre-ticked.
    context: dict[str, list[str]] = field(default_factory=dict)
    # Which of those may be edited too, in the same shape: ``{"gear.ttl": ["vocab/labels.ttl"]}``.
    unlocked: dict[str, list[str]] = field(default_factory=dict)
    # The metamodel file the person chose for this project (relative to *root*), which is read first and wins
    # when two files define the same entity. ``metamodel_answered`` tells "chose none" from "never asked",
    # which is what lets ster ask exactly once.
    metamodel: str | None = None
    metamodel_answered: bool = False
    # The files the person locked, so the next launch opens them read-only (relative to *root*).
    locked: list[str] = field(default_factory=list)

    # ── class-level path helpers ──────────────────────────────────────────────

    @staticmethod
    def _ster_dir(cwd: Path) -> Path:
        root = _git_root(cwd) or cwd
        return root / STER_DIR

    @staticmethod
    def _project_file(cwd: Path) -> Path:
        return Project._ster_dir(cwd) / PROJECT_FILE

    # ── persistence ───────────────────────────────────────────────────────────

    @staticmethod
    def load(cwd: Path) -> Project | None:
        """Load the project file for *cwd*, or return None if none exists."""
        p = Project._project_file(cwd)
        if not p.exists():
            return None
        try:
            data = json.loads(p.read_text())
            root = _git_root(cwd) or cwd
            return Project(
                root=root,
                files=[Path(f) for f in data.get("files", [])],
                lang=data.get("lang", "en"),
                include_subfolders=data.get("include_subfolders"),
                context=dict(data.get("context", {})),
                unlocked=dict(data.get("unlocked", {})),
                metamodel=data.get(_METAMODEL_KEY),
                metamodel_answered=_METAMODEL_KEY in data,
                locked=list(data.get("locked", [])),
            )
        except Exception:
            return None

    def save(self) -> None:
        """Write the project file, creating .ster/ if needed."""
        ster_dir = self.root / STER_DIR
        ster_dir.mkdir(parents=True, exist_ok=True)
        p = ster_dir / PROJECT_FILE
        data: dict[str, object] = {
            "files": [str(f) for f in self.files],
            "lang": self.lang,
        }
        if self.include_subfolders is not None:
            data["include_subfolders"] = self.include_subfolders
        if self.context:
            data["context"] = self.context
        if self.unlocked:
            data["unlocked"] = self.unlocked
        if self.metamodel_answered:
            data[_METAMODEL_KEY] = self.metamodel
        if self.locked:
            data["locked"] = self.locked
        p.write_text(json.dumps(data, indent=2))

    # ── file list helpers ─────────────────────────────────────────────────────

    def resolved_files(self) -> list[Path]:
        """Return absolute paths for project files that actually exist on disk."""
        result: list[Path] = []
        for f in self.files:
            abs_f = f if f.is_absolute() else self.root / f
            if abs_f.exists():
                result.append(abs_f)
        return result

    def _relative(self, path: Path) -> Path:
        """*path* relative to root, or absolute when it lies outside it."""
        try:
            return path.resolve().relative_to(self.root.resolve())
        except ValueError:
            return path.resolve()

    def add_file(self, path: Path) -> None:
        """Add *path* to the project (stored relative to root)."""
        rel = self._relative(path)
        if rel not in self.files:
            self.files.append(rel)

    def remove_file(self, path: Path) -> None:
        rel = self._relative(path)
        self.files = [f for f in self.files if f != rel]

    # ── remembered context ────────────────────────────────────────────────────

    def forget_choices(self) -> None:
        """Forget the subfolder answer and every remembered context, so both are asked again."""
        self.include_subfolders = None
        self.context = {}
        self.unlocked = {}
        self.metamodel, self.metamodel_answered, self.locked = None, False, []

    def remember_context(self, editable: Path, chosen: list[Path]) -> None:
        """Record *chosen* as the read-only context last loaded beside *editable*."""
        self.context[str(self._relative(editable))] = [str(self._relative(p)) for p in chosen]

    def remembered_context(self, editable: Path) -> list[Path]:
        """The context last chosen for *editable*, minus files that no longer exist."""
        stored = self.context.get(str(self._relative(editable)), [])
        paths = [self.root / name for name in stored]
        return [path for path in paths if path.exists()]

    def remember_unlocked(self, editable: Path, chosen: list[Path]) -> None:
        """Record which context files may be edited too beside *editable*."""
        self.unlocked[str(self._relative(editable))] = [str(self._relative(p)) for p in chosen]

    def remembered_unlocked(self, editable: Path) -> list[Path]:
        """The context files last unlocked for *editable*, minus files that no longer exist."""
        stored = self.unlocked.get(str(self._relative(editable)), [])
        paths = [self.root / name for name in stored]
        return [path for path in paths if path.exists()]

    def remember_metamodel(self, metamodel: Path | None) -> None:
        """Record the metamodel file chosen for this project, or that there is none."""
        self.metamodel = None if metamodel is None else str(self._relative(metamodel))
        self.metamodel_answered = True

    def remembered_metamodel(self) -> Path | None:
        """The metamodel file chosen for this project, when it still exists."""
        if self.metamodel is None:
            return None
        path = self.root / self.metamodel
        return path if path.exists() else None

    def remember_locked(self, locked: list[Path]) -> None:
        """Record which files are locked, so they open read-only next time."""
        self.locked = [str(self._relative(p)) for p in locked]

    def remembered_locked(self) -> list[Path]:
        """The files locked last time, minus those no longer on disk."""
        paths = [self.root / name for name in self.locked]
        return [path for path in paths if path.exists()]

    def set_lang(self, lang: str) -> None:
        self.lang = lang
        self.save()
