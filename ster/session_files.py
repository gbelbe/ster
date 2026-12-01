"""Which files a session holds and what each may do: a value any front-end can read, change and remember.

A session has a first file (always editable), and other files read beside it. Each of those is
**editable** or **read-only**. The terminal editor, the HTTP API and a script all change the files the same
way, through :class:`SessionFiles`: every change returns a new value and touches no file, and
:func:`remember` / :func:`recalled` keep the choice in the folder's ster project so the same files open the
same way next time.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final

from .edit_target import FileFacts
from .project import Project, _git_root
from .rdf_files import rdf_files_under

if TYPE_CHECKING:
    from .model import Taxonomy

# The kinds of entity a new thing can be, and where the model keeps each.
_KINDS: Final = (
    ("class", "owl_classes"),
    ("property", "owl_properties"),
    ("concept", "concepts"),
    ("scheme", "schemes"),
    ("individual", "owl_individuals"),
)


class Role(StrEnum):
    """What a file in the session may do."""

    EDITABLE = "editable"
    READ_ONLY = "read-only"


class SessionFilesError(ValueError):
    """A change to the session's files that cannot be made, with the reason."""


@dataclass(frozen=True)
class SessionFiles:
    """The open files: the file read first (always editable), the files beside it, and which of those may be edited."""

    first: Path
    context: tuple[Path, ...] = ()
    unlocked: tuple[Path, ...] = ()  # the context files that may be edited; a subset of *context*

    @property
    def paths(self) -> tuple[Path, ...]:
        """Every open file, the one read first first."""
        return (self.first, *self.context)

    def role_of(self, path: Path) -> Role:
        """The role of *path*; a file that is not open is an error."""
        if path == self.first:
            return Role.EDITABLE
        if path not in self.context:
            raise SessionFilesError(f"{path.name} is not open in this session")
        return Role.EDITABLE if path in self.unlocked else Role.READ_ONLY

    def rows(self) -> tuple[tuple[Path, Role], ...]:
        """Each open file with its role, in the order the front-ends list them."""
        return tuple((path, self.role_of(path)) for path in self.paths)

    def unlock(self, path: Path) -> SessionFiles:
        """*path* may be edited too."""
        self._beside_the_first(path)
        if path in self.unlocked:
            return self
        unlocked = tuple(p for p in self.context if p in {*self.unlocked, path})
        return SessionFiles(self.first, self.context, unlocked)

    def lock(self, path: Path) -> SessionFiles:
        """*path* is read-only again."""
        self._beside_the_first(path)
        unlocked = tuple(p for p in self.unlocked if p != path)
        return SessionFiles(self.first, self.context, unlocked)

    def _beside_the_first(self, path: Path) -> None:
        if path == self.first:
            raise SessionFilesError(
                f"{path.name} is always editable: entities that belong to no other file are saved in it"
            )
        self.role_of(path)


def remember(files: SessionFiles, folder: Path | None = None) -> None:
    """Keep the choice beside the first file, and which files are locked; a folder that cannot be written is left
    as it was. The project is the one of *folder* when it is given (a folder opened as a whole), else of the first
    file.

    A folder that was never a project does not become one for an empty choice.
    """
    home = folder or files.first.parent
    project = Project.load(home)
    if project is None:
        if not files.context:
            return
        project = Project(root=_git_root(home) or home)
    project.remember_session(files.first, list(files.context))
    project.remember_locked([path for path in files.context if path not in files.unlocked])
    try:
        project.save()
    except OSError:
        pass  # remembering is a convenience: a read-only folder must not stop ster


def recalled(first: Path) -> SessionFiles:
    """The files last chosen beside *first*, minus those no longer on disk."""
    project = Project.load(first.parent)
    if project is None:
        return SessionFiles(first)
    context = tuple(project.remembered_beside(first))
    locked = {path.resolve() for path in project.remembered_locked()}
    unlocked = tuple(path for path in context if path.resolve() not in locked)
    return SessionFiles(first, context, unlocked)


def kind_of(taxonomy: Taxonomy, uri: str) -> str:
    """``class``, ``property``, ``concept``, ``scheme`` or ``individual``; empty for a URI the model does not hold."""
    return next((kind for kind, attr in _KINDS if uri in getattr(taxonomy, attr)), "")


def namespace_of(uri: str) -> str:
    """The part of *uri* shared by the things defined beside it: up to the ``#``, else up to the last ``/``."""
    cut = uri.rfind("#") if "#" in uri else uri.rfind("/")
    return uri[: cut + 1]


def file_facts(taxonomy: Taxonomy, files: SessionFiles, new: str = "") -> list[FileFacts]:
    """What :func:`ster.edit_target.choose_target` needs to know about each open file, read from *taxonomy*.

    A file's namespaces and its count of each kind come from the entities it defines: those a context file
    defines (``context_file_of``), and the rest for the first file. The entity *new* that is being placed is
    left out: it is in the model already, and counting it would tip the file it has not reached yet.
    """
    counts: dict[Path, Counter[str]] = {path: Counter() for path in files.paths}
    namespaces: dict[Path, set[str]] = {path: set() for path in files.paths}
    for kind, attr in _KINDS:
        for uri in (u for u in getattr(taxonomy, attr) if u != new):
            owner = taxonomy.context_file_of(uri) or files.first
            if owner in counts:
                counts[owner][kind] += 1
                namespaces[owner].add(namespace_of(uri))
    return [
        FileFacts(
            path,
            writable=role is not Role.READ_ONLY,
            namespaces=tuple(sorted(namespaces[path])),
            counts=dict(counts[path]),
        )
        for path, role in files.rows()
    ]


def opening(
    first: Path, context: Sequence[Path] = (), unlock: Sequence[Path] | None = None
) -> SessionFiles:
    """The files a session starts with, and which of the *context* files may be edited.

    The one rule every entry point shares: the *unlock* it was given decides, and with none given what was
    last unlocked beside *first* does. A file is editable only if it is also in *context*.
    """
    chosen = recalled(first).unlocked if unlock is None else tuple(unlock)
    wanted = {path.resolve() for path in chosen}
    return SessionFiles(
        first, tuple(context), tuple(path for path in context if path.resolve() in wanted)
    )


def opening_folder(
    folder: Path,
    *,
    metamodel: Path | None = None,
    locked: Sequence[Path] = (),
) -> SessionFiles | None:
    """The files a session opens on *folder*: every RDF file under it, all editable except those *locked*.

    The *metamodel* file, when it is one of them, is read first and the rest follow by name; with none, the first
    by name is read first. That file is always editable. None when the folder holds no RDF file.
    """
    found = rdf_files_under(folder)
    return opening_files(found, metamodel=metamodel, locked=locked) if found else None


def opening_files(
    found: Sequence[Path], *, metamodel: Path | None = None, locked: Sequence[Path] = ()
) -> SessionFiles:
    """*found*, which holds at least one file, as one session: the *metamodel* (or the first) read first, the
    rest beside it, all editable except those *locked*."""
    first = metamodel if metamodel is not None and metamodel in found else found[0]
    context = tuple(path for path in found if path != first)
    locked_here = {path.resolve() for path in locked}
    return SessionFiles(
        first, context, tuple(path for path in context if path.resolve() not in locked_here)
    )


def opening_remembered_folder(folder: Path) -> SessionFiles | None:
    """What ``ster show``/``ster serve`` open on *folder*: :func:`opening_folder` with the project's own answers.

    The metamodel file the project chose is read first and the files it locked open read-only. No question is
    asked here: a project that never answered has none, and the first file by name is read first.
    """
    project = Project.load(folder)
    if project is None:
        return opening_folder(folder)
    return opening_folder(
        folder, metamodel=project.remembered_metamodel(), locked=project.remembered_locked()
    )


def opening_these(files: Sequence[Path]) -> SessionFiles | None:
    """The session the home menu's actions run on, from the files it lists; None when it lists none.

    One file is opened as it was last time (the context chosen beside it); several are one graph, as a folder
    is, with the project's metamodel read first and its locked files read-only.
    """
    if not files:
        return None
    if len(files) == 1:
        return recalled(files[0])
    project = Project.load(files[0].parent)
    if project is None:
        return opening_files(files)
    return opening_files(
        files, metamodel=project.remembered_metamodel(), locked=project.remembered_locked()
    )
