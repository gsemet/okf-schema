"""The manifest of ``okfreq generate-report --html-chunks``: what each page body is.

The manifest is ``manifest.json`` beside the bodies. It names every page, its body file, its
scope and breadcrumb, the overall figures and the generation date, so that another site can
embed the bodies without reading them. It holds no body, no owner e-mail and no absolute path.

The figures are those of the report's home page: they come from the same :class:`Stats`.
:func:`manifest_schema` describes the file as a JSON Schema, like ``report_schema()`` does for
the JSON report. Both are covered by ``format_version``.
"""

from __future__ import annotations

from typing import Any

from .html_common import area_dir, description_html
from .html_model import Model
from .html_pages import Page

MANIFEST_FORMAT = "okfreq-report-manifest"
MANIFEST_VERSION = 1
MANIFEST_NAME = "manifest.json"


def percent_value(part: int, whole: int) -> float | None:
    """Return ``part`` of ``whole`` as a percentage rounded to one decimal, or ``None``.

    .. versionadded:: 0.20.0

    ``None`` stands for a whole of zero, where the home page says ``n/a``.

    Args:
        part:
            The counted share.
        whole:
            The number it is counted against.

    Returns:
        The percentage, or ``None`` when ``whole`` is zero.

    Examples:
        >>> percent_value(1, 3)
        33.3
        >>> percent_value(0, 0) is None
        True
    """
    return None if whole == 0 else round(part / whole * 100, 1)


def body_path(directory: str) -> str:
    """Return the body file of the page in ``directory``, relative to the manifest."""
    return f"{directory}/index.html" if directory else "index.html"


def _figures(model: Model) -> dict[str, Any]:
    stats = model.stats
    return {
        "active_requirements": {
            tier: sum(1 for req in model.active if req.tier == tier) for tier in model.tiers
        },
        "coverage_targets": stats.targets,
        "implemented": stats.implemented,
        "tested": stats.tested,
        "implemented_percent": percent_value(stats.implemented, stats.targets),
        "tested_percent": percent_value(stats.tested, stats.targets),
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


def manifest_schema() -> dict[str, Any]:
    """Return the JSON Schema of ``manifest.json``.

    .. versionadded:: 0.20.0

    The schema accepts keys it does not know: an addition keeps ``format_version``.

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
            "assets",
            "scopes",
            "pages",
            "requirements",
        ],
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
            "figures": {
                "type": "object",
                "required": [
                    "active_requirements",
                    "coverage_targets",
                    "implemented",
                    "tested",
                    "implemented_percent",
                    "tested_percent",
                ],
                "properties": {
                    "active_requirements": {
                        "type": "object",
                        "additionalProperties": {"type": "integer", "minimum": 0},
                    },
                    "coverage_targets": {"type": "integer", "minimum": 0},
                    "implemented": {"type": "integer", "minimum": 0},
                    "tested": {"type": "integer", "minimum": 0},
                    "implemented_percent": _nullable("number"),
                    "tested_percent": _nullable("number"),
                },
            },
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
                    ],
                    "properties": {
                        "id": text,
                        "title": text,
                        "description": _nullable("string"),
                        "description_html": _nullable("string"),
                        "apart": {"type": "boolean"},
                        "colour": text,
                        "path": text,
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
                    "required": ["scope", "path", "active"],
                    "properties": {
                        "scope": text,
                        "path": _nullable("string"),
                        "active": {"type": "boolean"},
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
