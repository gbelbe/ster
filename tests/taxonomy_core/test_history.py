"""The bounds of the history: how many steps it keeps, and how it names them."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from ster.core.history import (
    DEFAULT_DEPTH,
    LARGE_DEPTH,
    LARGE_MODEL,
    History,
    Step,
    depth_for,
    files_touched,
    label_for,
)
from ster.model import Taxonomy

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests


@dataclass
class OwlSetLabel:  # a command by name only: the label is made from the name
    pass


def _step(name: str) -> Step:
    return Step(Taxonomy(), name)


def test_the_history_keeps_only_the_most_recent_steps() -> None:
    history = History()
    for index in range(5):
        history.record(_step(f"step {index}"), depth=3)

    assert history.labels() == (["step 4", "step 3", "step 2"], [])


def test_a_new_step_ends_the_redo_line() -> None:
    history = History()
    history.record(_step("one"), depth=3)
    history.moved_back(Taxonomy())
    assert history.next_redo() is not None

    history.record(_step("two"), depth=3)

    assert history.next_redo() is None


def test_moving_back_and_forward_moves_the_step_between_the_sides_with_the_model_it_replaced() -> (
    None
):
    history = History()
    before, current = Taxonomy(), Taxonomy()
    history.record(Step(before, "edit", ("u:x",), {"b": "a"}), depth=3)

    undone = history.moved_back(current)
    redo = history.next_redo()

    assert undone.model is before
    assert redo is not None and redo.model is current
    assert redo.renames == {"a": "b"}
    assert (redo.label, redo.affected) == ("edit", ("u:x",))  # what it was about is kept
    assert history.next_undo() is None

    history.moved_forward(before)
    again = history.next_undo()
    assert again is not None and again.model is before and again.renames == {"b": "a"}
    assert history.next_redo() is None


def test_an_empty_history_has_nothing_to_undo_or_redo() -> None:
    history = History()

    assert (history.next_undo(), history.next_redo(), history.labels()) == (None, None, ([], []))


def test_clearing_forgets_both_sides() -> None:
    history = History()
    history.record(_step("one"), depth=3)
    history.record(_step("two"), depth=3)
    history.moved_back(Taxonomy())

    history.clear()

    assert history.labels() == ([], [])


def test_a_large_model_keeps_fewer_steps() -> None:
    small, large = Taxonomy(), Taxonomy()
    for index in range(LARGE_MODEL + 1):
        large.owl_classes[f"https://e.org/c{index}"] = object()  # type: ignore[assignment]

    assert (depth_for(small), depth_for(large)) == (DEFAULT_DEPTH, LARGE_DEPTH)


def test_a_model_at_the_limit_is_not_yet_large() -> None:
    model = Taxonomy()
    for index in range(LARGE_MODEL):
        model.owl_classes[f"https://e.org/c{index}"] = object()  # type: ignore[assignment]

    assert depth_for(model) == DEFAULT_DEPTH


@pytest.mark.parametrize(
    ("affected", "label"),
    [
        (("https://e.org/o#Dog",), "owl set label Dog"),
        (("https://e.org/o/Cat",), "owl set label Cat"),
        ((), "owl set label"),
    ],
)
def test_a_step_is_named_after_the_command_and_the_first_entity(
    affected: tuple[str, ...], label: str
) -> None:
    assert label_for(OwlSetLabel(), affected) == label


def test_the_files_touched_are_the_context_files_that_define_the_uris_before_or_after() -> None:
    main, parts, places = Path("/p/gear.ttl"), Path("/p/parts.ttl"), Path("/p/places.ttl")
    current, restored = Taxonomy(), Taxonomy()
    current.context_source["u:a"] = parts
    restored.context_source["u:b"] = places
    current.context_source["u:c"] = main  # the main file is never "another" file

    touched = files_touched(current, restored, ("u:a", "u:b", "u:c", "u:d"), main)

    assert touched == frozenset({parts, places})
