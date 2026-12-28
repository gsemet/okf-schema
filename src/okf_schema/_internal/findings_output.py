"""Print the findings of a validation report, grouped by file.

One printer serves ``okf-schema validate``, ``validate-md``, ``lint`` and the
``okfkb`` commands, so that every command shows the same findings in the same
form: the file, then one line per error, warning and info with its code.
"""

from __future__ import annotations

from collections.abc import Callable

import click

from okf_schema._internal.models import Finding, Report


def echo_unreadable(findings: list[Finding]) -> None:
    """Print the ``E1`` findings of unreadable files on the error stream, grouped by file.

    For the commands that do not validate: their output on standard output keeps
    its form.

    .. versionadded:: 0.23.0

    Args:
        findings:
            Findings of the files that cannot be read; nothing is printed for none.

    Examples:
        >>> echo_unreadable([])
    """
    echo_findings(Report(errors=list(findings)), header=lambda text: click.echo(text, err=True))


def echo_findings(
    report: Report,
    *,
    header: Callable[[str], None] = click.echo,
    unnamed: str = "<bundle>",
) -> None:
    """Print every finding of *report*, grouped by file and sorted by path.

    Errors go to the error stream as ``ERROR``, warnings as ``WARNING`` and
    infos as ``INFO``; each file name goes through *header*.

    Args:
        report:
            The report to print.
        header:
            Prints the file name line (with its leading blank line).
        unnamed:
            Name of the group of findings that have no file.

    Examples:
        >>> from okf_schema._internal.models import Report
        >>> report = Report()
        >>> report.add_warning("W1", "Missing recommended field 'title'.", None)
        >>> echo_findings(report, header=lambda text: None)
    """
    by_file: dict[str, dict[str, list[str]]] = {}
    for kind, findings in (
        ("errors", report.errors),
        ("warnings", report.warnings),
        ("infos", report.infos),
    ):
        for finding in findings:
            name = str(finding.path) if finding.path else unnamed
            group = by_file.setdefault(name, {"errors": [], "warnings": [], "infos": []})
            group[kind].append(f"[{finding.code}] {finding.message}")

    for name in sorted(by_file):
        header(f"\n{name}")
        for message in by_file[name]["errors"]:
            click.echo(f"  ERROR   {message}", err=True)
        for message in by_file[name]["warnings"]:
            click.echo(f"  WARNING {message}", err=True)
        for message in by_file[name]["infos"]:
            click.echo(f"  INFO    {message}", err=True)
