"""Catch before the push what SonarQube rejects and ruff cannot see (diff-aware, like the ratchets).

Only lines this change added or modified are judged, as Sonar judges new code. Each check is a trap that
a real pull request fell into; see craft-gate's CRAFTSMANSHIP.md, "SonarQube - what it rejects that the
other gates do not". When Sonar raises a new kind of finding and it is fixed, add its check here (or a
ruff rule in pyproject.toml when ruff has one) so it never comes back.

    uv run python scripts/check_sonar_parity.py --base origin/main
"""

from __future__ import annotations

import ast
import io
import re
import sys
import tokenize
from collections.abc import Iterator
from pathlib import Path

from gitdiff import base_ref_parser, changed_lines, git

ROOTS = ("ster", "scripts", "tests", "agent-app")

# S7632: the reason after a code is part of the syntax Sonar parses; it belongs after a second '#'.
_SUPPRESSION_REASON = re.compile(
    r"#\s*noqa:\s*[A-Z]+\d+(?:\s*,\s*[A-Z]+\d+)*(?:\s+[-\u2013\u2014(]|\s*:)\s*\S"
)
# S5852: adjacent whitespace runs split only by one optional token backtrack polynomially (a possessive
# quantifier, \s*+, is the fix and is not matched here).
_ADJACENT_RUNS = re.compile(r"\\s[*+](?![+])(?:[=:/-]\?|[A-Za-z]\?|\[[^\]]+\]\?)\\s[*+]")
# S5869: a repeated range under IGNORECASE.
_INLINE_IGNORECASE = re.compile(r"\(\?i\)")
_FLAG_NAMES = {"I", "IGNORECASE"}
_CASE_RANGE = re.compile(r"\[A-Za-z")

# S5713: an exception listed beside its base is redundant. Builtins are resolved; the rest is named here.
_BASE_OF = {"URLError": "OSError", "HTTPError": "URLError", "JSONDecodeError": "ValueError"}


def comment_findings(comment: str) -> list[str]:
    """What is wrong with one source *comment*."""
    if _SUPPRESSION_REASON.search(comment):
        return ["the reason of a noqa goes after a second '#', not after a dash (S7632)"]
    return []


def pattern_findings(text: str) -> list[str]:
    """What is wrong with the text of one string literal that is, or builds, a regular expression."""
    found = []
    if _ADJACENT_RUNS.search(text):
        found.append(
            "adjacent whitespace runs can backtrack; make the quantifiers possessive (S5852)"
        )
    if _INLINE_IGNORECASE.search(text) and _CASE_RANGE.search(text):
        found.append("a repeated upper/lower-case range under the inline ignore-case flag (S5869)")
    return found


def token_findings(source: str, touched: set[int]) -> list[tuple[int, str]]:
    """``(line, message)`` for the comments and string literals that overlap a *touched* line.

    Tokens, not raw lines: a sample of a bad comment inside a test's string is not a bad comment.
    """
    found: list[tuple[int, str]] = []
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, IndentationError):
        return found
    for token in tokens:
        if token.type not in (tokenize.COMMENT, tokenize.STRING):
            continue
        if not touched & set(range(token.start[0], token.end[0] + 1)):
            continue
        check = comment_findings if token.type == tokenize.COMMENT else pattern_findings
        found.extend((token.start[0], m) for m in check(token.string))
    return found


def _name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    return node.attr if isinstance(node, ast.Attribute) else None


def _bases(name: str) -> set[str]:
    """Every base *name* is known to derive from, builtins resolved and the table above followed."""
    found: set[str] = set()
    while name in _BASE_OF:
        name = _BASE_OF[name]
        found.add(name)
    builtin = getattr(__builtins__, name, None) if isinstance(__builtins__, type(sys)) else None
    builtin = builtin or (__builtins__.get(name) if isinstance(__builtins__, dict) else None)
    if isinstance(builtin, type):
        found.update(b.__name__ for b in builtin.__mro__[1:] if b is not object)
    return found


def redundant_exceptions(tree: ast.AST) -> Iterator[tuple[int, str]]:
    """``(line, message)`` for each ``except (A, B)`` where B already derives from A."""
    for node in ast.walk(tree):
        if not (isinstance(node, ast.ExceptHandler) and isinstance(node.type, ast.Tuple)):
            continue
        names = [n for n in (_name(e) for e in node.type.elts) if n]
        for name in names:
            covering = _bases(name) & set(names)
            if covering:
                yield node.lineno, f"{name} is already caught by {sorted(covering)[0]} (S5713)"


def _ignores_case(call: ast.Call) -> bool:
    flags = [*call.args[1:], *(k.value for k in call.keywords if k.arg == "flags")]
    return any(
        _name(n) in _FLAG_NAMES
        for f in flags
        for n in ast.walk(f)
        if isinstance(n, ast.Name | ast.Attribute)
    )


def repeated_ranges(tree: ast.AST) -> Iterator[tuple[int, int, str]]:
    """``(first line, last line, message)`` for a regex call with [A-Za-z] and the IGNORECASE flag."""
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and node.args and _ignores_case(node)):
            continue
        pattern = node.args[0]
        if (
            isinstance(pattern, ast.Constant)
            and isinstance(pattern.value, str)
            and _CASE_RANGE.search(pattern.value)
        ):
            end = node.end_lineno or node.lineno
            yield node.lineno, end, "a repeated range under IGNORECASE (S5869)"


def findings_for(path: str, source: str, touched: set[int]) -> list[str]:
    """Every finding on the *touched* lines of one file, as ``path:line: message``."""
    out = [f"{path}:{n}: {m}" for n, m in token_findings(source, touched)]
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return out
    out.extend(f"{path}:{n}: {m}" for n, m in redundant_exceptions(tree) if n in touched)
    out.extend(
        f"{path}:{a}: {m}" for a, b, m in repeated_ranges(tree) if touched & set(range(a, b + 1))
    )
    return out


def main(argv: list[str] | None = None) -> int:
    args = base_ref_parser(__doc__).parse_args(argv)
    root = Path.cwd()
    names = git(["diff", "--name-only", "--diff-filter=AM", args.base, "--", *ROOTS], cwd=root)
    problems = []
    for rel in (n for n in names.splitlines() if n.endswith(".py")):
        touched = changed_lines(args.base, root, rel)
        problems += findings_for(rel, (root / rel).read_text(encoding="utf-8"), touched)
    for problem in problems:
        print(f"✗ {problem}")
    if problems:
        print("\nSonarQube would reject these on the PR. See CRAFTSMANSHIP.md, 'SonarQube'.")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
