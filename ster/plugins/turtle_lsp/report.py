"""A ``turtle-lsp check --format json`` report as the plain issue dicts ster shows."""

from __future__ import annotations

from collections.abc import Callable

from ster.source_lines import SourceLines

ERROR, WARNING, INFO = "error", "warning", "info"
_SEVERITY, _CHECK_ID = "severity", "check_id"

#: turtle-lsp has four severities; ster shows three. A hint is the mildest finding, so it is shown as information.
SEVERITY = {ERROR: ERROR, WARNING: WARNING, INFO: INFO, "hint": INFO}

#: What turtle-lsp reports as a warning that ster has always treated as an error: the Problems worklist offers a fix
#: for each, and saving with one is refused. They are mistakes in how the ontology is modelled, not style.
BLOCKING = frozenset(
    {"skos-label-overlap", "multiple-labels", "skos-broader-cycle", "incompatible-entity-types"}
)

Issue = dict[str, str]


def issues_of(report: dict, lines_of: Callable[[str], SourceLines | None]) -> list[Issue]:
    """Every finding of *report* as ``{"severity", "check_id", "message", "subject"}``.

    *lines_of* gives the statement lines of a file (by the path the report names), so a finding at a line is
    filed under the subject whose statement it is in; a finding with no such subject has an empty one.
    """
    issues: list[Issue] = []
    for file in report.get("files", []):
        lines = lines_of(file.get("path", ""))
        for finding in file.get("diagnostics", []):
            line = finding.get("range", {}).get("start", {}).get("line")
            subject = (lines.subject_at(line) if lines and isinstance(line, int) else None) or ""
            code = finding.get("code", "")
            issue = {
                _SEVERITY: ERROR
                if code in BLOCKING
                else SEVERITY.get(finding.get(_SEVERITY, ""), INFO),
                _CHECK_ID: code,
                "message": finding.get("message", ""),
                "subject": subject,
            }
            if (
                issue not in issues
            ):  # turtle-lsp marks each offending statement, ster lists the finding once
                issues.append(issue)
    return issues


def counts_of(issues: list[Issue]) -> dict[str, int]:
    """How many of *issues* there are of each severity ster shows."""
    counts = {ERROR: 0, WARNING: 0, INFO: 0}
    for issue in issues:
        counts[issue[_SEVERITY]] += 1
    return counts


def filtered(issues: list[Issue], select: list[str], ignore: list[str]) -> list[Issue]:
    """The issues the person asked to see: those whose code is in *select* (all when it is empty) and not in *ignore*.

    A code matches an entry when it is equal to it, or starts with it followed by ``-`` (``skos`` for every ``skos-…``).
    """

    def named(code: str, entries: list[str]) -> bool:
        return any(code == entry or code.startswith(f"{entry}-") for entry in entries)

    return [
        issue
        for issue in issues
        if not named(issue[_CHECK_ID], ignore) and (not select or named(issue[_CHECK_ID], select))
    ]
