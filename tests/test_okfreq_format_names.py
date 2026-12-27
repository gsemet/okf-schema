"""Compatibility guard of the format numbers of the HTML embedding and of the JSON report.

``tests/fixtures/okfreq_format_names.json`` lists the names of format 1 of the embeddable report
(manifest keys, files, classes, settings, ids, script attributes) and of format 3 of the JSON
report. It is the past contract, which no shipped file can hold; what is compared with it is
live: the manifest, the bodies, the script, the stylesheet and the JSON Schema.

A name removed or renamed without raising the format number fails here; an added name passes.
A correction made before the release that binds format 1 edits the list in the same commit.
"""

from __future__ import annotations

import json
import re
from importlib import resources
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from okf_schema.okfreq import html_model
from okf_schema.okfreq.core import report_schema
from okf_schema.okfreq.html_manifest import MANIFEST_FORMAT, MANIFEST_VERSION, manifest_schema
from okf_schema.okfreq.html_pages import scope_class
from tests.scope_support import write_scopes
from tests.test_okfreq_acceptance_paths import _set_fields
from tests.test_okfreq_html_example import example_with_code
from tests.test_okfreq_html_report import (
    REPO_ROOT,
    SWRS_1,
    add_tiers,
    chunks_of,
    manifest_of,
    rich_project,
)

NAMES: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "okfreq_format_names.json").read_text(encoding="utf-8")
)
EMBED = NAMES["embeddable_report"]
JSON_NAMES = NAMES["json_report"]
SOURCE = Path(__file__).resolve().parent.parent / "src" / "okf_schema" / "okfreq"


# The keys only a scope that follows a standard has.
STANDARD_KEYS = {"follows", "known_deviations"}


def _asset(name: str) -> str:
    return (resources.files("okf_schema.okfreq") / "html_assets" / name).read_text(encoding="utf-8")


def _live_classes(tmp_path: Path) -> set[str]:
    """Return the classes of the bodies of bundles that show every part, and of the sources.

    The bundles show the map, the badges, the diagram, a retired entry, a scope set apart and the
    empty states, and an example whose code has every coloured kind. The page builders' literals add
    the parts a small bundle cannot show.
    """
    from tests.scope_support import DESCRIBED, scoped_bundle

    classes: set[str] = set()
    roots = [
        rich_project(tmp_path / "rich"),
        scoped_bundle(tmp_path / "scoped", DESCRIBED),
        example_with_code(tmp_path / "example"),
    ]
    for root in roots:
        for name, data in chunks_of(root).items():
            if name.endswith(".html"):
                for value in re.findall(r'class="([^"]*)"', data.decode("utf-8")):
                    classes.update(value.split())
    for module in ("html_pages.py", "html_metro.py"):
        text = (SOURCE / module).read_text(encoding="utf-8")
        for value in re.findall(r'class=\\?"([^"{}\\]*)\\?"', text):
            classes.update(value.split())
    return classes


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S4
def test_the_manifest_keeps_the_keys_and_the_files_of_format_1(tmp_path: Path) -> None:
    files = chunks_of(rich_project(tmp_path))
    manifest = manifest_of(files)
    keys = EMBED["manifest_keys"]
    assert manifest["manifest_format"] == EMBED["manifest_format"] == MANIFEST_FORMAT
    assert manifest["format_version"] == EMBED["format_version"] == MANIFEST_VERSION
    assert set(keys["manifest"]) <= set(manifest)
    assert set(keys["generated_by"]) <= set(manifest["generated_by"])
    assert set(keys["figures"]) <= set(manifest["figures"])
    assert set(keys["assets"]) <= set(manifest["assets"])
    for scope in manifest["scopes"]:
        assert set(keys["scope"]) - STANDARD_KEYS <= set(scope)
    for page in manifest["pages"]:
        assert set(keys["page"]) - {"diagram"} <= set(page)
        assert all(set(keys["breadcrumb"]) <= set(crumb) for crumb in page["breadcrumb"])
    assert any("diagram" in page for page in manifest["pages"])
    for requirement in manifest["requirements"].values():
        assert set(keys["requirement"]) <= set(requirement)
    assert {page["level"] for page in manifest["pages"]} <= set(EMBED["page_levels"])
    assert set(EMBED["files"]) <= set(files)
    properties = manifest_schema()["properties"]
    assert set(keys["manifest"]) <= set(properties)
    assert set(keys["scope"]) <= set(properties["scopes"]["items"]["properties"])
    assert set(keys["page"]) <= set(properties["pages"]["items"]["properties"])
    Draft202012Validator(manifest_schema()).validate(manifest)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S4
def test_a_scope_that_follows_a_standard_keeps_its_keys(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    write_scopes(
        root,
        "scopes:\n  default:\n    source_dirs: [src]\n    test_dirs: [tests]\n"
        "    follows: {name: GFM, version: '0.29', url: 'https://github.github.com/gfm/'}\n",
    )
    _set_fields(next(root.rglob(f"{SWRS_1}.md")), known_deviation="Differs.")
    [scope] = manifest_of(chunks_of(root))["scopes"]
    keys = EMBED["manifest_keys"]
    assert set(keys["scope"]) <= set(scope)
    assert set(keys["follows"]) <= set(scope["follows"])
    assert set(keys["known_deviation"]) <= set(scope["known_deviations"][0])


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S4
def test_the_bodies_keep_the_wrapper_and_the_classes_of_format_1(tmp_path: Path) -> None:
    files = chunks_of(rich_project(tmp_path / "wrap"))
    for name, data in files.items():
        if name.endswith(".html"):
            assert data.decode("utf-8").startswith(f'<div class="{EMBED["wrapper_class"]}')
    live = _live_classes(tmp_path)
    missing = sorted(set(EMBED["classes"]) - live)
    assert not missing, f"classes of format 1 are gone from the bodies: {missing}"
    assert EMBED["mermaid_class"] in live


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S4
def test_the_scope_classes_of_format_1_are_the_positions_of_the_palette() -> None:
    names = [name for name in EMBED["classes_scope_and_path"] if name.startswith("area-")]
    live = {scope_class(colour) for colour in html_model.AREA_COLOURS}
    live.add(scope_class(html_model.APART_COLOUR))
    assert set(names) <= live and len(live) == 17


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S4
def test_the_path_classes_of_format_1_are_in_the_bodies(tmp_path: Path) -> None:
    names = [name for name in EMBED["classes_scope_and_path"] if name.startswith("path-")]
    assert names == ["path-1", "path-2", "path-3"]
    assert set(names) <= _live_classes(tmp_path)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S4
def test_the_colour_settings_of_format_1_are_in_the_stylesheet() -> None:
    sheet = _asset("viewer.css")
    assert all(name in sheet for name in EMBED["settings"])


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S4
def test_the_script_keeps_the_ids_the_key_and_the_data_of_format_1() -> None:
    script = _asset("viewer.js")
    for identifier in EMBED["ids"]:
        assert f'getElementById("{identifier}")' in script, identifier
    assert EMBED["storage_key"] in script
    for key in EMBED["keys"]:
        assert f'"{key}"' in script, key
    for attribute in ("data-play", "data-paths"):
        assert attribute in EMBED["script_attributes"]
        assert attribute in script or attribute.removeprefix("data-") in script
    assert EMBED["script_attribute_patterns"] == ["data-step-"] and "data-step-" in script
    assert f"window.{EMBED['script_globals'][0]}" in script
    for name in EMBED["classes_set_by_script"]:
        assert f'"{name}"' in script, name


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S4
def test_the_script_keeps_the_attribute_that_turns_the_slash_key_off() -> None:
    assert "data-okfreq-slash" in _asset("viewer.js")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S4
def test_the_search_data_keeps_its_global(tmp_path: Path) -> None:
    files = chunks_of(rich_project(tmp_path))
    assert (
        files["search-index.js"].decode("utf-8").startswith(f"window.{EMBED['script_globals'][0]}=")
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S4
def test_every_diagram_page_has_one_mermaid_element(tmp_path: Path) -> None:
    files = chunks_of(rich_project(tmp_path))
    manifest = manifest_of(files)
    for page in manifest["pages"]:
        body = files[page["body"]].decode("utf-8")
        found = body.count(f'<pre class="{EMBED["mermaid_class"]}">')
        assert found == (1 if "diagram" in page else 0), page["path"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-004#S5
def test_the_json_report_keeps_the_keys_of_format_3() -> None:
    schema = report_schema()
    assert schema["properties"]["format_version"]["const"] == JSON_NAMES["format_version"] == 3
    paths: list[str] = []

    def walk(node: Any, path: str) -> None:
        if not isinstance(node, dict):
            return
        for key, value in node.get("properties", {}).items():
            paths.append(f"{path}.{key}" if path else key)
            walk(value, paths[-1])
        if "items" in node:
            walk(node["items"], path + "[]")
        for key, value in node.get("$defs", {}).items():
            walk(value, f"#{key}")
        if isinstance(node.get("additionalProperties"), dict):
            walk(node["additionalProperties"], path + "{}")

    walk(schema, "")
    missing = sorted(set(JSON_NAMES["schema_paths"]) - set(paths))
    assert not missing, f"keys of format 3 of the JSON report are gone from its schema: {missing}"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-004#S5
def test_the_example_json_report_validates_against_the_schema() -> None:
    example = REPO_ROOT / "examples" / "okfreq-examples" / "dist" / "requirements-report.json"
    data = json.loads(example.read_text(encoding="utf-8"))
    Draft202012Validator(report_schema()).validate(data)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S4
def test_a_tier_other_than_the_two_main_ones_keeps_the_manifest_levels(tmp_path: Path) -> None:
    from okf_schema.okfreq.core import create_requirement, init_requirements

    root = init_requirements(tmp_path)
    assert isinstance(root, Path)
    add_tiers(root)
    kwargs: dict[str, Any] = {"project": "demo", "scope": "default", "origin": "native"}
    create_requirement(
        root, "StRS", "Need", "The need SHALL be met.", user_need="As a user, I need it.", **kwargs
    )
    create_requirement(
        root, "SyRS", "System", "The system SHALL act.", derives_from=["StRS-default-001"], **kwargs
    )
    levels = {page["level"] for page in manifest_of(chunks_of(root))["pages"]}
    assert {"home", "scope", "use-case", "other"} <= levels <= set(EMBED["page_levels"])
    assert SWRS_1  # the identifier of the shared fixture, kept imported for the markers below
