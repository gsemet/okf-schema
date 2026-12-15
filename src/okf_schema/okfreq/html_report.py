"""Build and write the HTML reports of ``okfreq generate-report``.

They are ``--html-single`` and ``--html-site``.

Both reports are built whole in memory from one model before anything is written, so a bundle
that cannot be read leaves every earlier file as it was. The site writer overwrites its own files,
creates missing folders and never deletes: a file it does not own stays, and nothing links to a
page of a requirement that is gone.
"""

from __future__ import annotations

import os
import tempfile
import time
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from .core import RequirementError
from .html_model import Model, build_model
from .html_pages import build_site_pages, search_script
from .html_single import render_single

_ASSETS = ("viewer.css", "viewer.js")
_REPLACE_TRIES = 5


@dataclass
class HtmlReports:
    """The HTML reports of one run, built and not yet written."""

    single: bytes | None = None
    site: dict[str, bytes] | None = None


def _asset(name: str) -> bytes:
    return (resources.files("okf_schema.okfreq") / "html_assets" / name).read_bytes()


def _site_from_model(model: Model) -> dict[str, bytes]:
    """Return the files of the site by path under its folder: pages, assets, search data."""
    site = build_site_pages(model)
    files = {
        f"{folder}/index.html" if folder else "index.html": text.encode("utf-8")
        for folder, text in site.pages.items()
    }
    for name in _ASSETS:
        files[name] = _asset(name)
    files["search-index.js"] = search_script(model).encode("utf-8")
    if site.needs_mermaid:
        files["mermaid.min.js"] = _asset("mermaid.min.js")
    return files


# @implements_req SwRS-OKFSCHEMA-OKFREQ-016
def build_html_reports(root: Path, *, single: bool, site: bool) -> HtmlReports:
    """Build the requested HTML reports in memory, from one model.

    .. versionadded:: 0.20.0

    Args:
        root:
            Bundle root.
        single:
            Build the one-page report.
        site:
            Build the multi-page site.

    Returns:
        The reports; each is ``None`` when it was not asked for.

    Raises:
        RequirementError:
            If the bundle cannot be read or a scope or an ID is not a plain folder name.
    """
    if not (single or site):
        return HtmlReports()
    model = build_model(root)
    return HtmlReports(
        single=render_single(model).encode("utf-8") if single else None,
        site=_site_from_model(model) if site else None,
    )


def check_targets(single: Path | None, site: Path | None, reports: HtmlReports) -> None:
    """Refuse a FILE that is a folder, a DIR that is a file, or a site file landing on a folder.

    Raises:
        RequirementError:
            Naming the path that cannot be written.
    """
    if single is not None and single.is_dir():
        raise RequirementError(f"--html-single: {single} is a folder, not a file.")
    if site is None:
        return
    if site.exists() and not site.is_dir():
        raise RequirementError(f"--html-site: {site} is a file, not a folder.")
    for name in reports.site or {}:
        target = site / name
        if target.is_dir():
            raise RequirementError(
                f"--html-site: {target} is a folder, but the site needs a file there."
            )
        for parent in target.parents:
            if parent == site:
                break
            if parent.exists() and not parent.is_dir():
                raise RequirementError(
                    f"--html-site: {parent} is a file, but the site needs a folder there."
                )


def write_bytes(path: Path, data: bytes) -> None:
    """Write ``data`` to ``path`` byte for byte, through a temporary file of the same folder.

    Creates the missing parents; retries the final rename when the system refuses it for a moment.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        for attempt in range(_REPLACE_TRIES):
            try:
                os.replace(name, path)
                return
            except PermissionError:
                if attempt == _REPLACE_TRIES - 1:
                    raise
                time.sleep(0.05 * (attempt + 1))
    finally:
        if os.path.exists(name):
            os.unlink(name)


def write_html_reports(reports: HtmlReports, single: Path | None, site: Path | None) -> list[Path]:
    """Write the built reports and return the files to announce.

    They are the single file and the site's home page.

    Raises:
        RequirementError:
            If a file cannot be written; the message names it.
    """
    written: list[Path] = []
    try:
        if single is not None and reports.single is not None:
            write_bytes(single, reports.single)
            written.append(single)
        if site is not None and reports.site is not None:
            for name, data in reports.site.items():
                write_bytes(site / name, data)
            written.append(site / "index.html")
    except OSError as error:
        raise RequirementError(f"Cannot write the HTML report: {error}") from error
    return written


__all__ = [
    "HtmlReports",
    "build_html_reports",
    "check_targets",
    "write_bytes",
    "write_html_reports",
]
