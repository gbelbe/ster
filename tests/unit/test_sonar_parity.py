"""scripts/check_sonar_parity.py: each trap SonarQube caught on a real PR is caught here first.

The bad samples are assembled from pieces (HASH, RUN): written out whole they would be the very findings
the check looks for in this file.
"""

from __future__ import annotations

import ast

import pytest

from scripts.check_sonar_parity import (
    comment_findings,
    findings_for,
    pattern_findings,
    redundant_exceptions,
    repeated_ranges,
)

HASH = "#"
DASH = "—"
RUN = "\\s*"
PLUS_RUN = "\\s+"
NOQA = f"{HASH} noqa:"
INLINE_FLAG = "(?" + "i)"
REASON_SYNTAX = "the reason of a noqa goes after a second '#', not after a dash (S7632)"


@pytest.mark.parametrize(
    "comment",
    [
        f"{NOQA} BLE001 - a missing server must not fail",
        f"{NOQA} F401 {DASH} availability probe",
        f"{NOQA} PLR0913, ARG001 - reason",
        f"{NOQA} S105: a test double",
    ],
)
def test_a_reason_after_a_dash_is_found(comment):
    assert comment_findings(comment) == [REASON_SYNTAX]


@pytest.mark.parametrize(
    "comment",
    [
        f"{NOQA} BLE001  {HASH} a missing server must not fail",
        f"{NOQA} F401",
        f"{HASH} NOSONAR - an RDF namespace IRI",
        f"{HASH} noqa",
    ],
)
def test_a_well_formed_suppression_is_left_alone(comment):
    assert not comment_findings(comment)


@pytest.mark.parametrize(
    "pattern",
    [
        f"src{RUN}=?{RUN}x",
        f"a{RUN}[\"']?{RUN}b",
        f"{PLUS_RUN}:?{PLUS_RUN}x",
    ],
)
def test_adjacent_whitespace_runs_are_found(pattern):
    assert any("S5852" in m for m in pattern_findings(pattern))


def test_possessive_runs_are_not_flagged():
    assert not pattern_findings(f"src{RUN}+=?+{RUN}+x")


def test_a_repeated_range_under_the_inline_flag_is_found():
    assert any("S5869" in m for m in pattern_findings(INLINE_FLAG + "[A-Za-z]+"))


def _ranges(source):
    return [message for _, _, message in repeated_ranges(ast.parse(source))]


def test_a_repeated_range_under_the_ignorecase_flag_is_found():
    assert _ranges('re.compile("[A-Za-z]+", re.I)') == ["a repeated range under IGNORECASE (S5869)"]
    assert _ranges('re.compile("[A-Za-z]+", flags=re.IGNORECASE)')


def test_a_range_without_the_flag_is_left_alone():
    assert not _ranges('re.compile("[A-Za-z]+")')
    assert not _ranges('re.compile("[a-z]+", re.I)')


@pytest.mark.parametrize(
    "handler, redundant, base",
    [
        ("(OSError, URLError)", "URLError", "OSError"),
        ("(HTTPError, OSError)", "HTTPError", "OSError"),
        ("(FileNotFoundError, OSError)", "FileNotFoundError", "OSError"),
        ("(urllib.error.URLError, OSError)", "URLError", "OSError"),
        ("(ValueError, json.JSONDecodeError)", "JSONDecodeError", "ValueError"),
    ],
)
def test_an_exception_beside_its_base_is_found(handler, redundant, base):
    tree = ast.parse(f"try:\n    pass\nexcept {handler}:\n    pass\n")
    assert [m for _, m in redundant_exceptions(tree)] == [
        f"{redundant} is already caught by {base} (S5713)"
    ]


def test_unrelated_exceptions_are_left_alone():
    tree = ast.parse("try:\n    pass\nexcept (OSError, ValueError):\n    pass\n")
    assert not list(redundant_exceptions(tree))


def test_only_touched_lines_are_judged():
    source = f"a = 1  {NOQA} F401 - old\nb = 2  {NOQA} F401 - new\n"
    assert findings_for("m.py", source, {2}) == [f"m.py:2: {REASON_SYNTAX}"]
    assert findings_for("m.py", source, set()) == []


def test_a_bad_comment_inside_a_string_is_not_a_bad_comment():
    source = f'SAMPLE = "x  {NOQA} F401 - not a comment"\n'
    assert findings_for("m.py", source, {1}) == []


def test_a_file_that_does_not_parse_is_not_a_crash():
    assert findings_for("m.py", "x = (\n", {1}) == []
