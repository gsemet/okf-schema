"""Helpers for the tests of scopes in ``config.yml`` and of the markers found in them."""

from __future__ import annotations

import re
from pathlib import Path

from okf_schema.okfreq.core import project_path
from tests.test_okfreq_acceptance_paths import (
    STRS_1,
    STRS_2,
    SWRS_1,
    SWRS_2,
    _new,
    _set_fields,
    make_project,
)

SWRS_3 = "SwRS-default-003"
# Five requirements: ``alpha`` and ``beta`` are described below, ``gamma`` is configured but not
# described. A scope no requirement has (``delta``) is for the tests that need one.
SCOPES_BY_REQUIREMENT = {
    STRS_1: "alpha",
    SWRS_1: "alpha",
    STRS_2: "beta",
    SWRS_2: "gamma",
    SWRS_3: "beta",
}
DESCRIBED = """scopes:
  beta:
    title: Beta *area*
    description: The **second** area, see `source_dirs` and [docs](https://example.org/beta).
    source_dirs: [src]
    test_dirs: [tests]
  alpha:
    title: Alpha
    description: The first area.
    apart: true
    source_dirs: [src]
    test_dirs: [tests]
  gamma:
    source_dirs: [src]
    test_dirs: [tests]
"""
BARE = """scopes:
  alpha: {source_dirs: [src], test_dirs: [tests]}
  beta: {source_dirs: [src], test_dirs: [tests]}
  gamma: {source_dirs: [src], test_dirs: [tests]}
"""


def write_markers(root: Path, *identifiers: str) -> None:
    """Give each requirement an implementation and a test marker in the default scope."""
    project = project_path(root)
    for folder, keyword in (("src", "@implements_req"), ("tests", "@tests_req")):
        (project / folder).mkdir(exist_ok=True)
        lines = "".join(f"# {keyword} {identifier}\n" for identifier in identifiers)
        (project / folder / "marked.py").write_text(lines, encoding="utf-8")


def write_scopes(root: Path, scopes_yaml: str) -> None:
    """Replace the ``scopes`` block of a bundle's ``config.yml`` (the last block of the file)."""
    config = root / "config.yml"
    text = config.read_text(encoding="utf-8")
    config.write_text(re.sub(r"(?ms)^scopes:.*\Z", scopes_yaml, text), encoding="utf-8")


def scoped_bundle(
    tmp_path: Path, scopes_yaml: str = DESCRIBED, assign: dict[str, str] | None = None
) -> Path:
    """Return a bundle whose four requirements sit in the scopes of ``assign``."""
    root = make_project(tmp_path)
    _new(root, "SwRS", "Third", [STRS_2])
    write_scopes(root, scopes_yaml)
    for identifier, scope in (SCOPES_BY_REQUIREMENT if assign is None else assign).items():
        _set_fields(next(root.rglob(f"{identifier}.md")), scope=scope)
    return root
