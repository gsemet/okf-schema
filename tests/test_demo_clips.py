"""Tests of the demo clips of the README and the documentation.

Nothing is rendered and no Chromium is needed: the preparation and the typed commands of each script
of ``scripts/demo_clips/`` run in a temporary folder, and the refusals run on prepared texts and
GIFs. In a checkout without Git LFS files, a committed GIF is a pointer: its weight is read from the
pointer and the checks of its frames are skipped.
"""

from __future__ import annotations

import contextlib
import importlib.util
import os
import re
import sys
import tempfile
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from parametrization import Parametrization

ROOT = Path(__file__).resolve().parents[1]
DOCS_URL = "https://okf-schema.readthedocs.io/en/latest/_static/demo/"
LFS_POINTER = b"version https://git-lfs"


def _load_render() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "demo_clips_render", ROOT / "scripts" / "demo_clips" / "render.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    # No bytecode in scripts/: tests/test_release_notes.py reads every file of that folder as text.
    written, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = written
    return module


render = _load_render()

# The clip, its length, the README heading and tutorial that show it, the steps its alt text names.
CLIPS = {
    "okf-schema": (
        10,
        "### Use Case 1",
        "getting-started.md",
        ["okf-schema validate", "lint", "corrects", "conformant"],
    ),
    "okfkb": (
        15,
        "### Use Case 2",
        "okfkb-workflow.md",
        ["okfkb init", "okfkb new-finding", "okfkb search"],
    ),
    "okfreq": (
        25,
        "### Use Case 3",
        "okfreq-traceability.md",
        ["okfreq new", "marker comments", "okfreq trace", "okfreq generate-report", "browser"],
    ),
}


@pytest.fixture(scope="module")
def stories(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """Run the story of a clip once and return it with its folder."""
    found: dict[str, tuple[Any, Path]] = {}

    def run(clip: str) -> tuple[Any, Path]:
        if clip not in found:
            folder = tmp_path_factory.mktemp("clip") / "demo"
            commands = render.load_script(clip)["commands"]
            # BSD sed (macOS) has neither --version nor these forms of -i and i.
            if any(step["type"].startswith("sed -i") for step in commands) and (
                render.run_line(clip, "sed --version", folder.parent)[0] != 0
            ):
                pytest.skip(f"{clip} types `sed -i` lines that only GNU sed runs")
            found[clip] = (render.run_story(clip, folder), folder)
        return found[clip]

    return run


def _gif(durations: list[int], width: int = 960) -> bytes:
    """Return a looping GIF with one frame per duration."""
    import io

    from PIL import Image

    frames = [Image.new("L", (width, 8), 40 * index) for index in range(len(durations))]
    data = io.BytesIO()
    frames[0].save(
        data, format="GIF", save_all=True, append_images=frames[1:], duration=durations, loop=0
    )
    return data.getvalue()


def _readme_images() -> list[tuple[str, str, str]]:
    """Return ``(heading, alt, url)`` for every image of a clip in the README."""
    heading, images = "", []
    for line in (ROOT / "README.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("### "):
            heading = line
        found = re.match(r"!\[(.*)\]\((\S*\.gif)\)$", line)
        if found:
            images.append((heading, found.group(1), found.group(2)))
    return images


# ----------------------------------------------------------------------------- the three stories
def test_okf_schema_story_finds_fixes_and_passes(stories: Any) -> None:
    story, _ = stories("okf-schema")
    first, linted, _, last = [exchange.output for exchange in story.exchanges]

    assert "[E4]" in first and "[W7]" in first
    assert "[E4]" in linted and "[W7]" not in linted
    assert "Bundle is conformant (0 errors, 0 warnings)." in last


def test_okfkb_story_creates_records_and_finds(stories: Any) -> None:
    story, folder = stories("okfkb")
    created, added, found = [exchange.output for exchange in story.exchanges]
    (finding,) = (folder / "kb" / "findings").glob("*-retry-storms-*.md")

    assert created.rstrip().endswith("Created knowledge base at kb.")
    assert finding.name in added
    assert "findings    high" in found and f"findings/{finding.name}" in found


def test_okfreq_story_links_traces_and_reports(stories: Any) -> None:
    story, folder = stories("okfreq")
    printed = "".join(exchange.output for exchange in story.exchanges)
    requirement = story.pages[-1].path.split("/")[-2]

    assert f"# @implements_req {requirement}\n" in printed
    assert f"# @tests_req {requirement}\n" in printed
    assert "implemented: 1; tested: 1; accepted: 0; missing IDs: 0" in printed
    assert "Generated: " in printed
    assert story.pages[0].path == "index.html"
    page = (folder / story.site / story.pages[-1].path).read_text(encoding="utf-8")
    assert "export.py" in page and "test_export.py" in page
    for file in (folder / "requirements" / "tiers").rglob("*-CSV-*.md"):
        assert not re.search(r"<[A-Za-z][^<>\n]*>", file.read_text(encoding="utf-8")), file.name


@Parametrization.autodetect_parameters()
@Parametrization.case("okf_schema", clip="okf-schema")
@Parametrization.case("okfkb", clip="okfkb")
@Parametrization.case("okfreq", clip="okfreq")
def test_a_clip_is_planned_within_its_length(stories: Any, clip: str) -> None:
    story, _ = stories(clip)

    assert story.seconds == CLIPS[clip][0]
    assert abs(render.planned_seconds(story) - story.seconds) <= 2


# ------------------------------------------------------------------------------------- refusals
def test_a_broken_command_stops_the_clip(tmp_path: Path) -> None:
    script = render.load_script("okfkb")
    script["commands"][0]["type"] = "okfkb no-such-command kb"

    with pytest.raises(render.ClipError, match=r"okfkb: command `okfkb no-such-command kb`"):
        render.run_story("okfkb", tmp_path / "demo", script)


def test_a_wrong_exit_code_is_refused() -> None:
    with pytest.raises(
        render.ClipError, match=r"okfreq: command `okfreq trace` exited with code 2"
    ):
        render.check_exit("okfreq", "okfreq trace", 2, 0, "")


@Parametrization.autodetect_parameters()
@Parametrization.case("home_slash", place="home folder", separator="/")
@Parametrization.case("home_backslash", place="home folder", separator="\\")
@Parametrization.case("temporary_slash", place="temporary folder", separator="/")
@Parametrization.case("temporary_backslash", place="temporary folder", separator="\\")
@Parametrization.case("checkout_slash", place="checkout", separator="/")
@Parametrization.case("checkout_backslash", place="checkout", separator="\\")
def test_an_output_with_a_machine_path_is_refused(
    tmp_path: Path, place: str, separator: str
) -> None:
    folder = tmp_path / "demo"
    path = {"home folder": Path.home(), "temporary folder": folder, "checkout": ROOT}[place]
    written = (path / "file.md").as_posix().replace("/", separator)

    with pytest.raises(render.ClipError, match=f"okfkb: the output still holds .* of the {place}"):
        render.check_no_paths(f"Created {written}\n", folder, "okfkb", "the output")


@Parametrization.autodetect_parameters()
@Parametrization.case("slash", separator="/")
@Parametrization.case("backslash", separator="\\")
def test_only_the_temporary_folder_is_removed(tmp_path: Path, separator: str) -> None:
    folder = tmp_path / "demo"
    written = (folder / "kb" / "note.md").as_posix().replace("/", separator)

    assert render.scrub(f"Created {written}\nDone.\n", folder) == "Created kb/note.md\nDone.\n"


windows_only = pytest.mark.skipif(os.name != "nt", reason="Git Bash exists on Windows only")


@windows_only
@Parametrization.autodetect_parameters()
@Parametrization.case("temporary", place="temporary folder")
@Parametrization.case("home", place="home folder")
@Parametrization.case("checkout", place="checkout")
def test_every_git_bash_spelling_is_removed_or_refused(tmp_path: Path, place: str) -> None:
    folder = tmp_path / "okf-demo-abcdefgh" / "demo"
    folder.mkdir(parents=True)
    path = {"home folder": Path.home(), "temporary folder": folder, "checkout": ROOT}[place]
    line = (
        f"p='{path}'; s=$(cygpath -d \"$p\"); "
        'for n in "$p" "$s"; do for form in -u -m -w; do cygpath $form "$n"; done; done; '
        'cd "$p" && pwd && pwd -W'
    )
    if place != "home folder":  # A lone "~" names nobody.
        line += " && dirs"
    code, output = render.run_line("okfkb", line, tmp_path)
    assert code == 0, output

    for spelling in output.splitlines():
        with pytest.raises(render.ClipError, match=f"of the {place}"):
            render.check_no_paths(f"Created {spelling}/file.md\n", folder, "okfkb", "the output")
        if place == "temporary folder":
            written = f"Created {spelling}/kb/note.md\n"
            assert render.scrub(written, folder) == "Created kb/note.md\n", spelling


@windows_only
@Parametrization.autodetect_parameters()
@Parametrization.case("as_cygpath_prints_it", cygpath=True)
# A short %TEMP% (RUNNER~1 in CI): cygpath then gives no /tmp for the long name.
@Parametrization.case("without_cygpath", cygpath=False)
def test_the_tmp_mount_of_git_bash_is_the_temporary_folder(
    monkeypatch: pytest.MonkeyPatch, cygpath: bool
) -> None:
    if not cygpath:
        monkeypatch.setattr(render, "_cygpath", lambda name: ())
    temporary = Path(tempfile.gettempdir())
    folder = temporary / "okf-demo-abc" / "demo"

    assert render.scrub("/tmp/okf-demo-abc/demo/kb/note.md\n", folder) == "kb/note.md\n"
    for leak in ("/tmp/okf-demo-abc/demo/kb/note.md", "/tmp/another/file", "cd /tmp"):
        with pytest.raises(render.ClipError, match="of the temporary folder"):
            render.check_no_paths(f"{leak}\n", folder, "okfkb", "the output")
    render.check_no_paths("see docs/tmp/a.md and /tmpl\n", folder, "okfkb", "the output")


@windows_only
def test_a_short_8_3_name_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    long = Path(os.environ["PROGRAMFILES"]) / "Common Files"
    code, output = render.run_line(
        "okfkb", f's=$(cygpath -d \'{long}\'); echo "$s"; cygpath -u "$s"', tmp_path
    )
    assert code == 0, output
    if "~" not in output:
        pytest.skip("this volume has no 8.3 names")
    monkeypatch.setattr(render, "ROOT", long)

    for spelling in output.splitlines():
        with pytest.raises(render.ClipError, match="of the checkout"):
            render.check_no_paths(f"{spelling}/file.md\n", tmp_path, "okfkb", "the output")


# -------------------------------------------------------------------- refusals of a whole build
def _browser(visible: str) -> Any:
    """Stand in for Chromium: blank screenshots, and ``visible`` as the text of every page."""
    import io

    from PIL import Image

    picture = io.BytesIO()
    Image.new("RGB", (8, 8)).save(picture, format="PNG")
    page = SimpleNamespace(
        set_content=lambda html: None,
        evaluate=lambda *args: None,
        goto=lambda url: None,
        inner_text=lambda selector: visible,
        screenshot=picture.getvalue,
    )
    context = SimpleNamespace(new_page=lambda: page, close=lambda: None)
    return SimpleNamespace(new_page=lambda **_: page, new_context=lambda **_: context)


def _refused_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, script: dict[str, Any], visible: str = ""
) -> str:
    """Build ``script`` as the okfkb clip and return why it was refused, its GIF unchanged."""
    temporary, destination = tmp_path / "temporary", tmp_path / "okfkb.gif"
    temporary.mkdir()
    destination.write_bytes(b"old")
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))
    monkeypatch.setattr(render, "load_script", lambda clip: script)
    monkeypatch.setattr(render, "chromium", lambda clip: contextlib.nullcontext(_browser(visible)))

    with pytest.raises(render.ClipError) as refused:
        render.build("okfkb", tmp_path)

    assert destination.read_bytes() == b"old"
    assert list(temporary.iterdir()) == []
    return str(refused.value)


@Parametrization.autodetect_parameters()
@Parametrization.case("temporary", line="pwd", place="temporary folder")
@Parametrization.case("home", line='echo "$HOME"', place="home folder")
@Parametrization.case("checkout", line=f"echo '{ROOT.as_posix()}/README.md'", place="checkout")
def test_a_command_that_prints_a_machine_path_stops_the_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, line: str, place: str
) -> None:
    script = {"seconds": 10, "commands": [{"type": line, "pause": 1}]}

    message = _refused_build(tmp_path, monkeypatch, script)

    assert message == f"okfkb: the output of `{line}` still holds the path of the {place}"


def _report_script(written: str, seconds: float = 6.0) -> tuple[str, dict[str, Any]]:
    """Return a command that writes ``written`` as a report page, and the script that shows it."""
    line = f"mkdir report && echo {written} > report/index.html"
    report = {"site": "report", "pages": [{"path": "index.html", "seconds": seconds}]}
    return line, {"seconds": 10, "commands": [{"type": line, "pause": 1}], "report": report}


@Parametrization.autodetect_parameters()
@Parametrization.case(
    "path_in_the_source",
    written='"$HOME"',
    visible="",
    words="still holds the path of the home folder",
)
@Parametrization.case(
    "path_on_screen_only",
    written="clean",
    visible=f"at {Path.home()}",
    words="still holds the path of the home folder",
)
@Parametrization.case(
    "unfilled_gap",
    written="clean",
    visible="Scenario: <nominal behavior>",
    words="shows the gap <nominal behavior>",
)
def test_a_refused_report_page_stops_the_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, written: str, visible: str, words: str
) -> None:
    line, script = _report_script(written)

    message = _refused_build(tmp_path, monkeypatch, script, visible)

    assert message == f"okfkb: page index.html of `{line}` {words}"


def test_a_report_shown_too_briefly_stops_the_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, script = _report_script("clean", seconds=5.9)

    message = _refused_build(tmp_path, monkeypatch, script)

    assert message == "okfkb: the report is shown for less than 6 s"


@Parametrization.autodetect_parameters()
@Parametrization.case("too_long", data=None, durations=[10_000, 3_000], words="lasts 13.00 s")
@Parametrization.case("too_short", data=None, durations=[5_000, 2_000], words="lasts 7.00 s")
@Parametrization.case("short_last_frame", data=None, durations=[9_000, 1_000], words="last frame")
@Parametrization.case("too_heavy", data=b"\0" * 3_000_001, durations=[], words="weighs")
def test_a_refused_clip_keeps_the_existing_gif(
    tmp_path: Path, data: bytes | None, durations: list[int], words: str
) -> None:
    built, destination = tmp_path / "built.gif", tmp_path / "out" / "okf-schema.gif"
    built.write_bytes(data or _gif(durations))
    destination.parent.mkdir()
    destination.write_bytes(b"old")

    with pytest.raises(render.ClipError, match=f"okf-schema: .*{words}"):
        render.publish("okf-schema", built, destination, 10)

    assert destination.read_bytes() == b"old"
    assert list(destination.parent.iterdir()) == [destination]


def test_a_clip_within_its_limits_replaces_the_gif(tmp_path: Path) -> None:
    built, destination = tmp_path / "built.gif", tmp_path / "okfkb.gif"
    built.write_bytes(_gif([8_000, 7_000]))
    destination.write_bytes(b"old")

    render.publish("okfkb", built, destination, 15)

    assert destination.read_bytes() == built.read_bytes()


def test_a_failed_build_removes_its_folder_and_keeps_the_gif(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = render.load_script("okfkb")
    script["commands"][0]["exit"] = 3
    temporary, destination = tmp_path / "temporary", tmp_path / "okfkb.gif"
    temporary.mkdir()
    destination.write_bytes(b"old")
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))
    monkeypatch.setattr(render, "load_script", lambda clip: script)
    monkeypatch.setattr(render, "chromium", lambda clip: contextlib.nullcontext())

    with pytest.raises(render.ClipError, match="okfkb: command `okfkb init kb` exited"):
        render.build("okfkb", tmp_path)

    assert destination.read_bytes() == b"old"
    assert list(temporary.iterdir()) == []


def test_missing_pillow_is_reported_with_the_setup_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    destination = tmp_path / "okfkb.gif"
    destination.write_bytes(b"old")
    monkeypatch.setitem(sys.modules, "PIL", None)
    monkeypatch.setitem(sys.modules, "PIL.Image", None)

    with pytest.raises(render.ClipError, match="okfkb: Pillow is missing, run `just dev`"):
        render.build("okfkb", tmp_path)

    assert destination.read_bytes() == b"old"


def test_missing_chromium_is_reported_with_the_setup_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path))

    expected = "okfkb: .*Chromium.*run `just dev`"
    with pytest.raises(render.ClipError, match=expected), render.chromium("okfkb"):
        pass


# --------------------------------------------------------------- links, alt texts and the files
def test_readme_shows_one_clip_in_each_tool_section() -> None:
    images = _readme_images()

    assert [url for _, _, url in images] == [f"{DOCS_URL}{clip}.gif" for clip in CLIPS]
    for (heading, _, _), (_, section, _, _) in zip(images, CLIPS.values(), strict=True):
        assert heading.startswith(section)


@Parametrization.autodetect_parameters()
@Parametrization.case("okf_schema", clip="okf-schema")
@Parametrization.case("okfkb", clip="okfkb")
@Parametrization.case("okfreq", clip="okfreq")
def test_alt_text_tells_the_steps_and_is_shared_with_the_tutorial(clip: str) -> None:
    _, _, tutorial, steps = CLIPS[clip]
    (alt,) = [alt for _, alt, url in _readme_images() if url.endswith(f"/{clip}.gif")]
    page = (ROOT / "docs" / "source" / "tutorials" / tutorial).read_text(encoding="utf-8")

    assert all(step in alt for step in steps)
    assert f"```{{image}} ../_static/demo/{clip}.gif\n:alt: {alt}\n:width: 100%\n```" in page


@Parametrization.autodetect_parameters()
@Parametrization.case("okf_schema", clip="okf-schema")
@Parametrization.case("okfkb", clip="okfkb")
@Parametrization.case("okfreq", clip="okfreq")
def test_committed_gif_keeps_the_limits(clip: str) -> None:
    data = (render.OUTPUT / f"{clip}.gif").read_bytes()
    pointer = data.startswith(LFS_POINTER)
    weight = int(re.search(rb"(?m)^size (\d+)$", data)[1]) if pointer else len(data)

    assert weight <= 3_000_000
    if pointer:
        pytest.skip("Git LFS pointer: length, loop and width need the real GIF")
    render.check_gif(clip, data, CLIPS[clip][0])
