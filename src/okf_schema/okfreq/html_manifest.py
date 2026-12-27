"""The manifest of ``okfreq generate-report --html-chunks``: what each page body is.

The manifest is ``manifest.json`` beside the bodies. It names every page, its body file, its
scope and breadcrumb, the figures (overall and of each scope), the files and known limits of each
requirement and the generation date, so that another site can embed the bodies without reading
them. It holds no body, no snippet, no owner e-mail and no absolute path.

The figures are those of the report's home page: they come from the same :class:`Stats`.
:func:`manifest_schema` describes the file as a JSON Schema, like ``report_schema()`` does for
the JSON report. Both are covered by ``format_version``.
"""

from __future__ import annotations

from typing import Any

from .html_common import area_dir, description_html
from .html_model import Area, Model, ScopeStats, Stats
from .html_pages import Page, known_limit

MANIFEST_FORMAT = "okfreq-report-manifest"
MANIFEST_VERSION = 1
MANIFEST_NAME = "manifest.json"


def percent_value(part: int, whole: int) -> float | None:
    """Return ``part`` of ``whole`` as a percentage rounded to two decimals, or ``None``.

    .. versionadded:: 0.20.0

    ``None`` stands for a whole of zero, where the home page says ``n/a``. The pages show one
    decimal; the manifest keeps two, so that a host can write the figure its own way.

    Args:
        part:
            The counted share.
        whole:
            The number it is counted against.

    Returns:
        The percentage, or ``None`` when ``whole`` is zero.

    Examples:
        >>> percent_value(1, 3)
        33.33
        >>> percent_value(0, 0) is None
        True
    """
    return None if whole == 0 else round(part / whole * 100, 2)


def body_path(directory: str) -> str:
    """Return the body file of the page in ``directory``, relative to the manifest."""
    return f"{directory}/index.html" if directory else "index.html"


def _figures_of(model: Model, stats: Stats | ScopeStats) -> dict[str, Any]:
    """Return the figures of ``stats``: those of the whole report, or of one scope.

    A scope's are counted on its own active requirements (its retired ones for ``retired``), with
    the same keys as the report's.
    """
    if isinstance(stats, ScopeStats):
        members = [req for req in model.active if req.scope == stats.scope]
        active_strs = stats.strs
        retired_total = sum(sum(row.values()) for row in stats.retired.values())
    else:
        members = model.active
        active_strs = stats.active_strs
        retired_total = stats.retired_total
    return {
        "active_requirements": {
            tier: sum(1 for req in members if req.tier == tier) for tier in model.tiers
        },
        "coverage_targets": stats.targets,
        "implemented": stats.implemented,
        "tested": stats.tested,
        "implemented_percent": percent_value(stats.implemented, stats.targets),
        "tested_percent": percent_value(stats.tested, stats.targets),
        "fully_traceable": stats.fully_traceable,
        "fully_traceable_percent": percent_value(stats.fully_traceable, stats.targets),
        "exemptions": stats.exemptions,
        "paths": {
            "total": stats.paths_total,
            "tested": stats.paths_tested,
            "accepted": stats.paths_accepted,
        },
        "scenarios": {"total": stats.scenarios_total, "tested": stats.scenarios_tested},
        "stakeholder_test_coverage": {
            "mode": model.mode,
            "covered": stats.strs_covered,
            "total": active_strs,
            "percent": percent_value(stats.strs_covered, active_strs),
        },
        "lifecycles": dict(sorted(stats.lifecycles.items())),
        "retired": {
            "total": retired_total,
            "by_lifecycle": {name: dict(row) for name, row in sorted(stats.retired.items())},
        },
        "known_issues": stats.known_issues,
    }


def _figures(model: Model) -> dict[str, Any]:
    return _figures_of(model, model.stats)


# @implements_req SwRS-OKFSCHEMA-OKFREQ-023
def _standard(area: Area) -> dict[str, Any]:
    """Return the ``follows`` and ``known_deviations`` of a scope that follows a standard."""
    if area.standard is None:
        return {}
    return {
        "follows": {
            key: area.standard[key] for key in ("name", "version", "url") if key in area.standard
        },
        "known_deviations": [
            {**item, "text_html": description_html(item["text"])}
            for item in area.standard["known_deviations"]
        ],
    }


def _scopes(model: Model) -> list[dict[str, Any]]:
    return [
        {
            "id": area.id,
            "title": area.title,
            "description": area.description or None,
            "description_html": description_html(area.description) if area.description else None,
            "apart": area.apart,
            "colour": area.colour,
            "path": area_dir(area.id),
            "figures": _figures_of(
                model, model.stats.every_scope.get(area.id, ScopeStats(area.id))
            ),
            **_standard(area),
        }
        for area in model.areas
    ]


def _page(page: Page) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "path": page.dir,
        "level": page.level,
        "id": page.identifier,
        "title": page.name,
        "description": page.manifest_description,
        "scope": page.scope,
        "colour": page.colour,
        "breadcrumb": [{"text": text, "target": target} for text, target in page.crumbs],
        "body": body_path(page.dir),
    }
    if page.diagram is not None:
        entry["diagram"] = page.diagram
    return entry


def _requirements(model: Model) -> dict[str, dict[str, Any]]:
    return {
        req.id: {
            "scope": req.scope,
            "path": f"{req.scope}/{req.id}" if req.active else None,
            "active": req.active,
            "file": req.file.replace("\\", "/"),
            "implemented_in_files": sorted(req.implemented_in),
            "tested_in_files": sorted(req.tested_in),
            "known_issues": [known_limit(issue) for issue in req.known_issues],
        }
        for req in [*model.active, *model.retired]
    }


# @implements_req SwRS-OKFSCHEMA-OKFREQ-016
# @implements_req SwRS-OKFSCHEMA-OKFREQ-018
def build_manifest(model: Model, pages: list[Page]) -> dict[str, Any]:
    """Return the manifest of the bodies of ``pages``, from the model they were built from.

    .. versionadded:: 0.20.0

    Args:
        model:
            The model every HTML output of the run uses.
        pages:
            The pages, home page first, as :func:`~okf_schema.okfreq.html_pages.build_site_pages`
            lists them.

    Returns:
        The manifest, ready for ``json.dumps``.
    """
    return {
        "manifest_format": MANIFEST_FORMAT,
        "format_version": MANIFEST_VERSION,
        "generated_at": model.generated_at,
        "generated_by": {"tool": "okfreq", "version": model.version},
        "title": model.title,
        "figures": _figures(model),
        "links": "folder" if model.folder_links else "index",
        "assets": {
            "stylesheet": "viewer.css",
            "script": "viewer.js",
            "search_index": "search-index.js",
        },
        "scopes": _scopes(model),
        "pages": [_page(page) for page in pages],
        "requirements": _requirements(model),
    }


def _nullable(kind: str) -> dict[str, Any]:
    return {"type": [kind, "null"]}


def _count() -> dict[str, Any]:
    return {"type": "integer", "minimum": 0}


def _counts(*names: str) -> dict[str, Any]:
    return {
        "type": "object",
        "required": list(names),
        "properties": {name: _count() for name in names},
    }


def _figures_schema() -> dict[str, Any]:
    """Return the schema of ``figures``, which the report and each of its scopes share."""
    text = {"type": "string"}
    counts = {"type": "object", "additionalProperties": _count()}
    properties: dict[str, Any] = {
        "active_requirements": counts,
        "coverage_targets": _count(),
        "implemented": _count(),
        "tested": _count(),
        "implemented_percent": _nullable("number"),
        "tested_percent": _nullable("number"),
        "fully_traceable": _count(),
        "fully_traceable_percent": _nullable("number"),
        "exemptions": _count(),
        "paths": _counts("total", "tested", "accepted"),
        "scenarios": _counts("total", "tested"),
        "stakeholder_test_coverage": {
            "type": "object",
            "required": ["mode", "covered", "total", "percent"],
            "properties": {
                "mode": text,
                "covered": _count(),
                "total": _count(),
                "percent": _nullable("number"),
            },
        },
        "lifecycles": counts,
        "retired": {
            "type": "object",
            "required": ["total", "by_lifecycle"],
            "properties": {
                "total": _count(),
                "by_lifecycle": {"type": "object", "additionalProperties": counts},
            },
        },
        "known_issues": _count(),
    }
    return {"type": "object", "required": list(properties), "properties": properties}


def manifest_schema() -> dict[str, Any]:
    """Return the JSON Schema of ``manifest.json``.

    .. versionadded:: 0.20.0

    .. versionchanged:: 0.22.0
        The entry of a scope that follows a standard holds ``follows`` and
        ``known_deviations``.

    The schema accepts keys it does not know: an addition keeps ``format_version``. ``figures``
    and the ``figures`` of each scope share one definition.

    Returns:
        A JSON Schema mapping.
    """
    text = {"type": "string"}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://okf-schema.dev/schemas/okfreq-report-manifest.schema.json",
        "title": "okfreq report manifest",
        "description": "The pages of the embeddable report written by okfreq generate-report "
        "--html-chunks.",
        "type": "object",
        "required": [
            "manifest_format",
            "format_version",
            "generated_at",
            "generated_by",
            "title",
            "figures",
            "links",
            "assets",
            "scopes",
            "pages",
            "requirements",
        ],
        "$defs": {"figures": _figures_schema()},
        "properties": {
            "manifest_format": {"const": MANIFEST_FORMAT},
            "format_version": {"type": "integer", "const": MANIFEST_VERSION},
            "generated_at": text,
            "generated_by": {
                "type": "object",
                "required": ["tool", "version"],
                "properties": {"tool": text, "version": text},
            },
            "title": text,
            "figures": {"$ref": "#/$defs/figures"},
            "links": {"enum": ["index", "folder"]},
            "assets": {
                "type": "object",
                "required": ["stylesheet", "script", "search_index"],
                "properties": {"stylesheet": text, "script": text, "search_index": text},
            },
            "scopes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": [
                        "id",
                        "title",
                        "description",
                        "description_html",
                        "apart",
                        "colour",
                        "path",
                        "figures",
                    ],
                    "properties": {
                        "id": text,
                        "title": text,
                        "description": _nullable("string"),
                        "description_html": _nullable("string"),
                        "apart": {"type": "boolean"},
                        "colour": text,
                        "path": text,
                        "figures": {"$ref": "#/$defs/figures"},
                        "follows": {
                            "type": "object",
                            "required": ["name"],
                            "properties": {"name": text, "version": text, "url": text},
                        },
                        "known_deviations": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "required": ["id", "title", "text", "text_html"],
                                "properties": {
                                    "id": text,
                                    "title": text,
                                    "text": text,
                                    "text_html": text,
                                },
                            },
                        },
                    },
                },
            },
            "pages": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": [
                        "path",
                        "level",
                        "id",
                        "title",
                        "description",
                        "scope",
                        "colour",
                        "breadcrumb",
                        "body",
                    ],
                    "properties": {
                        "path": text,
                        "level": {"enum": ["home", "scope", "use-case", "behaviour", "other"]},
                        "id": _nullable("string"),
                        "title": text,
                        "description": _nullable("string"),
                        "scope": _nullable("string"),
                        "colour": _nullable("string"),
                        "breadcrumb": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "required": ["text", "target"],
                                "properties": {"text": text, "target": _nullable("string")},
                            },
                        },
                        "body": text,
                        "diagram": text,
                    },
                },
            },
            "requirements": {
                "type": "object",
                "additionalProperties": {
                    "type": "object",
                    "required": [
                        "scope",
                        "path",
                        "active",
                        "file",
                        "implemented_in_files",
                        "tested_in_files",
                        "known_issues",
                    ],
                    "properties": {
                        "scope": text,
                        "path": _nullable("string"),
                        "active": {"type": "boolean"},
                        "file": text,
                        "implemented_in_files": {"type": "array", "items": text},
                        "tested_in_files": {"type": "array", "items": text},
                        "known_issues": {"type": "array", "items": text},
                    },
                },
            },
        },
    }


__all__ = [
    "MANIFEST_FORMAT",
    "MANIFEST_NAME",
    "MANIFEST_VERSION",
    "body_path",
    "build_manifest",
    "manifest_schema",
    "percent_value",
]
