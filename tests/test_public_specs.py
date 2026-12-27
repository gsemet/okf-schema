"""Tests of the three public specifications in ``docs/spec/``.

Every example block of a specification is written to a disk and given to the tool that the
specification describes. A ``valid`` example gives no finding, an ``invalid`` example gives
exactly the codes it names, and a ``gap`` entry is a known difference that must still be real.

Example markers are an HTML comment directly above a fenced block::

    <!-- valid: NAME [file=PATH] [args="..."] [noindex=1] -->
    <!-- invalid: NAME [file=PATH] expect=CODE[,CODE] [message="..."] -->
    <!-- fixture: NAME file=PATH -->
    <!-- gap: NAME [file=PATH] -->

Blocks that share a kind and a name are the files of one example. A fixture is written beside
every example of the same specification.
"""

from __future__ import annotations

import re
import shlex
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import groupby
from pathlib import Path
from urllib.parse import unquote

import pytest
from click.testing import CliRunner
from parametrization import Parametrization

from okf_schema import api
from okf_schema import file_links as file_links_module
from okf_schema._internal import utils as utils_module
from okf_schema.cli import cli
from okf_schema.okfreq.cli import okfreq
from tests.test_okf03_boundary import (
    _bundle_with_kind,
    _make_link,
    _snapshot,
)

ROOT = Path(__file__).resolve().parent.parent
SPEC_DIR = ROOT / "docs" / "spec"
SPECS = {"schema": "okf-schema.md", "kb": "okf-kb.md", "rec": "okf-rec.md"}
PAGE_DIR = ROOT / "docs" / "source" / "specifications"
VS_PAGE = ROOT / "docs" / "source" / "reference" / "okf-schema-vs-spec.md"
OKF_TEXT = ROOT / "skills" / "okf-schema" / "references" / "okf-v0.3.md"
SPEC_URL = "https://github.com/gsemet/okf-schema/blob/main/docs/spec/"
KB_SCHEMAS = ROOT / "src" / "okf_schema" / "data" / "kb" / "_schema"
FULL_SHA = "527e81aff55992be21507e97004286789126f88c"
OKF_URL = f"https://github.com/open-knowledge-format/open-knowledge-format/blob/{FULL_SHA}/SPEC.md"
MARKER = re.compile(
    r"^<!--\s*(valid|invalid|gap|fixture|lint-in|lint-out|json):\s*(\S+)(.*?)\s*-->\s*$"
)
FINDING = re.compile(r"\[([EWI]\d+)\]")
ROOT_INDEX = '---\nokf_version: "0.3"\n---\n\n# Bundle\n'


@dataclass
class Block:
    """One fenced block of a specification, with the marker that precedes it."""

    kind: str
    name: str
    attrs: dict[str, str]
    text: str
    prose: str
    line: int

    @property
    def file(self) -> str:
        """Relative path of the file this block writes."""
        return self.attrs.get("file", f"{self.name}.md")


@dataclass
class Outcome:
    """What a tool printed for an example."""

    exit_code: int
    codes: list[str]
    output: str = ""


@dataclass
class Example:
    """The blocks of one kind and name."""

    kind: str
    name: str
    blocks: list[Block] = field(default_factory=list)

    @property
    def ident(self) -> str:
        """Short identifier used in test names."""
        return f"{self.kind}-{self.name}"


def read_spec(key: str) -> str:
    """Return the text of a specification."""
    return (SPEC_DIR / SPECS[key]).read_text(encoding="utf-8")


def parse_blocks(text: str) -> list[Block]:
    """Return the marked blocks of a specification, with the prose that follows each one."""
    lines = text.split("\n")
    blocks: list[Block] = []
    index = 0
    while index < len(lines):
        match = MARKER.match(lines[index])
        if not match:
            index += 1
            continue
        start = index
        index += 1
        while index < len(lines) and not lines[index].strip():
            index += 1
        assert lines[index].startswith("```"), (
            f"line {start + 1}: a marker must precede a fenced block"
        )
        index += 1
        body: list[str] = []
        while not lines[index].startswith("```"):
            body.append(lines[index])
            index += 1
        index += 1
        prose: list[str] = []
        cursor = index
        while cursor < len(lines) and not (
            lines[cursor].startswith(("```", "#"))
            or MARKER.match(lines[cursor])
            or lines[cursor][:3] in {"1. ", "2. "}
        ):
            prose.append(lines[cursor])
            cursor += 1
        attrs = dict(token.split("=", 1) for token in shlex.split(match.group(3)) if "=" in token)
        blocks.append(
            Block(
                match.group(1),
                match.group(2),
                attrs,
                "\n".join(body) + "\n",
                "\n".join(prose),
                start + 1,
            )
        )
    return blocks


def examples(key: str, kinds: tuple[str, ...]) -> list[Example]:
    """Return the examples of the given kinds, one for each kind and name."""
    found: dict[tuple[str, str], Example] = {}
    for block in parse_blocks(read_spec(key)):
        if block.kind in kinds:
            found.setdefault(
                (block.kind, block.name), Example(block.kind, block.name)
            ).blocks.append(block)
    return list(found.values())


def cases(items: list[tuple[str, Example]]) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Return a decorator that makes one parametrized case for each ``(spec key, example)``."""

    def decorate(func: Callable[..., None]) -> Callable[..., None]:
        for key, example in reversed(items):
            func = Parametrization.case(name=f"{key}-{example.ident}", key=key, example=example)(
                func
            )
        return Parametrization.autodetect_parameters()(func)

    return decorate


def per_spec(func: Callable[..., None]) -> Callable[..., None]:
    """Make one parametrized case for each specification (``key`` is its short name)."""
    for key in sorted(SPECS, reverse=True):
        func = Parametrization.case(name=key, key=key)(func)
    return Parametrization.autodetect_parameters()(func)


# ---------------------------------------------------------------------------
# Running an example
# ---------------------------------------------------------------------------


def write_files(root: Path, blocks: list[Block]) -> None:
    """Write the file of each block under *root*."""
    for block in blocks:
        target = root / block.file
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(block.text, encoding="utf-8", newline="\n")


def index_entries(folder: Path) -> str:
    """Return one list entry for each ``.md`` file of *folder* and below that an index lists."""
    names = sorted(
        relative.as_posix()
        for relative in (path.relative_to(folder) for path in folder.rglob("*.md"))
        if relative.name not in ("index.md", "log.md")
        and not any(part.startswith(("_", ".")) for part in relative.parts)
    )
    return "".join(f"- [{name}]({name})\n" for name in names)


def add_indexes(bundle: Path) -> None:
    """Write the root index and an ``index.md`` in each folder of concepts that has none."""
    if not (bundle / "index.md").exists():
        (bundle / "index.md").write_text(f"{ROOT_INDEX}\n{index_entries(bundle)}", encoding="utf-8")
    for folder in {path.parent for path in bundle.rglob("*.md")}:
        relative = folder.relative_to(bundle)
        if relative.parts and relative.parts[0].startswith(("_", ".")):
            continue
        if not (folder / "index.md").exists():
            (folder / "index.md").write_text(
                f"# {folder.name}\n\n{index_entries(folder)}", encoding="utf-8"
            )


def bundle_for(key: str, example: Example | None, tmp_path: Path) -> Path:
    """Write the fixtures and the files of *example* in a new bundle and return it."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    if key == "kb":
        shutil.copytree(KB_SCHEMAS, bundle / "_schema")
    fixtures = [b for b in parse_blocks(read_spec(key)) if b.kind == "fixture"]
    write_files(bundle, fixtures)
    blocks = example.blocks if example else []
    write_files(bundle, blocks)
    if not any(block.attrs.get("noindex") for block in blocks):
        add_indexes(bundle)
    return bundle


def validate_bundle_cli(key: str, bundle: Path, extra: list[str] | None = None) -> Outcome:
    """Run the validation command of the tool that *key* describes."""
    args = ["kb", "validate", str(bundle)] if key == "kb" else ["validate", "--path", str(bundle)]
    result = CliRunner().invoke(cli, args + (extra or []))
    assert "Traceback" not in result.output, result.output
    return Outcome(result.exit_code, FINDING.findall(result.output), result.output)


def run_rec(example: Example | None, tmp_path: Path) -> tuple[Outcome, Path]:
    """Create a requirements project, write the example and run ``okfreq validate``."""
    root = tmp_path / "requirements"
    assert CliRunner().invoke(okfreq, ["init", str(root)]).exit_code == 0
    write_files(root, [b for b in parse_blocks(read_spec("rec")) if b.kind == "fixture"])
    if example:
        write_files(root, example.blocks)
    result = CliRunner().invoke(okfreq, ["validate", str(root)])
    codes = re.findall(r"\b(W00\d)\b", result.output)
    codes += ["error"] * len(re.findall(r"^Error:", result.output, flags=re.MULTILINE))
    return Outcome(result.exit_code, codes, result.output), root


def run_example(key: str, example: Example, tmp_path: Path) -> Outcome:
    """Run an example with the tool of its specification."""
    if key == "rec":
        return run_rec(example, tmp_path)[0]
    bundle = bundle_for(key, example, tmp_path)
    extra = shlex.split(example.blocks[0].attrs.get("args", ""))
    return validate_bundle_cli(key, bundle, extra)


def spec_keys_with(kinds: tuple[str, ...]) -> list[tuple[str, Example]]:
    """Return ``(spec key, example)`` for each example of the given kinds."""
    return [(key, example) for key in SPECS for example in examples(key, kinds)]


@cases(spec_keys_with(("valid",)))
def test_a_valid_example_gives_no_error_and_no_warning(
    tmp_path: Path, key: str, example: Example
) -> None:
    """Each ``valid`` block is accepted by its tool without a finding."""
    outcome = run_example(key, example, tmp_path)
    assert outcome.exit_code == 0, outcome.output
    assert outcome.codes == [], outcome.output


@cases(spec_keys_with(("invalid",)))
def test_an_invalid_example_gives_exactly_the_codes_it_names(
    tmp_path: Path, key: str, example: Example
) -> None:
    """Each ``invalid`` block gives its codes, and the prose after it explains them."""
    expected = example.blocks[0].attrs["expect"].split(",")
    outcome = run_example(key, example, tmp_path)
    assert sorted(outcome.codes) == sorted(expected), outcome.output
    message = example.blocks[0].attrs.get("message")
    if message:
        assert message in outcome.output
    prose = " ".join(block.prose for block in example.blocks)
    for code in set(expected) - {"error"}:
        assert f"`{code}`" in prose, (
            f"{example.ident}: the prose after the block does not explain {code}"
        )


@per_spec
def test_each_specification_has_a_valid_and_an_invalid_example(key: str) -> None:
    """Every specification shows at least one example of each kind."""
    kinds = {example.kind for example in examples(key, ("valid", "invalid"))}
    assert kinds == {"valid", "invalid"}


# ---------------------------------------------------------------------------
# Header, links and encoding
# ---------------------------------------------------------------------------


def project_version() -> str:
    """Return the version in ``pyproject.toml``."""
    match = re.search(
        r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.MULTILINE
    )
    assert match
    return match.group(1)


@per_spec
def test_each_header_names_okf_03_and_the_tool_version(key: str) -> None:
    """The header gives the OKF base with its full commit link, and the version of the tool."""
    head = "\n".join(read_spec(key).split("\n")[:12])
    assert OKF_URL in head
    assert "OKF 0.3" in head
    assert f"| **Tool version** | {project_version()} |" in head


def test_the_okf_link_commit_starts_with_the_one_named_by_the_bundled_copy() -> None:
    """The bundled copy names 7 characters of the commit; the specifications give all 40."""
    bundled = (ROOT / "skills" / "okf-schema" / "references" / "okf-v0.3.md").read_text(
        encoding="utf-8"
    )
    short = re.search(r"commit ([0-9a-f]{7})", bundled.split("\n", 1)[0])
    assert short
    assert len(FULL_SHA) == 40
    assert FULL_SHA.startswith(short.group(1))


def slugs(text: str) -> set[str]:
    """Return the GitHub anchors of the headings of a Markdown text."""
    found: set[str] = set()
    in_fence = False
    for line in text.split("\n"):
        if line.startswith("```"):
            in_fence = not in_fence
        elif not in_fence and line.startswith("#"):
            title = re.sub(r"[`*_]", "", line.lstrip("#").strip()).lower()
            found.add(re.sub(r"[^\w\- ]", "", title).replace(" ", "-"))
    return found


@per_spec
def test_every_relative_link_and_anchor_of_a_specification_resolves(key: str) -> None:
    """A relative link names an existing file, and an anchor names a heading of its target."""
    path = SPEC_DIR / SPECS[key]
    text = path.read_text(encoding="utf-8")
    prose = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    for target in re.findall(r"\]\(([^)\s]+)\)", prose):
        if "://" in target or target.startswith("mailto:"):
            continue
        file_part, _, anchor = target.partition("#")
        resolved = (path.parent / unquote(file_part)).resolve() if file_part else path
        assert resolved.exists(), f"{key}: {target} does not exist"
        if anchor and resolved.suffix == ".md":
            assert anchor in slugs(resolved.read_text(encoding="utf-8")), (
                f"{key}: {target} has no such heading"
            )


@per_spec
def test_a_specification_is_utf_8_with_no_bom_and_posix_line_ends(key: str) -> None:
    """The files are plain UTF-8 text with ``\\n`` line ends."""
    data = (SPEC_DIR / SPECS[key]).read_bytes()
    assert not data.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in data
    data.decode("utf-8")


@per_spec
def test_each_specification_ends_with_a_conformance_checklist_reasons_and_known_gaps(
    key: str,
) -> None:
    """The three closing sections are present, in this order."""
    headings = [line for line in read_spec(key).split("\n") if line.startswith("## ")]
    tail = [
        h
        for h in headings
        if h in {"## Conformance checklist", "## Reasons for the main choices", "## Known gaps"}
    ]
    assert tail == ["## Conformance checklist", "## Reasons for the main choices", "## Known gaps"]
    assert headings[-3:] == tail


# ---------------------------------------------------------------------------
# Known gaps
# ---------------------------------------------------------------------------


def _bundle_of(key: str, name: str, tmp_path: Path) -> tuple[Path, Example]:
    example = next(e for e in examples(key, ("gap",)) if e.name == name)
    return bundle_for(key, example, tmp_path), example


def _gap_w7(tmp_path: Path) -> None:
    bundle, example = _bundle_of("schema", "w7-block-lists", tmp_path)
    assert validate_bundle_cli("schema", bundle).codes == ["W7"]
    CliRunner().invoke(cli, ["lint", "--path", str(bundle)])
    assert "sources:\n  - id: paper\n    resource:" in (bundle / example.blocks[0].file).read_text(
        encoding="utf-8"
    )


def _gap_w13(tmp_path: Path) -> None:
    bundle, _ = _bundle_of("schema", "w13-scope-resource", tmp_path)
    assert validate_bundle_cli("schema", bundle).codes == ["W13"]


def _gap_attested_computation(tmp_path: Path) -> None:
    bundle, _ = _bundle_of("schema", "attested-computation-unchecked", tmp_path)
    assert validate_bundle_cli("schema", bundle).codes == ["W6"]


def _gap_w27_link_in_prose(tmp_path: Path) -> None:
    bundle, _ = _bundle_of("schema", "w27-link-in-prose", tmp_path)
    assert validate_bundle_cli("schema", bundle).codes == []


def _gap_w28_entries_above_first_date(tmp_path: Path) -> None:
    bundle, _ = _bundle_of("schema", "w28-entries-above-first-date", tmp_path)
    assert validate_bundle_cli("schema", bundle).codes == []


def _gap_finding_immutability(tmp_path: Path) -> None:
    bundle, example = _bundle_of("kb", "finding-immutability-unchecked", tmp_path)
    assert validate_bundle_cli("kb", bundle).codes == []
    finding = bundle / example.blocks[0].file
    finding.write_text(
        finding.read_text(encoding="utf-8").replace("two seconds", "ten seconds"), encoding="utf-8"
    )
    assert validate_bundle_cli("kb", bundle).codes == []


def _gap_superseded_status(tmp_path: Path) -> None:
    bundle, _ = _bundle_of("kb", "superseded-status-unchecked", tmp_path)
    assert validate_bundle_cli("kb", bundle).codes == []


def _gap_replaced_by_undeclared(tmp_path: Path) -> None:
    bundle, _ = _bundle_of("kb", "replaced-by-undeclared", tmp_path)
    assert validate_bundle_cli("kb", bundle).codes == []


GAPS: dict[str, dict[str, Callable[[Path], None]]] = {
    "schema": {
        "w7-block-lists": _gap_w7,
        "w13-scope-resource": _gap_w13,
        "attested-computation-unchecked": _gap_attested_computation,
        "w27-link-in-prose": _gap_w27_link_in_prose,
        "w28-entries-above-first-date": _gap_w28_entries_above_first_date,
    },
    "kb": {
        "finding-immutability-unchecked": _gap_finding_immutability,
        "superseded-status-unchecked": _gap_superseded_status,
        "replaced-by-undeclared": _gap_replaced_by_undeclared,
    },
    "rec": {},
}


@per_spec
def test_every_gap_of_a_specification_has_a_check_and_every_check_has_a_gap(key: str) -> None:
    """The gap markers of a specification and the checks of this file are the same set."""
    names = {example.name for example in examples(key, ("gap",))}
    assert names == set(GAPS[key])


def _gap_cases() -> list[tuple[str, str]]:
    return [(key, name) for key, checks in GAPS.items() for name in checks]


def gap_case(func: Callable[..., None]) -> Callable[..., None]:
    """Make one parametrized case for each known gap."""
    for key, name in reversed(_gap_cases()):
        func = Parametrization.case(name=f"{key}-{name}", key=key, gap=name)(func)
    return Parametrization.autodetect_parameters()(func)


@gap_case
def test_every_known_gap_is_still_real(tmp_path: Path, key: str, gap: str) -> None:
    """Each gap holds at this version; a gap that closes is removed from the spec and here."""
    GAPS[key][gap](tmp_path)


# ---------------------------------------------------------------------------
# OKF-schema: tables compared with the code
# ---------------------------------------------------------------------------


def _table_codes(text: str) -> set[str]:
    return set(
        re.findall(
            r"^\| `([EWI]\d+)` \| (?:error|warning|information) \|", text, flags=re.MULTILINE
        )
    )


def _codes_in_force() -> set[str]:
    """Return the codes of ``validation-codes.md`` that are not retired."""
    reference = (ROOT / "docs" / "source" / "reference" / "validation-codes.md").read_text(
        encoding="utf-8"
    )
    in_force = {
        code
        for code, title in re.findall(r"^### ([EWI]\d+): (.+)$", reference, flags=re.MULTILINE)
        if title.strip() != "Retired"
    }
    assert in_force, "no code found in validation-codes.md"
    return in_force


def test_the_findings_table_lists_the_codes_of_the_reference_and_none_that_is_retired() -> None:
    """The codes of the table are the codes of ``validation-codes.md`` that are not retired."""
    assert _table_codes(read_spec("schema")) == _codes_in_force()


# ---------------------------------------------------------------------------
# The "OKF-Schema vs. OKF Specification" page compared with OKF 0.3 and the codes
# ---------------------------------------------------------------------------


def _outside_fences(text: str) -> list[str]:
    """Return the lines of a Markdown text, with the lines of fenced blocks left empty."""
    lines: list[str] = []
    fence = ""
    for line in text.split("\n"):
        marker = re.match(r"\s*(`{3,}|~{3,})(.*)$", line)
        if fence:
            if marker and marker.group(1).startswith(fence) and not marker.group(2).strip():
                fence = ""
            lines.append("")
        elif marker:
            fence = marker.group(1)
            lines.append("")
        else:
            lines.append(line)
    return lines


def _okf_sections() -> dict[str, str]:
    """Return the text of each numbered section of OKF 0.3, its subsections included."""
    text = OKF_TEXT.read_text(encoding="utf-8")
    lines = text.split("\n")
    headings = [
        (index, len(match.group(1)), match.group(2))
        for index, line in enumerate(_outside_fences(text))
        if (match := re.match(r"(#{1,3}) (.*)", line))
    ]
    sections: dict[str, str] = {}
    for position, (start, level, title) in enumerate(headings):
        if number := re.match(r"(\d+(?:\.\d+)*)\.? ", title):
            later = (index for index, other, _ in headings[position + 1 :] if other <= level)
            sections[number.group(1)] = "\n".join(lines[start : next(later, len(lines))])
    return sections


def test_every_quotation_of_the_vs_page_is_in_the_okf_section_named_beside_it() -> None:
    """A block quotation is one extract of the section named on the line above or below it."""
    sections = _okf_sections()
    lines = _outside_fences(VS_PAGE.read_text(encoding="utf-8"))
    groups = groupby(range(len(lines)), key=lambda index: lines[index].startswith(">"))
    quotations = [list(indexes) for quoted, indexes in groups if quoted]
    assert quotations, "no quotation found on the page"
    for indexes in quotations:
        first, last = indexes[0], indexes[-1]
        beside = "\n".join(lines[first - 1 : first] + lines[last + 1 : last + 2])
        named = re.findall(r"OKF 0\.3 §(\d+(?:\.\d+)*)", beside)
        assert len(named) == 1, f"line {first + 1}: name one section beside the quotation"
        quotation = " ".join(" ".join(lines[index][1:] for index in indexes).split())
        section = " ".join(sections[named[0]].split())
        assert quotation in section, f"line {first + 1}: not the text of §{named[0]}"


def test_every_section_number_of_the_vs_page_is_a_section_of_okf() -> None:
    """Each ``§`` of the page is followed by the number of a section of OKF 0.3."""
    page = VS_PAGE.read_text(encoding="utf-8")
    numbers = re.findall(r"§(\d+(?:\.\d+)*)", page)
    assert numbers and len(numbers) == page.count("§")
    assert set(numbers) - set(_okf_sections()) == set()


def _level_two_section(text: str, title: str) -> str:
    """Return the body of the level-2 section that has this title."""
    found = re.search(
        rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", text, flags=re.MULTILINE | re.DOTALL
    )
    assert found, f"no section {title!r}"
    return found.group(1)


def test_the_vs_page_sorts_every_code_in_force_into_one_group() -> None:
    """The three groups of the page hold each code once, and the specification agrees."""
    page = _level_two_section(VS_PAGE.read_text(encoding="utf-8"), "Rules stricter than OKF 0.3")
    stricter = re.findall(r"^\| ([EWI]\d+) \|", page, flags=re.MULTILINE)
    others: list[str] = []
    for label in ("Follow OKF 0.3", "About the tool's own features or arguments, not about OKF"):
        group = re.search(
            rf"^\*\*{label}\*\*:(.+?)(?:\n\n|\Z)", page, flags=re.MULTILINE | re.DOTALL
        )
        assert group, f"no group {label!r}"
        others += re.findall(r"\b[EWI]\d+\b", group.group(1))
    assert sorted(stricter + others) == sorted(_codes_in_force())
    spec = _level_two_section(read_spec("schema"), "Where okf-schema is stricter than OKF 0.3")
    assert sorted(re.findall(r"^- `([EWI]\d+)`", spec, flags=re.MULTILINE)) == sorted(stricter)


def test_the_x_okf_link_values_are_the_ones_of_the_code() -> None:
    """The resolutions and the syntaxes of the specification are the ones that the checker knows."""
    text = read_spec("schema")
    resolutions = re.search(r"^\| `resolution` \| (.+) \|$", text, flags=re.MULTILINE)
    syntaxes = re.search(r"^\| `syntax` \| (.+) \|$", text, flags=re.MULTILINE)
    assert resolutions and syntaxes
    assert set(re.findall(r"`([a-z-]+)`", resolutions.group(1))) == set(
        file_links_module.RESOLUTIONS
    )
    assert set(re.findall(r"`([a-z-]+)`", syntaxes.group(1))) == set(file_links_module.SYNTAXES)


def _write_note(path: Path, extra: str = "") -> None:
    """Write a note and, when its folder has an ``index.md``, the entry of the note in it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\ntype: note\ntitle: T\ndescription: D\n{extra}---\n\n# T\n", encoding="utf-8"
    )
    index = path.parent / "index.md"
    if index.exists():
        with index.open("a", encoding="utf-8") as stream:
            stream.write(f"\n- [{path.stem}]({path.name})\n")


def _schema_bundle(tmp_path: Path, version: str = "0.3") -> Path:
    bundle = tmp_path / "bundle"
    (bundle / "_schema").mkdir(parents=True)
    (bundle / "_schema" / "note.schema.yaml").write_text(
        "type: object\nproperties:\n  type: {const: note}\n", encoding="utf-8"
    )
    (bundle / "index.md").write_text(
        f'---\nokf_version: "{version}"\n---\n\n# Bundle\n', encoding="utf-8"
    )
    return bundle


def test_an_unknown_okf_version_gives_w24_once_for_the_whole_bundle(tmp_path: Path) -> None:
    """``okf_version: "1.0"`` is read as 0.3 and warned about once, not once for each file."""
    bundle = _schema_bundle(tmp_path, "1.0")
    for name in ("a.md", "b.md", "c.md"):
        _write_note(bundle / name, "generated: {at: '2026-01-01T00:00:00Z', by: human:ann}\n")
    outcome = validate_bundle_cli("schema", bundle)
    assert outcome.codes.count("W24") == 1, outcome.output


def test_w3_and_w22_are_two_findings(tmp_path: Path) -> None:
    """A missing ``at`` gives W3 and a missing ``by`` gives W22, never the other one."""
    bundle = _schema_bundle(tmp_path)
    _write_note(bundle / "no-at.md", "generated: {by: human:ann}\n")
    _write_note(bundle / "no-by.md", "generated: {at: '2026-01-01T00:00:00Z'}\n")
    outcome = validate_bundle_cli("schema", bundle)
    assert sorted(outcome.codes) == ["W22", "W3"], outcome.output


def test_lint_reports_the_findings_that_validate_reports_once_it_has_made_its_fixes(
    tmp_path: Path,
) -> None:
    """``lint`` fixes the style (W7) and prints what is left, as ``validate`` does next."""
    bundle = _schema_bundle(tmp_path)
    _write_note(bundle / "a.md", "tags:\n  - x\n  - y\n")
    assert "W7" in validate_bundle_cli("schema", bundle).codes
    linted = CliRunner().invoke(cli, ["lint", "--path", str(bundle)])
    assert linted.exit_code in (0, 1), linted.output
    after = validate_bundle_cli("schema", bundle)
    assert "W7" not in after.codes
    assert sorted(FINDING.findall(linted.output)) == sorted(after.codes), linted.output


# ---------------------------------------------------------------------------
# The bundle boundary
# ---------------------------------------------------------------------------

BOUNDARY_KINDS = ("markdown-file", "dir-with-markdown", "schema-dir")
BOUNDARY_COMMANDS = {
    "validate": ["validate", "--path", "{b}"],
    "validate-strict": ["validate", "--strict", "--path", "{b}"],
    "list": ["list", "--path", "{b}"],
    "index": ["index", "--path", "{b}"],
    "backlinks": ["backlinks", "--path", "{b}", "a.md"],
    "lint": ["lint", "--path", "{b}"],
    "lint-check": ["lint", "--check", "--path", "{b}"],
    "stats": ["stats", "--path", "{b}"],
    "kb-update": ["kb", "update", "{b}"],
    "kb-validate": ["kb", "validate", "{b}"],
    "kb-search": ["kb", "search", "x", "{b}"],
    "kb-get": ["kb", "get", "a", "{b}"],
    "kb-read": ["kb", "read", "concepts", "{b}"],
    "kb-query": ["kb", "query", "type == x", "{b}"],
}
SHORT_REFUSAL = "Error: Concept path is outside the bundle: "
FULL_SUFFIX = "Copy the content into the bundle, or remove the link."


def boundary_case(func: Callable[..., None]) -> Callable[..., None]:
    """Make one parametrized case for each ``(link kind, command)``."""
    for kind in reversed(BOUNDARY_KINDS):
        for command in reversed(list(BOUNDARY_COMMANDS)):
            func = Parametrization.case(name=f"{kind}-{command}", kind=kind, command=command)(func)
    return Parametrization.autodetect_parameters()(func)


@boundary_case
def test_a_link_that_leaves_the_bundle_is_refused_with_exit_2_and_nothing_is_written(
    tmp_path: Path, kind: str, command: str
) -> None:
    """A link to the outside (file, directory, ``_schema/``) gives the message and exit 2."""
    bundle, outside, link = _bundle_with_kind(tmp_path, kind)
    before, outside_before = _snapshot(bundle), _snapshot(outside)
    args = [part.replace("{b}", str(bundle)) for part in BOUNDARY_COMMANDS[command]]
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 2, result.output
    assert f"{SHORT_REFUSAL}{link} (bundle: {bundle}). {FULL_SUFFIX}" in result.output.replace(
        "\n", " "
    )
    assert FINDING.findall(result.output) == []
    assert "Traceback" not in result.output
    assert _snapshot(bundle) == before
    assert _snapshot(outside) == outside_before


API_CALLS: dict[str, Callable[[Path], object]] = {
    "validate_bundle": api.validate_bundle,
    "list_bundle": api.list_bundle,
    "graph_bundle": api.graph_bundle,
    "search_bundle": lambda bundle: api.search_bundle(bundle, "x"),
    "format_bundle": api.format_bundle,
    "lint_bundle": api.lint_bundle,
    "index_bundle": api.index_bundle,
    "backlinks_bundle": lambda bundle: api.backlinks_bundle(bundle, ["a.md"]),
    "stats_bundle": api.stats_bundle,
    "update_bundle": api.update_bundle,
}


def api_case(func: Callable[..., None]) -> Callable[..., None]:
    """Make one parametrized case for each API function the specification names."""
    for name in reversed(list(API_CALLS)):
        func = Parametrization.case(name=name, function=name)(func)
    return Parametrization.autodetect_parameters()(func)


@api_case
def test_the_api_raises_the_boundary_error_which_is_a_file_not_found_error(
    tmp_path: Path, function: str
) -> None:
    """The ten functions that the specification names raise ``BundleBoundaryError``."""
    bundle, _outside, _link = _bundle_with_kind(tmp_path, "dir-with-markdown")
    with pytest.raises(FileNotFoundError) as caught:
        API_CALLS[function](bundle)
    assert isinstance(caught.value, utils_module.BundleBoundaryError)


def test_the_specification_names_the_ten_api_functions_that_are_tested() -> None:
    """The list in the specification and the list of the test are the same."""
    section = read_spec("schema").split("## The bundle boundary", 1)[1].split("## Exit codes", 1)[0]
    item = next(line for line in section.split("\n\n") if "In the Python API" in line)
    assert set(re.findall(r"`(\w+_bundle)`", item)) == set(API_CALLS)


def test_show_and_trust_refuse_a_concept_reached_through_a_link_with_the_shorter_message(
    tmp_path: Path,
) -> None:
    """The two commands that read one concept do not add the advice."""
    bundle, _outside, link = _bundle_with_kind(tmp_path, "dir-with-markdown")
    for command in ("show", "trust"):
        result = CliRunner().invoke(cli, [command, "--path", str(bundle), f"{link}/secret"])
        assert result.exit_code == 2, result.output
        assert f"{SHORT_REFUSAL}{link}/secret (bundle: {bundle})" in result.output
        assert FULL_SUFFIX not in result.output


def test_a_link_whose_target_is_inside_the_bundle_is_accepted(tmp_path: Path) -> None:
    """Only a link that leaves the bundle is refused."""
    bundle = _schema_bundle(tmp_path)
    _write_note(
        bundle / "real" / "a.md", "generated: {at: '2026-01-01T00:00:00Z', by: human:ann}\n"
    )
    _make_link(bundle / "alias", bundle / "real")
    assert validate_bundle_cli("schema", bundle).exit_code == 0


# ---------------------------------------------------------------------------
# OKF-KB: tables compared with the schemas
# ---------------------------------------------------------------------------


def _load_schema(name: str) -> dict:
    from ruamel.yaml import YAML

    return YAML(typ="safe").load((KB_SCHEMAS / f"{name}.schema.yaml").read_text(encoding="utf-8"))


def _kb_rows() -> dict[str, list[str]]:
    rows: dict[str, list[str]] = {}
    for line in read_spec("kb").split("\n"):
        match = re.match(r"^\| `(\w+)` \| `([\w]+)/` \| (.+) \| (.+) \| (.+) \|$", line)
        if match:
            rows[match.group(1)] = list(match.groups()[1:])
    return rows


def _names(cell: str) -> set[str]:
    return set(re.findall(r"`(\w+)`", cell))


def kb_type_case(func: Callable[..., None]) -> Callable[..., None]:
    """Make one parametrized case for each type of the table."""
    for name in sorted(_kb_rows(), reverse=True):
        func = Parametrization.case(name=name, type_name=name)(func)
    return Parametrization.autodetect_parameters()(func)


def test_the_kb_table_has_the_nine_types_of_the_schemas() -> None:
    """One row for each schema file of the knowledge base, except ``Base``."""
    files = {path.name.removesuffix(".schema.yaml") for path in KB_SCHEMAS.glob("*.schema.yaml")}
    assert set(_kb_rows()) == files - {"Base"}


def test_the_base_schema_requires_type_title_and_description() -> None:
    """The three fields that the table leaves out of each row."""
    assert set(_load_schema("Base")["required"]) == {"type", "title", "description"}


@kb_type_case
def test_the_kb_table_row_of_a_type_is_what_its_schema_declares(type_name: str) -> None:
    """Folder, own required fields, ``kb_status`` values and other fields of one type."""
    folder, required, status, other = _kb_rows()[type_name]
    own = _load_schema(type_name)["allOf"][1]
    properties = set(own["properties"])
    required_own = set(own.get("required", [])) - {"type"}
    status_enum = set(own["properties"].get("kb_status", {}).get("enum", []))
    assert required_own == _names(required)
    assert status_enum == _names(status)
    assert properties - {"type", "kb_status"} - required_own == _names(other)
    assert folder in (type_name.lower() + "s", "hypotheses", "reference")


# ---------------------------------------------------------------------------
# OKF-REC
# ---------------------------------------------------------------------------


def _rec_project(tmp_path: Path, mode: str | None = None, example: str | None = None) -> Path:
    """Create a requirements project, with the fixtures of the specification and an example."""
    root = tmp_path / "requirements"
    assert CliRunner().invoke(okfreq, ["init", str(root)]).exit_code == 0
    blocks = [b for b in parse_blocks(read_spec("rec")) if b.kind == "fixture"]
    if example:
        blocks += [b for b in parse_blocks(read_spec("rec")) if b.name == example]
    write_files(root, blocks)
    if mode:
        config = root / "config.yml"
        config.write_text(
            re.sub(
                r"strs_test_coverage_mode: \S+",
                f"strs_test_coverage_mode: {mode}",
                config.read_text("utf-8"),
            ),
            encoding="utf-8",
        )
    return root


def _frontmatter(text: str) -> dict:
    from ruamel.yaml import YAML

    return YAML(typ="safe").load(text.split("---\n")[1])


def _rec_schema(root: Path, name: str) -> dict:
    from ruamel.yaml import YAML

    return YAML(typ="safe").load(
        (root / "tiers" / "_schema" / f"{name}.schema.yaml").read_text(encoding="utf-8")
    )


def test_every_field_of_the_schemas_is_in_the_fields_table(tmp_path: Path) -> None:
    """A property of the base, StRS or SwRS schema of a new project is named in the table."""
    root = _rec_project(tmp_path)
    table = "\n".join(line for line in read_spec("rec").split("\n") if line.startswith("| `"))
    named = set(re.findall(r"`(\w+)`", table))
    declared: set[str] = set()
    for name in ("base", "strs", "swrs"):
        schema = _rec_schema(root, name)
        declared |= set(schema.get("properties", {}))
        for part in schema.get("allOf", []):
            declared |= set(part.get("properties", {}))
    assert declared - named == set()


def test_the_lifecycle_values_and_the_projection_are_the_ones_of_the_schema(tmp_path: Path) -> None:
    """The five states and the ``status`` that each one projects to."""
    prop = _rec_schema(_rec_project(tmp_path), "base")["properties"]["req_lifecycle"]
    section = read_spec("rec").split("## Lifecycle", 1)[1].split("## Replacement", 1)[0]
    rows = re.findall(r"^\| `(\w+)` \| `(\w+)` \|", section, flags=re.MULTILINE)
    assert [state for state, _ in rows] == prop["enum"]
    assert dict(rows) == prop["x-okf-status-projection"]


def test_the_generated_fields_and_the_marker_keywords_are_the_ones_of_a_new_project(
    tmp_path: Path,
) -> None:
    """The specification names the keywords and the generated fields that ``okfreq init`` writes."""
    from ruamel.yaml import YAML

    config = YAML(typ="safe").load(
        (_rec_project(tmp_path) / "config.yml").read_text(encoding="utf-8")
    )
    text = read_spec("rec")
    for keyword in config["markers"].values():
        if keyword.startswith("@"):
            assert f"`{keyword}" in text
    generated = {
        row[0]
        for row in re.findall(r"^\| `(\w+)`(?:, `(\w+)`)* \|.*\| (?:generated|tool) \|", text, re.M)
    }
    generated |= set(re.findall(r"^\| `(\w+)` \| \w+ \| generated \|", text, flags=re.MULTILINE))
    assert generated <= set(config["generated_fields"]) | {"status", "verified"}
    assert set(config["generated_fields"]) - {"default_owner_email"} <= set(
        re.findall(r"`(\w+)`", text)
    )


def test_the_three_coverage_modes_are_the_ones_of_the_code() -> None:
    """The mode table names the modes that ``config.yml`` accepts."""
    from okf_schema.okfreq import core

    section = read_spec("rec").split("## Coverage modes", 1)[1].split("## Report", 1)[0]
    assert set(re.findall(r"^\| `([a-z-]+)`", section, flags=re.MULTILINE)) == set(
        core.STRS_TEST_COVERAGE_MODES
    )


def test_the_replacement_example_is_what_okfreq_supersede_writes(tmp_path: Path) -> None:
    """Run the command on the draft files of the example and compare the five fields."""
    shown = {
        b.attrs["file"]: _frontmatter(b.text)
        for b in parse_blocks(read_spec("rec"))
        if b.name == "replacement"
    }
    root = _rec_project(tmp_path, example="replacement")
    for name in shown:
        path = root / name
        path.write_text(
            re.sub(
                r"^(superseded_by|replaced_by|supersedes):.*\n",
                "",
                path.read_text("utf-8"),
                flags=re.MULTILINE,
            )
            .replace("req_lifecycle: superseded", "req_lifecycle: draft")
            .replace("status: deprecated", "status: draft"),
            encoding="utf-8",
        )
    runner = CliRunner()
    done = runner.invoke(
        okfreq,
        [
            "supersede",
            "SwRS-demo-001",
            "SwRS-demo-002",
            "SwRS-demo-003",
            "--path",
            str(root),
            "--yes",
        ],
    )
    assert done.exit_code == 0, done.output
    assert runner.invoke(okfreq, ["update-coverage", str(root)]).exit_code == 0
    for name, expected in shown.items():
        written = _frontmatter((root / name).read_text(encoding="utf-8"))
        for key in ("req_lifecycle", "status", "superseded_by", "replaced_by", "supersedes"):
            assert written.get(key) == expected.get(key), (name, key)
    assert runner.invoke(okfreq, ["validate", str(root)]).exit_code == 0


SWRS_WITH_SCENARIOS = """---
type: SwRS
id: SwRS-demo-002
uuid: 22222222-2222-4222-8222-222222222222
title: Write CSV
description: The service SHALL write the selected rows as CSV.
project: demo
scope: default
req_lifecycle: draft
status: draft
origin: native
tier: SwRS
derives_from: [StRS-demo-001]
annotation_exemption: false
scenarios:
  - {id: S1, title: Rows}
  - {id: S2, title: No rows}
---

## Write CSV
"""


def _scan_project(tmp_path: Path, test_marker: str, test_file: str = "tests/test_csv.py") -> Path:
    root = _rec_project(tmp_path, mode="linked-swrs-and-acceptance-paths")
    write_files(
        root,
        [
            Block(
                "fixture",
                "swrs",
                {"file": "tiers/swrs/SwRS-demo-002.md"},
                SWRS_WITH_SCENARIOS,
                "",
                0,
            )
        ],
    )
    # The scopes of a new project name ``src`` and ``tests`` beside the requirements folder.
    return _with_files(
        root, {"src/csv.py": "# @implements_req SwRS-demo-002\n", test_file: test_marker}
    )


def _with_files(root: Path, files: dict[str, str]) -> Path:
    project = root.parent
    for name, text in files.items():
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return root


def test_in_the_acceptance_mode_a_marker_without_a_fragment_is_an_error(tmp_path: Path) -> None:
    """A SwRS that declares scenarios needs a ``#S<n>`` fragment on each ``@tests_req``."""
    root = _scan_project(tmp_path, "# @tests_req SwRS-demo-002\n")
    result = CliRunner().invoke(okfreq, ["validate", str(root)])
    assert result.exit_code == 1, result.output
    assert "has no scenario fragment" in result.output


def test_in_the_acceptance_mode_an_undeclared_fragment_is_an_error(tmp_path: Path) -> None:
    """The fragment must name a declared scenario."""
    root = _scan_project(tmp_path, "# @tests_req SwRS-demo-002#S9\n")
    result = CliRunner().invoke(okfreq, ["validate", str(root)])
    assert result.exit_code == 1, result.output
    assert "names no declared scenario" in result.output


def test_in_the_acceptance_mode_accepts_req_on_a_swrs_is_an_error(tmp_path: Path) -> None:
    """``@accepts_req`` names a StRS path, never a SwRS."""
    root = _scan_project(
        tmp_path,
        "# @tests_req SwRS-demo-002#S1\n# @tests_req SwRS-demo-002#S2\n"
        "# @accepts_req SwRS-demo-002#S1\n",
    )
    result = CliRunner().invoke(okfreq, ["validate", str(root)])
    assert result.exit_code == 1, result.output
    assert "Never present" in result.output


def test_in_the_acceptance_mode_a_covered_swrs_links_its_files_and_the_strs_gets_w003_and_w004(
    tmp_path: Path,
) -> None:
    """Fragments make the markers count; the StRS then gets W003 and W004."""
    root = _scan_project(tmp_path, "# @tests_req SwRS-demo-002#S1\n# @tests_req SwRS-demo-002#S2\n")
    runner = CliRunner()
    assert runner.invoke(okfreq, ["update-coverage", str(root)]).exit_code == 0
    written = _frontmatter(
        (root / "tiers" / "swrs" / "SwRS-demo-002.md").read_text(encoding="utf-8")
    )
    assert written["tested_in_files"] == ["tests/test_csv.py"]
    assert written["implemented_in_files"] == ["src/csv.py"]
    result = runner.invoke(okfreq, ["validate", str(root)])
    assert result.exit_code == 0, result.output
    assert "W003" in result.output and "W004" in result.output


def test_two_tests_of_one_path_in_one_file_are_listed_once(tmp_path: Path) -> None:
    """The ``tested_in_files`` list names a file once, however many markers it holds."""
    root = _scan_project(
        tmp_path,
        "# @tests_req SwRS-demo-002#S1\n# @tests_req SwRS-demo-002#S1\n"
        "# @tests_req SwRS-demo-002#S2\n",
    )
    assert CliRunner().invoke(okfreq, ["update-coverage", str(root)]).exit_code == 0
    written = _frontmatter(
        (root / "tiers" / "swrs" / "SwRS-demo-002.md").read_text(encoding="utf-8")
    )
    assert written["tested_in_files"] == ["tests/test_csv.py"]


def test_the_report_has_the_format_version_and_does_not_collect_execution_evidence(
    tmp_path: Path,
) -> None:
    """``format_version`` is 3 and the evidence is ``not_collected``."""
    import json

    root = _scan_project(tmp_path, "# @tests_req SwRS-demo-002#S1\n# @tests_req SwRS-demo-002#S2\n")
    out = tmp_path / "report.json"
    result = CliRunner().invoke(okfreq, ["generate-report", str(root), "--output-json", str(out)])
    assert result.exit_code == 0, result.output
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["report_format"] == "okfreq-requirements-report"
    assert report["format_version"] == 3
    assert "not_collected" in out.read_text(encoding="utf-8")


def test_the_okfreq_boundary_rows_of_the_specification_hold(tmp_path: Path) -> None:
    """Every command of the table refuses the link and gives 2; without the link, 1 again."""
    from tests.test_okfreq_boundary import OKFREQ_COMMANDS, _remove_link, _requirements_with_link

    section = read_spec("rec").split("## The bundle boundary", 1)[1].split("\n## ", 1)[0]
    rows = [line for line in section.split("\n") if line.startswith("| `")]
    assert len(rows) == 1
    names, behaviour = rows[0].strip("|").split("|")
    assert "exits with 2" in behaviour
    commands = [name.removeprefix("okfreq ") for name in re.findall(r"`([^`]+)`", names)]
    # The plain invocation of each command: the other entries repeat a command with options.
    plain = {key.replace("new-", "new "): args for key, args in OKFREQ_COMMANDS.items()}
    assert len(commands) == 16
    assert set(commands) == {
        " ".join(args[: 2 if args[0] == "new" else 1]) for args in plain.values()
    }

    root, link = _requirements_with_link(tmp_path)
    runner = CliRunner()
    swrs = next((root / "tiers" / "swrs").glob("SwRS-*.md"))
    swrs.write_text(
        swrs.read_text(encoding="utf-8").replace("req_lifecycle: proposed", "req_lifecycle: nope"),
        encoding="utf-8",
    )
    tiers = root / "tiers"
    refusal = SHORT_REFUSAL.removeprefix("Error: ")
    message = f"{tiers}: {refusal}swrs/leak (bundle: {tiers}). {FULL_SUFFIX}"
    assert message.replace(str(tiers), "TIERS").replace("swrs/leak", "PATH") in section
    for command in commands:
        result = runner.invoke(okfreq, [arg.replace("{r}", str(root)) for arg in plain[command]])
        assert result.exit_code == 2, result.output
        assert result.stderr == f"Error: {message}\n"

    _remove_link(link)
    assert runner.invoke(okfreq, ["validate", str(root)]).exit_code == 1


# ---------------------------------------------------------------------------
# The human pages of docs/source/specifications
# ---------------------------------------------------------------------------


def read_page(key: str) -> str:
    """Return the text of the human page of a specification."""
    return (PAGE_DIR / SPECS[key]).read_text(encoding="utf-8")


def page_examples(key: str, kinds: tuple[str, ...]) -> list[Example]:
    """Return the examples of the given kinds on a human page."""
    found: dict[tuple[str, str], Example] = {}
    for block in parse_blocks(read_page(key)):
        if block.kind in kinds:
            found.setdefault(
                (block.kind, block.name), Example(block.kind, block.name)
            ).blocks.append(block)
    return list(found.values())


def page_cases(
    kinds: tuple[str, ...],
) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Return a decorator that makes one case for each example of a human page."""
    items = [(key, example) for key in SPECS for example in page_examples(key, kinds)]
    return cases(items)


def per_page(func: Callable[..., None]) -> Callable[..., None]:
    """Make one parametrized case for each human page."""
    return per_spec(func)


def _rec_page_project(tmp_path: Path, example: Example) -> tuple[Path, Path]:
    """Create the project of a REC page example; paths of the page start at the project."""
    project = tmp_path / "project"
    project.mkdir()
    root = project / "requirements"
    assert CliRunner().invoke(okfreq, ["init", str(root)]).exit_code == 0
    mode = example.blocks[0].attrs.get("mode")
    if mode:
        config = root / "config.yml"
        config.write_text(
            re.sub(
                r"strs_test_coverage_mode: \S+",
                f"strs_test_coverage_mode: {mode}",
                config.read_text("utf-8"),
            ),
            encoding="utf-8",
        )
    else:
        write_files(project, [b for b in parse_blocks(read_page("rec")) if b.kind == "fixture"])
    write_files(project, example.blocks)
    return project, root


def run_page_example(key: str, example: Example, tmp_path: Path) -> Outcome:
    """Run an example of a human page with the tool it teaches."""
    if key == "rec":
        _, root = _rec_page_project(tmp_path, example)
        result = CliRunner().invoke(okfreq, ["validate", str(root)])
        codes = re.findall(r"\b(W00\d)\b", result.output)
        codes += ["error"] * len(re.findall(r"^Error:", result.output, flags=re.MULTILINE))
        return Outcome(result.exit_code, codes, result.output)
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    if key == "kb":
        shutil.copytree(KB_SCHEMAS, bundle / "_schema")
    write_files(bundle, [b for b in parse_blocks(read_page(key)) if b.kind == "fixture"])
    write_files(bundle, example.blocks)
    add_indexes(bundle)
    return validate_bundle_cli(key, bundle)


@page_cases(("valid",))
def test_a_valid_example_of_a_page_gives_no_error_and_no_warning(
    tmp_path: Path, key: str, example: Example
) -> None:
    """Each ``valid`` block of a human page is accepted by its tool."""
    outcome = run_page_example(key, example, tmp_path)
    assert outcome.exit_code == 0, outcome.output
    assert outcome.codes == [], outcome.output


@page_cases(("invalid",))
def test_an_invalid_example_of_a_page_gives_the_finding_it_names(
    tmp_path: Path, key: str, example: Example
) -> None:
    """Each ``invalid`` block of a page gives its codes and, if named, its message."""
    expected = example.blocks[0].attrs["expect"].split(",")
    outcome = run_page_example(key, example, tmp_path)
    assert sorted(outcome.codes) == sorted(expected), outcome.output
    message = example.blocks[0].attrs.get("message")
    if message:
        assert message in outcome.output
    lines = read_page(key).split("\n")
    before = " ".join(lines[max(example.blocks[0].line - 8, 0) : example.blocks[0].line])
    prose = before + " " + " ".join(block.prose for block in example.blocks)
    for code in set(expected) - {"error"}:
        assert f"`{code}`" in prose, f"{example.ident}: the page does not explain {code}"


@per_page
def test_each_page_has_a_valid_and_an_invalid_example(key: str) -> None:
    """Every human page shows an example that works and one that fails."""
    kinds = {example.kind for example in page_examples(key, ("valid", "invalid"))}
    assert kinds == {"valid", "invalid"}


def test_the_lint_example_of_the_schema_page_is_what_lint_writes(tmp_path: Path) -> None:
    """``okf-schema lint`` turns the page file before into the file after, then changes nothing."""
    before = page_examples("schema", ("lint-in",))[0].blocks[0]
    after = page_examples("schema", ("lint-out",))[0].blocks[0]
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    write_files(bundle, [b for b in parse_blocks(read_page("schema")) if b.kind == "fixture"])
    write_files(bundle, [before])
    add_indexes(bundle)
    runner = CliRunner()
    result = runner.invoke(cli, ["lint", "--path", str(bundle)])
    assert result.exit_code == 0, result.output
    written = (bundle / before.file).read_text(encoding="utf-8")
    assert written == after.text
    again = runner.invoke(cli, ["lint", "--path", str(bundle)])
    assert again.exit_code == 0, again.output
    assert (bundle / before.file).read_text(encoding="utf-8") == after.text


def _tracing_project(tmp_path: Path) -> tuple[Path, Path]:
    example = next(e for e in page_examples("rec", ("valid",)) if e.name == "tracing")
    return _rec_page_project(tmp_path, example)


def test_the_tracing_walkthrough_gives_the_links_and_the_summary_the_page_shows(
    tmp_path: Path,
) -> None:
    """Follow the feature: update, validate, trace and report give what the page prints."""
    import json

    project, root = _tracing_project(tmp_path)
    runner = CliRunner()
    assert runner.invoke(okfreq, ["update-coverage", str(root)]).exit_code == 0
    result = runner.invoke(okfreq, ["validate", str(root)])
    assert result.exit_code == 0, result.output
    assert "2 requirements, 0 errors, 0 warnings" in result.output
    swrs = _frontmatter((root / "tiers/swrs/SwRS-default-001.md").read_text(encoding="utf-8"))
    assert swrs["implemented_in_files"] == ["src/export.py"]
    assert swrs["tested_in_files"] == ["tests/test_csv.py"]
    strs = _frontmatter((root / "tiers/strs/StRS-default-001.md").read_text(encoding="utf-8"))
    assert strs["accepted_in_files"] == ["tests/test_acceptance.py"]
    traced = runner.invoke(okfreq, ["trace", str(root), "--json"])
    assert traced.exit_code == 0, traced.output
    shown = json.loads(next(b for b in parse_blocks(read_page("rec")) if b.kind == "json").text)
    actual = json.loads(traced.output)["scenario_markers"]
    assert sorted(actual, key=lambda m: m["file"]) == sorted(shown, key=lambda m: m["file"])
    report = project / "report.json"
    summary = project / "summary.md"
    made = runner.invoke(
        okfreq,
        [
            "generate-report",
            str(root),
            "--output-json",
            str(report),
            "--output-summary-md",
            str(summary),
        ],
    )
    assert made.exit_code == 0, made.output
    assert "StRS paths: tested 1/1, accepted 1/1" in summary.read_text(encoding="utf-8")
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["execution_evidence"]["status"] == "not_collected"


def _text_blocks(text: str) -> list[str]:
    return re.findall(r"```text\n(.*?)```", text, flags=re.DOTALL)


def test_a_missing_acceptance_test_gives_the_w004_of_the_page(tmp_path: Path) -> None:
    """Without ``tests/test_acceptance.py`` the stakeholder path is not accepted."""
    project, root = _tracing_project(tmp_path)
    runner = CliRunner()
    assert runner.invoke(okfreq, ["update-coverage", str(root)]).exit_code == 0
    (project / "tests" / "test_acceptance.py").unlink()
    result = runner.invoke(okfreq, ["validate", str(root)])
    assert result.exit_code == 0, result.output
    shown = next(t for t in _text_blocks(read_page("rec")) if t.startswith("W004"))
    message = shown.strip().split(": ", 1)[1].removesuffix(" ...")
    assert "W004" in result.output
    assert " ".join(message.split()) in " ".join(result.output.split())
    summary = project / "summary.md"
    made = runner.invoke(
        okfreq, ["generate-report", str(root), "--output-summary-md", str(summary)]
    )
    assert made.exit_code == 0, made.output
    assert "StRS paths: tested 1/1, accepted 0/1" in summary.read_text(encoding="utf-8")


def test_a_marker_without_a_fragment_gives_the_error_of_the_page(tmp_path: Path) -> None:
    """Dropping ``#S1`` from ``tests/test_csv.py`` is an error and exit 1."""
    project, root = _tracing_project(tmp_path)
    (project / "tests" / "test_csv.py").write_text(
        "# @tests_req SwRS-default-001\n", encoding="utf-8"
    )
    result = CliRunner().invoke(okfreq, ["validate", str(root)])
    assert result.exit_code == 1, result.output
    shown = next(t for t in _text_blocks(read_page("rec")) if t.startswith("Error:"))
    expected = " ".join(shown.split())
    assert expected.replace("Error: tests/", "tests/") in " ".join(result.output.split())


# ---------------------------------------------------------------------------
# Links, structure and navigation of the pages (and of the specifications)
# ---------------------------------------------------------------------------


@per_page
def test_every_relative_link_and_anchor_of_a_page_resolves(key: str) -> None:
    """A relative link of a page names an existing file and, if given, a heading of it."""
    path = PAGE_DIR / SPECS[key]
    prose = re.sub(r"```.*?```", "", path.read_text(encoding="utf-8"), flags=re.DOTALL)
    for target in re.findall(r"\]\(([^)\s]+)\)", prose):
        if "://" in target or target.startswith("mailto:"):
            continue
        file_part, _, anchor = target.partition("#")
        resolved = (path.parent / unquote(file_part)).resolve() if file_part else path
        assert resolved.exists(), f"{key}: {target} does not exist"
        if anchor and resolved.suffix == ".md":
            assert anchor in slugs(resolved.read_text(encoding="utf-8")), f"{key}: {target}"


def test_the_index_page_resolves_its_links() -> None:
    """The index of the pages links only to files that exist."""
    path = PAGE_DIR / "index.md"
    prose = re.sub(r"```.*?```", "", path.read_text(encoding="utf-8"), flags=re.DOTALL)
    for target in re.findall(r"\]\(([^)\s]+)\)", prose):
        if "://" in target:
            continue
        assert (path.parent / unquote(target.partition("#")[0])).exists(), target


def _spec_urls(paths: list[Path]) -> list[tuple[Path, str]]:
    found = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        found += [(path, url) for url in re.findall(re.escape(SPEC_URL) + r"[^\s)>`#]*", text)]
    return found


def test_every_link_to_a_specification_from_a_page_or_the_readme_names_an_existing_file() -> None:
    """A GitHub link to ``docs/spec`` ends with the name of a file that exists."""
    pages = sorted(PAGE_DIR.glob("*.md")) + [ROOT / "README.md"]
    links = _spec_urls(pages)
    assert links
    for path, url in links:
        assert (SPEC_DIR / url.removeprefix(SPEC_URL)).is_file(), f"{path.name}: {url}"
    named = {url.removeprefix(SPEC_URL) for _, url in links}
    assert set(SPECS.values()) <= named


def test_every_okf_text_link_holds_the_full_commit() -> None:
    """In the specifications and the pages, each link to the OKF text is pinned to 40 hex digits."""
    paths = sorted(SPEC_DIR.glob("*.md")) + sorted(PAGE_DIR.glob("*.md"))
    pattern = re.compile(r"github\.com/open-knowledge-format/open-knowledge-format[^\s)>`\"]*")
    seen = 0
    for path in paths:
        for link in pattern.findall(path.read_text(encoding="utf-8")):
            seen += 1
            assert f"/blob/{FULL_SHA}/" in link, f"{path.name}: {link}"
    assert seen >= len(SPECS)


def test_the_pages_are_in_the_toctree_and_the_home_page_has_a_card() -> None:
    """The home page lists the index, and the index lists the three pages."""
    home = (ROOT / "docs" / "source" / "index.md").read_text(encoding="utf-8")
    assert re.search(r"^Specifications <specifications/index>$", home, flags=re.MULTILINE)
    assert ":link: specifications/index" in home
    index = (PAGE_DIR / "index.md").read_text(encoding="utf-8")
    toctree = re.search(r"```\{toctree\}.*?```", index, flags=re.DOTALL)
    assert toctree
    for name in SPECS.values():
        assert re.search(rf"^{re.escape(name[:-3])}$", toctree.group(0), flags=re.MULTILINE)


def test_the_readme_links_the_specifications_and_their_pages() -> None:
    """The README routes readers to the three specifications and to the pages."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for name in SPECS.values():
        assert f"docs/spec/{name}" in readme
    assert "docs/source/specifications/index.md" in readme


@per_page
def test_a_page_opens_with_why_and_ends_with_where_next(key: str) -> None:
    """Order of the pages: why first, then the presentation, and where to go next last."""
    headings = [
        line[3:].strip()
        for line in re.sub(r"```.*?```", "", read_page(key), flags=re.DOTALL).split("\n")
        if line.startswith("## ")
    ]
    assert headings[0].lower().startswith("why")
    assert headings[1].lower().startswith("what it looks like")
    assert headings[-1].lower() == "where to go next"


@per_page
def test_a_page_shows_a_directory_tree_and_is_utf_8_without_bom(key: str) -> None:
    """Each page presents its layout as a tree and is stored as UTF-8 with LF line ends."""
    raw = (PAGE_DIR / SPECS[key]).read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in raw
    assert "├──" in raw.decode("utf-8") or "└──" in raw.decode("utf-8")


def test_okfkb_init_and_new_finding_do_not_refuse_a_bundle_with_an_outside_link(
    tmp_path: Path,
) -> None:
    """The specification says init and new-finding do not walk the bundle and do not refuse."""
    from okf_schema.okfkb.cli import kb as okfkb

    bundle, _outside, _link = _bundle_with_kind(tmp_path, "markdown-file")
    runner = CliRunner()
    init = runner.invoke(okfkb, ["init", str(bundle), "--force"])
    assert init.exit_code == 0, init.output
    made = runner.invoke(okfkb, ["new-finding", str(bundle), "--title", "Seen"])
    assert made.exit_code == 0, made.output
    assert "outside the bundle" not in made.output
