"""Tests of the stylesheet, the script and the bodies another site embeds and restyles.

The packaged ``viewer.css`` must only reach what is inside an element of the class
``okfreq-report``, take every colour and font from the settings ``--okfreq-*``, weigh less than
one class so that a host rule naming a class wins in either load order, and the bodies must carry
no appearance of their own. ``site.css`` holds the frame of the report's own site and nothing of
it goes into the chunks.
"""

from __future__ import annotations

import json
import re
from importlib import resources
from pathlib import Path

from okf_schema.okfreq import html_model, html_report
from tests.test_okfreq_html_report import chunks_of, rich_project, site_of

WRAPPER = ".okfreq-report"
HISTORY_CONDITION = ":root:not(:has(#history:checked)) .okfreq-report"
WEIGHT = ":not(x-o x-o x-o x-o x-o x-o)"
NAMED_COLOURS = (
    "white|black|red|green|blue|gray|grey|orange|purple|yellow|pink|brown|silver|navy|teal|maroon"
)


def _asset(name: str) -> str:
    return (resources.files("okf_schema.okfreq") / "html_assets" / name).read_text(encoding="utf-8")


def _rules(sheet: str) -> list[tuple[str, str]]:
    """Return the ``(selector, declarations)`` pairs of a sheet, without the at-rule wrappers.

    The rules of ``@keyframes`` come with the selector ``@keyframes <name>``.
    """
    text = re.sub(r"/\*.*?\*/", "", sheet, flags=re.S)
    pairs: list[tuple[str, str]] = []
    depth = 0
    start = 0
    stack: list[tuple[str, int]] = []
    for index, char in enumerate(text):
        if char == "{":
            head = text[start:index].strip()
            if depth == 0 or head.startswith("@") or stack:
                stack.append((head, index))
            else:
                stack.append((head, index))
            depth += 1
            start = index + 1
        elif char == "}":
            head, opened = stack.pop()
            depth -= 1
            body = text[opened + 1 : index]
            if "{" not in body:
                if not any(h.startswith("@keyframes") for h, _ in stack):
                    pairs.append((head, body.strip()))
                elif not head.startswith("@"):
                    pass
            start = index + 1
    keyframes = re.findall(r"@keyframes\s+([\w-]+)", text)
    pairs.extend((f"@keyframes {name}", "") for name in keyframes)
    return pairs


def _split_top(text: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    last = 0
    for index, char in enumerate(text):
        if char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append(text[last:index].strip())
            last = index + 1
    parts.append(text[last:].strip())
    return parts


def _inside(selector: str) -> list[str]:
    """Return the selectors written inside the ``:where()`` of a delivered rule."""
    match = re.fullmatch(r":where\((.*)\)" + re.escape(WEIGHT) + r"(::?[a-z-]+)?", selector)
    assert match, f"not of the weight form: {selector}"
    return _split_top(match.group(1))


SHEET = _asset("viewer.css")
RULES = _rules(SHEET)
SELECTED = [(sel, body) for sel, body in RULES if not sel.startswith("@keyframes")]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S2
def test_every_rule_applies_only_inside_the_report() -> None:
    assert len(SELECTED) > 100
    for selector, _ in SELECTED:
        for part in _inside(selector):
            assert part.startswith(WRAPPER) or part.startswith(HISTORY_CONDITION), part
    assert not re.search(
        r"(^|[\s,}])(html|body)\b",
        re.sub(r"/\*.*?\*/", "", SHEET).replace(HISTORY_CONDITION, "").replace(":root", "x"),
    )
    assert SHEET.count(":root") == 1


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S2
def test_every_rule_weighs_less_than_one_class_and_more_than_five_elements() -> None:
    for selector, _ in SELECTED:
        assert selector.startswith(":where(") and WEIGHT in selector, selector


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S2
def test_the_keyframes_are_named_for_the_report() -> None:
    names = re.findall(r"@keyframes\s+([\w-]+)", SHEET)
    assert all(name.startswith("okfreq-") for name in names)
    used = re.findall(r"animation(?:-name)?:[^;}]*", SHEET)
    assert all(not re.search(r"\b(?<!okfreq-)pulse\b", value) for value in used)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S1
def test_the_settings_exist_and_carry_every_colour_and_font() -> None:
    settings = next(body for sel, body in SELECTED if sel == f":where({WRAPPER}){WEIGHT}")
    declared = set(re.findall(r"(--okfreq-[a-z0-9-]+):", settings))
    assert {f"--okfreq-area-{n}" for n in range(1, 17)} | {"--okfreq-area-apart"} <= declared
    assert {"--okfreq-serif", "--okfreq-sans", "--okfreq-mono", "--okfreq-missing"} <= declared
    assert {"--okfreq-shadow", "--okfreq-shade", "--okfreq-p1", "--okfreq-p2", "--okfreq-p3"} <= (
        declared
    )
    for colour in (*html_model.AREA_COLOURS, html_model.APART_COLOUR):
        assert colour in settings
    for _, body in SELECTED:
        for name in re.findall(r"var\((--okfreq-[a-z0-9-]+)", body):
            assert (
                name in declared
                or name.startswith("--okfreq-diagram-")
                or name in {"--okfreq-c", "--okfreq-pc", "--okfreq-map-width"}
            ), name


def _without_variables(body: str) -> str:
    """Remove every ``var(...)``, nested ones too: the neutral default of a drawing sits in one."""
    previous = None
    while previous != body:
        previous = body
        body = re.sub(r"var\([^()]*\)", "", body)
    return body


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S1
def test_no_colour_is_written_outside_the_settings() -> None:
    for selector, body in SELECTED:
        if selector == f":where({WRAPPER}){WEIGHT}":
            continue
        bare = _without_variables(body)
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgb|rgba|hsl|hsla)\(", bare), selector
        values = " ".join(re.findall(r":([^;]*)", bare))
        values = re.sub(r"var\([^)]*\)|url\([^)]*\)|\"[^\"]*\"", "", values)
        assert not re.search(rf"\b(?:{NAMED_COLOURS})\b", values), selector


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S2
def test_important_is_kept_by_the_two_rules_that_need_it() -> None:
    marked = [
        sel for sel, body in SELECTED if "!important" in body.replace("! important", "!important")
    ]
    assert marked == [
        f":where({WRAPPER}.search[hidden]){WEIGHT}",
        f":where({HISTORY_CONDITION} .retired){WEIGHT}",
    ]
    text = re.sub(r"/\*.*?\*/", "", SHEET, flags=re.S)
    assert text.count("!important") == 2


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S2
def test_the_text_a_host_body_sets_is_set_again_on_the_wrapper() -> None:
    wrapper = ";".join(body for sel, body in SELECTED if sel == f":where({WRAPPER}){WEIGHT}")
    for prop in ("color:", "font:", "letter-spacing:", "text-transform:", "text-align:"):
        assert prop in wrapper, prop


SVG_SHAPES = {"g", "path", "circle", "rect"}
NOT_DRAWN = {"title", "desc"}
FONT_PARTS = {"font-family", "font-size", "font-weight", "font-style", "line-height"}
TEXT_PROPS = {"color", "letter-spacing", "text-transform", "text-decoration", "text-align"}
BOX_PROPS = {"margin", "padding", "border", "background", "display"}
HTML_PROPS = FONT_PARTS | TEXT_PROPS | BOX_PROPS
SVG_TEXT_PROPS = (FONT_PARTS - {"line-height"}) | {
    "fill",
    "stroke",
    "letter-spacing",
    "text-transform",
    "text-decoration",
    "opacity",
}
SVG_ROOT_PROPS = HTML_PROPS | {"opacity"}
SVG_SHAPE_PROPS = {"opacity", "visibility"}


def _set_by_tag(tag: str) -> set[str]:
    """Return the properties the sheet sets, inside the wrapper, on the bare element ``tag``."""
    found: set[str] = set()
    for selector, body in SELECTED:
        if f".okfreq-report {tag}" not in selector:
            continue
        if _inside(selector) != [f"{WRAPPER} {tag}"]:
            continue
        for declaration in body.split(";"):
            name = declaration.split(":", 1)[0].strip()
            found.add(name)
            if name == "font":
                found |= FONT_PARTS
    return found


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S2
def test_every_element_of_the_bodies_has_its_own_values_set_against_a_host_rule(
    tmp_path: Path,
) -> None:
    """A host rule on a bare element (``p{color:red}``) finds a rule of the report to lose to."""
    root = rich_project(tmp_path)
    tags: set[str] = set()
    cards = 0
    # the rich project has no requirement with a scenario, code and test: this repository's has
    bodies = {**chunks_of(root)}
    repository = html_report.build_html_reports(
        Path(__file__).parents[1] / "requirements", single=False, site=False, chunks=True
    ).chunks
    assert repository is not None
    bodies.update({f"repository/{name}": data for name, data in repository.items()})
    for name, data in bodies.items():
        if name.endswith(".html"):
            text = data.decode("utf-8")
            cards += text.count('class="req-example"')
            tags |= set(re.findall(r"<([a-z][a-z0-9]*)", text))
    # the search results the script writes
    tags |= {"h3", "a", "small", "p"}
    assert cards, "a body holds the real-example card, an article"
    assert {"p", "div", "span", "li", "td", "h1", "svg", "text", "tspan", "path"} <= tags
    assert {"article", "pre", "code", "h4"} <= tags
    for tag in sorted(tags - NOT_DRAWN):
        if tag == "svg":
            wanted = SVG_ROOT_PROPS
        elif tag in {"text", "tspan"}:
            wanted = SVG_TEXT_PROPS
        elif tag in SVG_SHAPES:
            wanted = SVG_SHAPE_PROPS
        else:
            wanted = HTML_PROPS
        missing = wanted - _set_by_tag(tag)
        assert not missing, (tag, sorted(missing))


SHORTHANDS = {
    "font": ("font-family", "font-size", "font-weight", "font-style", "line-height"),
    "margin": ("margin-top", "margin-right", "margin-bottom", "margin-left"),
    "padding": ("padding-top", "padding-right", "padding-bottom", "padding-left"),
    "background": ("background-color", "background-image"),
}


def _top_level(sheet: str) -> str:
    """Return ``sheet`` without comments and without the blocks of its at-rules."""
    text = re.sub(r"/\*.*?\*/", "", sheet, flags=re.S)
    kept: list[str] = []
    index = 0
    while (at := text.find("@", index)) != -1:
        kept.append(text[index:at])
        depth = 0
        index = text.index("{", at)
        while True:
            depth += {"{": 1, "}": -1}.get(text[index], 0)
            index += 1
            if depth == 0:
                break
    kept.append(text[index:])
    return "".join(kept)


def _cascaded(element: str) -> dict[str, str]:
    """Return what the rules outside media queries leave on ``element`` once the later ones win.

    Every delivered rule weighs the same, so the order alone decides.
    """
    values: dict[str, str] = {}
    for selector, body in _rules(_top_level(SHEET)):
        if f"{WRAPPER} {element}" not in _inside(selector):
            continue
        for declaration in filter(None, (d.strip() for d in body.split(";"))):
            name, value = (part.strip() for part in declaration.split(":", 1))
            for longhand in SHORTHANDS.get(name, ()):
                values.pop(longhand, None)
            values[name] = value
    return values


# Values of the stylesheet before the report became embeddable (be821d7): a later rule there
# replaced part of an earlier one, and the merged rule must keep what the later one said.
BEFORE_EMBEDDING = {
    "pre": {
        "max-width": "100%",
        "overflow-x": "auto",
        "padding": "10px 12px",
        "border": "1px solid var(--okfreq-line)",
        "border-radius": "8px",
        "background": "var(--okfreq-paper)",
        "font": "12.5px/1.5 var(--okfreq-mono)",
        "margin": "1em 0",
    },
    "pre code": {"font": "inherit", "padding": "0", "background": "transparent"},
    "code": {
        "font": ".92em var(--okfreq-mono)",
        "padding": ".12rem .28rem",
        "border-radius": "4px",
        "background": "var(--okfreq-code-bg)",
    },
    "blockquote": {
        "margin": "1em 40px 1em 0",
        "padding": ".6rem 1rem",
        "border-left": "4px solid var(--okfreq-faint)",
        "background": "var(--okfreq-quote-bg)",
    },
}


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S2
def test_code_blocks_and_quotes_keep_the_look_they_had_before_embedding() -> None:
    for element, expected in BEFORE_EMBEDDING.items():
        values = _cascaded(element)
        assert {name: values.get(name) for name in expected} == expected, element


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S3
def test_the_bodies_carry_no_inline_appearance_but_the_width_of_the_map(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    pages = {**chunks_of(root), **site_of(root)}
    seen: set[str] = set()
    for name, data in pages.items():
        if not name.endswith(".html"):
            continue
        text = data.decode("utf-8")
        for value in re.findall(r'\sstyle="([^"]*)"', text):
            assert re.fullmatch(r"--okfreq-map-width:\d+px", value), (name, value)
            seen.add(value)
        assert not re.search(r"\sstyle='", text)
    assert seen, "the rich project draws at least one map"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S4
def test_the_script_sets_no_inline_style_and_keeps_every_control_optional() -> None:
    script = _asset("viewer.js")
    assert ".style." not in script and "style.cssText" not in script
    assert 'setAttribute("style"' not in script
    assert 'removeAttribute("hidden")' in script
    assert 'data-okfreq-slash") === "off"' in script or "data-okfreq-slash" in script
    assert "localStorage" in script and '"okfreq-history"' in script


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S12
def test_the_site_frame_is_in_site_css_and_the_chunks_do_not_carry_it(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    site = site_of(root)
    chunks = chunks_of(root)
    assert "site.css" in site and "site.css" in html_model.SITE_FILES
    assert "site.css" not in chunks
    sheet = site["site.css"].decode("utf-8")
    for needle in ("body", ".top", "footer", ".crumbs", "kbd"):
        assert needle in sheet
    for rule in ("body{", ".top{", "footer{", ".crumbs{"):
        assert rule not in SHEET
    page = site["index.html"].decode("utf-8")
    assert page.index('href="viewer.css"') < page.index('href="site.css"')


CODE_COLOURS = ("comment", "keyword", "string", "number", "name")
CODE_DEFAULTS = {
    "comment": "#57606a",
    "keyword": "#a0245a",
    "string": "#14661f",
    "number": "var(--okfreq-ink)",
    "name": "#1a4fa0",
    "line": "var(--okfreq-soft)",
    "mark": "#ececec",
}


def _settings() -> dict[str, str]:
    body = next(body for sel, body in SELECTED if sel == f":where({WRAPPER}){WEIGHT}")
    return dict(re.findall(r"--okfreq-([a-z0-9-]+):([^;]+)", body))


def _resolve(value: str, settings: dict[str, str]) -> str:
    named = re.fullmatch(r"var\(--okfreq-([a-z0-9-]+)\)", value.strip())
    return _resolve(settings[named.group(1)], settings) if named else value.strip()


def _luminance(colour: str) -> float:
    channels = [int(colour.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _code_contrasts(settings: dict[str, str]) -> None:
    """Check every text of an excerpt on the excerpt's background and on the marker line's."""
    texts = {name: settings[f"code-{name}"] for name in (*CODE_COLOURS, "line")}
    for name, value in {**texts, "other": settings["ink"]}.items():
        for surface in ("paper", "code-mark"):
            text = _luminance(_resolve(value, settings))
            behind = _luminance(_resolve(settings[surface], settings))
            high, low = max(text, behind), min(text, behind)
            assert (high + 0.05) / (low + 0.05) >= 4.5, (name, surface)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S17
def test_the_excerpt_settings_have_the_stated_defaults_and_stay_readable() -> None:
    settings = _settings()
    assert {name: settings[f"code-{name}"] for name in CODE_DEFAULTS} == CODE_DEFAULTS
    _code_contrasts(settings)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S17
def test_every_colour_of_an_excerpt_comes_from_a_setting_a_host_can_replace() -> None:
    for name in CODE_COLOURS:
        (body,) = _rule_bodies(f".req-{name}")
        assert f"color:var(--okfreq-code-{name})" in body, name
        assert ("font-style:italic" in body) == (name == "comment")
    (numbers,) = [b for s, b in SELECTED if ".req-line" in s and s.endswith("::before")]
    assert "content:attr(data-line)" in numbers and "var(--okfreq-code-line)" in numbers
    (mark,) = _rule_bodies(".req-mark")
    assert "background:var(--okfreq-code-mark)" in mark
    assert "border-left:3px solid var(--okfreq-link)" in mark
    assert "print-color-adjust:exact" in mark
    assert _settings()["link"] == "#333333"
    assert "code excerpts" in SHEET.split("*/")[0]


def _section(text: str, heading: str) -> str:
    """Return the text from ``heading`` to the next heading of the same level or a higher one."""
    level = heading.split(" ", 1)[0]
    start = text.index(f"\n{heading}\n") + 1
    rest = text[start + len(heading) :]
    end = re.search(rf"^#{{1,{len(level)}}} ", rest, flags=re.M)
    return rest[: end.start()] if end else rest


def _first_column(section: str) -> set[str]:
    """Return every backticked token in the first column of the tables of ``section``."""
    tokens: set[str] = set()
    for line in section.splitlines():
        if line.startswith("| ") and not line.startswith("| ---") and not line.startswith("|---"):
            tokens.update(re.findall(r"`([^`]+)`", line.split("|")[1]))
    tokens -= {"Class", "Name", "Setting"}
    return tokens


DOCUMENTS = {
    "the reference page": Path("docs/source/reference/okfreq-report-formats.md"),
    "the skill guide": Path("skills/okfreq/references/embedding.md"),
}


def _documents() -> dict[str, str]:
    root = Path(__file__).resolve().parent.parent
    return {name: (root / path).read_text(encoding="utf-8") for name, path in DOCUMENTS.items()}


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S5
def test_the_names_agree_with_the_documentation_page_and_the_embedding_guide() -> None:
    names = json.loads(
        (Path(__file__).parent / "fixtures" / "okfreq_format_names.json").read_text(
            encoding="utf-8"
        )
    )["embeddable_report"]
    classes = (
        set(names["classes"])
        | set(names["classes_set_by_script"])
        | set(names["classes_scope_and_path"])
        | {names["wrapper_class"]}
    )
    internal = {"--okfreq-c", "--okfreq-pc"}
    settings = set(re.findall(r"--okfreq-[a-z0-9-]+", SHEET)) - internal
    assert settings == set(names["settings"])
    for name, text in _documents().items():
        documented_classes = _first_column(_section(text, "## Class names"))
        assert documented_classes == classes, (name, documented_classes ^ classes)
        assert _first_column(_section(text, "## Colour settings")) == settings, name
        hooks = _first_column(_section(text, "## Hooks: History and Search"))
        assert {h[1:] for h in hooks if h.startswith("#")} == set(names["ids"]), name
        assert set(names["keys"]) <= hooks, name
        assert names["storage_key"] in hooks and names["wrapper_class"] in hooks, name
        assert "search-index.js" in hooks, name
        script = _first_column(_section(text, "### What must stay for the script"))
        assert {"svg.metro", ".hit", ".retired", "data-play", "data-step-N"} <= script, name
        assert 'data-okfreq-slash="off"' in hooks, name
        assert "okfreq report manifest: format 2 is not supported by this site (supported: 1)." in (
            text
        ), name


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S5
def test_the_skill_guide_stands_alone_and_the_documentation_names_both_forms_of_a_known_limit() -> (
    None
):
    guide = _documents()["the skill guide"]
    assert "](" not in guide, "the skill guide must not link anywhere"
    for forbidden in ("docs/", "src/", "okf-schema.readthedocs", "http://", "https://"):
        assert forbidden not in guide, forbidden
    for needle in ("!important", "narrow", "`.content .okfreq-report h2", "a:visited"):
        assert needle in guide
    for name, text in _documents().items():
        assert text.count("!important") >= 1, name
        assert "path`, `circle` and `rect`" in text, name


GUIDE = Path("docs/source/how-to/okfreq-embed-report.md")
NEUTRAL_SETTINGS = ("ink", "link", "focus", "p1", "area-apart")
NAMED_DEFAULT = re.compile(r"`--okfreq-([a-z0-9-]+)`(?:\s*\|)?\s*`(#[0-9a-fA-F]{6})`")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S5
def test_the_default_values_the_documents_name_equal_those_of_the_shipped_stylesheet() -> None:
    root = Path(__file__).resolve().parent.parent
    block = re.search(r"\{(--okfreq-bg:[^}]*)\}", _asset("viewer.css"))
    assert block is not None
    shipped = dict(re.findall(r"--okfreq-([\w-]+):([^;]+)", block.group(1)))
    documents = {**DOCUMENTS, "the guide": GUIDE}
    for name, path in documents.items():
        text = (root / path).read_text(encoding="utf-8")
        named = NAMED_DEFAULT.findall(text)
        assert {setting for setting, _ in named} >= set(NEUTRAL_SETTINGS), name
        for setting, value in named:
            assert shipped[setting] == value.lower(), (name, setting, value, shipped[setting])


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S5
def test_the_embedding_guide_is_listed_links_to_the_reference_and_gives_the_format_message() -> (
    None
):
    root = Path(__file__).resolve().parent.parent
    guide = (root / GUIDE).read_text(encoding="utf-8")
    index = (root / "docs/source/how-to/index.md").read_text(encoding="utf-8")
    toctree = index.split("```{toctree}")[1].split("```")[0].split()
    assert "okfreq-embed-report" in toctree
    assert (
        toctree.index("okfreq-embed-report") == toctree.index("okfreq-build-requirement-base") + 1
    )
    assert "](../reference/okfreq-report-formats.md)" in guide
    assert "okfreq report manifest: format 2 is not supported by this site (supported: 1)." in guide
    for source in (
        "reference/okfreq-report-formats.md",
        "reference/requirements-report.md",
        "reference/okfreq-cli.md",
        "tutorials/okfreq-traceability.md",
    ):
        text = (root / "docs/source" / source).read_text(encoding="utf-8")
        assert "how-to/okfreq-embed-report.md" in text, source


def _rule_bodies(selector_part: str) -> list[str]:
    """Return the declarations of every rule of the shipped sheet whose selector holds the text."""
    return [body for sel, body in SELECTED if selector_part in sel]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S2
def test_the_dash_of_an_option_pill_and_the_reset_of_a_path_are_set_by_rules() -> None:
    assert _rule_bodies(".okfreq-report path)")  # the reset that keeps a host's element rule out
    dashes = _rule_bodies(".okfreq-report .metro .opt .pill")
    assert dashes and any("stroke-dasharray:4 3" in body for body in dashes)
    selector = next(sel for sel, body in SELECTED if "stroke-dasharray:4 3" in body)
    assert selector == f":where({WRAPPER} .metro .opt .pill){WEIGHT}"
    for element in ("text", "tspan", "g", "circle", "rect"):
        assert any(sel.startswith(f":where({WRAPPER} {element}") for sel, _ in SELECTED), element


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S14
def test_no_text_of_the_map_is_underlined_and_the_links_outside_it_are() -> None:
    link = [
        i
        for i, (sel, body) in enumerate(SELECTED)
        if sel == f":where({WRAPPER} a){WEIGHT}" and "text-decoration:underline" in body
    ]
    assert link
    plain = [
        i
        for i, (sel, body) in enumerate(SELECTED)
        if f"{WRAPPER} .metro .tr" in sel and "text-decoration:none" in body
    ]
    assert plain and plain[0] > link[0]
    selector = SELECTED[plain[0]][0]
    assert f"{WRAPPER} .metro .tr)" in selector or f"{WRAPPER} .metro .tr," in selector
    assert f"{WRAPPER} .metro .tr *" in selector


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S1
def test_the_count_beside_a_heading_has_a_setting_that_defaults_to_the_soft_text() -> None:
    settings = next(body for sel, body in SELECTED if sel == f":where({WRAPPER}){WEIGHT}")
    assert "--okfreq-count:var(--okfreq-soft)" in settings.replace(" ", "")
    small = [body for sel, body in SELECTED if "h2 small" in sel]
    assert small and all("color:var(--okfreq-count)" in body for body in small)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S1
def test_the_search_field_keeps_the_focus_ring_of_the_report() -> None:
    field = [body for sel, body in SELECTED if f"{WRAPPER}.search input" in sel]
    assert field and all("outline" not in body for body in field)
    ring = [body for sel, body in SELECTED if sel.startswith(f":where({WRAPPER} :focus-visible")]
    assert ring and "--okfreq-focus" in ring[0]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S4
def test_the_script_reads_the_two_search_texts_from_the_field_and_keeps_its_defaults() -> None:
    script = _asset("viewer.js")
    for attribute in ("data-okfreq-hint", "data-okfreq-nothing"):
        assert f'getAttribute("{attribute}")' in script, attribute
    assert "Type a word, an ID or the end of one (such as 12), or a file name." in script
    assert "Nothing matches “{q}”." in script
    assert '"{q}"' in script
