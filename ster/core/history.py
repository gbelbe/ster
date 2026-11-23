"""What can be undone and redone: a bounded stack of the models edits replaced.

Every command swaps a fresh copy of the model in as the authority (see ``TaxonomyService.execute``), so the
model it replaced is already in hand: keeping it costs memory, not a copy. Undo puts such a model back and
keeps the one it replaced for redo; a new edit ends the redo line. Nothing here touches a file or a screen.

The stacks are bounded by count, and by size: a large model keeps fewer steps than a small one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from ..model import Taxonomy

DEFAULT_DEPTH: Final = 50  # steps kept for an ordinary model
LARGE_MODEL: Final = 20_000  # entities above which a model is "large"
LARGE_DEPTH: Final = 10  # steps kept for a large one
_KINDS: Final = ("owl_classes", "owl_properties", "owl_individuals", "concepts", "schemes")


@dataclass(frozen=True)
class Step:
    """One change that can be undone, or redone: the model to put back, and what putting it back moves."""

    model: Taxonomy
    label: str
    affected: tuple[str, ...] = ()
    renames: dict[str, str] = field(
        default_factory=dict
    )  # old URI -> new URI, when restoring this model

    def reversed_for(self, replaced: Taxonomy) -> Step:
        """The step that undoes this one: it puts *replaced* back, and renames the other way."""
        renames = {new: old for old, new in self.renames.items()}
        return Step(replaced, self.label, self.affected, renames)


def depth_for(taxonomy: Taxonomy) -> int:
    """How many steps to keep for *taxonomy*: fewer when it is large."""
    size = sum(len(getattr(taxonomy, attr)) for attr in _KINDS)
    return LARGE_DEPTH if size > LARGE_MODEL else DEFAULT_DEPTH


def files_touched(
    current: Taxonomy, restored: Taxonomy, uris: tuple[str, ...], main: Path
) -> frozenset[Path]:
    """The context files *uris* are defined in, in the model being replaced or the one put back."""
    owners = {m.context_source.get(uri) for m in (current, restored) for uri in uris}
    return frozenset(path for path in owners if path is not None and path != main)


def label_for(command: object, affected: tuple[str, ...]) -> str:
    """A short name for a change: the command's name in words, and the first entity it touched."""
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", type(command).__name__).lower()
    name = affected[0].rsplit("#", 1)[-1].rsplit("/", 1)[-1] if affected else ""
    return f"{words} {name}".strip()


class History:
    """The undo and redo stacks of one file's session."""

    def __init__(self) -> None:
        self._undo: list[Step] = []
        self._redo: list[Step] = []

    def record(self, step: Step, depth: int) -> None:
        """A new change: it can be undone, and what had been undone can no longer be redone."""
        self._undo.append(step)
        del self._undo[:-depth]
        self._redo.clear()

    def labels(self) -> tuple[list[str], list[str]]:
        """What undo would undo next-first, and what redo would redo next-first."""
        return [s.label for s in reversed(self._undo)], [s.label for s in reversed(self._redo)]

    def next_undo(self) -> Step | None:
        return self._undo[-1] if self._undo else None

    def next_redo(self) -> Step | None:
        return self._redo[-1] if self._redo else None

    def moved_back(self, replaced: Taxonomy) -> Step:
        """The last change was undone: it moves to the redo side, holding the model it undid."""
        step = self._undo.pop()
        self._redo.append(step.reversed_for(replaced))
        return step

    def moved_forward(self, replaced: Taxonomy) -> Step:
        """The last undone change was redone: it moves back to the undo side."""
        step = self._redo.pop()
        self._undo.append(step.reversed_for(replaced))
        return step

    def clear(self) -> None:
        """Forget everything: the file changed under the session, or another file took its place."""
        self._undo.clear()
        self._redo.clear()
