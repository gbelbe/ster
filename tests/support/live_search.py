"""Helpers shared by the tests of live search (moved out of test_live_search.py, which other tests imported as a library)."""

from __future__ import annotations

import re

from tests.support.fake_endpoint import layered
from tests.support.live_vocabulary import ANIMAL, KEEPER, NS, _table, _zoo

LION, KEEPER_ANN = f"{NS}data/lion", f"{NS}data/ann"


INSTANCES = [(LION, ANIMAL, "Leo the Lion"), (KEEPER_ANN, KEEPER, "Ann the Lionheart")]


def _world(
    instances=INSTANCES, *, instance_failure: bool = False, type_failure: bool = False, **zoo
):
    """An endpoint declaring Animal and Keeper, holding *instances* as (uri, type, label)."""

    def types_of(query: str):
        if type_failure:
            return 500, "text/plain", b"cannot unfold types"
        asked = re.findall(r"<([^>]+)>", query.split("VALUES ?s", 1)[1])
        return _table(["s", "t"], [[uri, kind] for uri, kind, _ in instances if uri in asked])

    def by_label(query: str):
        if "VALUES ?s" in query:
            return types_of(query)
        if "CONTAINS(LCASE(STR(?l))" not in query:
            return None
        if instance_failure:
            return 500, "text/plain", b"cannot unfold"
        needle = re.search(r'"((?:[^"\\]|\\.)*)"\)\)', query).group(1)
        wanted = re.search(r"\?s a <([^>]+)>", query)
        rows = [
            [uri, label]
            for uri, kind, label in instances
            if needle in label.lower() and (wanted is None or wanted.group(1) == kind)
        ]
        return _table(["s", "l"], rows)

    return layered(by_label, _zoo(types=[ANIMAL, KEEPER], classes=[ANIMAL, KEEPER], **zoo))
