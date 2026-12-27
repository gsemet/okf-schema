"""Build the demo clips of ``okf-schema``, ``okfkb`` and ``okfreq``.

Each clip has a short script beside this file (``<clip>.yaml``): the preparation that is not shown,
the commands typed on screen with their expected exit codes and pauses and, for ``okfreq``, the
pages of the HTML report to show. The commands run in a new temporary folder with the tools of this
checkout, their real output is drawn as a terminal in Playwright's Chromium and Pillow writes the
animated GIF into ``docs/source/_static/demo/``.

The only change made to an output is :func:`scrub`: the path of the temporary folder is removed.
A clip that breaks a rule raises :class:`ClipError` and its committed GIF is left as it was.

Run ``just demo-clips``, or ``uv run python scripts/demo_clips/render.py okfkb`` for one clip.
"""

from __future__ import annotations

import functools
import io
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = Path(__file__).resolve().parent
OUTPUT = ROOT / "docs" / "source" / "_static" / "demo"
CLIPS = ("okf-schema", "okfkb", "okfreq")

WIDTH, HEIGHT = 960, 640
BAR_HEIGHT = 36
FONT_SIZE, LINE_HEIGHT, MARGIN = 17, 23, 16
FONTS = '"Cascadia Mono", Consolas, "DejaVu Sans Mono", Menlo, "Liberation Mono", monospace'
COLOURS = {
    "background": "#0d1117",
    "text": "#e6edf3",
    "prompt": "#7ee787",
    "bar": "#eaeef2",
    "bar_text": "#1f2328",
}

MAX_BYTES = 3_000_000
TOLERANCE_SECONDS = 2.0
LAST_FRAME_SECONDS = 1.5
REPORT_SECONDS = 6.0

# Typing: this many characters appear every FRAME_MS milliseconds.
CHUNK, FRAME_MS = 2, 40
START_SECONDS, ENTER_SECONDS = 0.5, 0.3

SETUP = "run `just dev`"


class ClipError(Exception):
    """A clip cannot be built; the message names the clip and what failed."""


@dataclass
class Exchange:
    """One typed command with what it printed and the pause that follows."""

    line: str
    output: str
    pause: float


@dataclass
class Page:
    """One page of the HTML report to show: its path inside the site, and for how long."""

    path: str
    seconds: float


@dataclass
class Story:
    """What a clip shows: the exchanges of the terminal, then the report pages."""

    clip: str
    seconds: float
    exchanges: list[Exchange] = field(default_factory=list)
    site: str = ""
    pages: list[Page] = field(default_factory=list)
    frame_ms: int = FRAME_MS


@dataclass
class Frame:
    """One screen of the terminal and how long it stays."""

    parts: tuple[tuple[str, str], ...]
    ms: int


# ---------------------------------------------------------------------------- paths and refusals
def _separators(text: str) -> str:
    """Return ``text`` with every run of ``/`` and ``\\`` as one ``/``."""
    return re.sub(r"[\\/]+", "/", text)


@functools.cache
def _cygpath(name: str) -> tuple[str, ...]:
    """Return what Git Bash's ``cygpath`` prints for ``name``: mounts and short (8.3) names."""
    script = (
        'cygpath -u "$1" || exit 1; short=$(cygpath -d "$1" 2>/dev/null) || exit 0; '
        'printf "%s\\n" "$short"; cygpath -u "$short"'
    )
    done = subprocess.run(  # noqa: S603 - a fixed script, the path is an argument
        [find_shell("demo-clips"), "--noprofile", "--norc", "-c", script, "cygpath", name],
        stdout=subprocess.PIPE,
        encoding="utf-8",
        check=True,
    )
    return tuple(done.stdout.splitlines())


def _spellings(path: Path) -> set[str]:
    """Return the ways a tool or a shell can write the absolute ``path``."""
    names = {str(path), os.path.realpath(path)}
    aliases = [("~", Path.home())]
    if os.name == "nt":
        names |= {spelled for name in tuple(names) for spelled in _cygpath(name)}
        aliases.append(("/tmp", Path(tempfile.gettempdir())))  # noqa: S108 - Git Bash's mount
    real = Path(os.path.realpath(path))
    for alias, folder in aliases:
        base = Path(os.path.realpath(folder))
        # A lone "~" names nobody.
        if real.is_relative_to(base) and (alias != "~" or real != base):
            names.add("/".join((alias, *real.relative_to(base).parts)))
    found = set()
    for name in names:
        plain = _separators(name).rstrip("/")
        found.add(plain)
        drive = re.match(r"^([A-Za-z]):/", plain)
        if drive:  # Git Bash writes C:/x as /c/x, and reads it under cygdrive too.
            short = f"/{drive.group(1).lower()}/{plain[3:]}"
            found |= {short, f"/cygdrive{short}", f"/proc/cygdrive{short}"}
    return {name for name in found if name}


def _holds(text: str, spelling: str) -> bool:
    """Tell whether ``text`` holds ``spelling``, both already casefolded."""
    if spelling.count("/") == 1 and spelling.startswith("/"):
        # "/tmp" or "/root" alone, not a part of "docs/tmp" or "/tmpl".
        return bool(re.search(rf"(?<![\w.~-]){re.escape(spelling)}(?![\w-])", text))
    return spelling in text


def scrub(text: str, folder: Path) -> str:
    """Remove the path of the temporary folder from an output: the only change allowed.

    Args:
        text:
            Standard output and error of a command.
        folder:
            The temporary folder the command ran in.

    Returns:
        The text where ``<folder>/rest`` reads ``rest``, with ``/`` separating its parts.
    """
    flags = re.IGNORECASE if os.name == "nt" else 0
    for spelling in sorted(_spellings(folder), key=len, reverse=True):
        prefix = r"[\\/]+".join(re.escape(part) for part in spelling.split("/"))
        text = re.sub(
            prefix + r"""[\\/]+([^\s'"<>|:]*)""",
            lambda found: _separators(found.group(1)),
            text,
            flags=flags,
        )
    return text


def check_no_paths(text: str, folder: Path, clip: str, where: str) -> None:
    """Refuse a text that still holds the home, temporary or checkout folder.

    Args:
        text:
            An output after :func:`scrub`, or the source of a report page.
        folder:
            The temporary folder of the clip.
        clip:
            Name of the clip.
        where:
            The command or page that produced the text.

    Raises:
        ClipError: The text holds one of the three folders, with ``/`` or ``\\``.
    """
    searched = _separators(text).casefold()
    for name, path in (
        ("temporary folder", folder),
        ("temporary folder", folder.parent),
        ("checkout", ROOT),
        ("home folder", Path.home()),
        ("temporary folder", Path(tempfile.gettempdir())),
    ):
        if any(_holds(searched, spelling.casefold()) for spelling in _spellings(path)):
            raise ClipError(f"{clip}: {where} still holds the path of the {name}")


def check_exit(clip: str, command: str, code: int, expected: int, output: str) -> None:
    """Refuse an exit code the script does not expect.

    Args:
        clip:
            Name of the clip.
        command:
            The command line that ran.
        code:
            Its exit code.
        expected:
            The exit code of the clip's script.
        output:
            What the command printed, added to the message.

    Raises:
        ClipError: The two codes differ.
    """
    if code != expected:
        raise ClipError(
            f"{clip}: command `{command}` exited with code {code}, expected {expected}\n{output}"
        )


# ------------------------------------------------------------------------- the story of a clip
def load_script(clip: str) -> dict[str, Any]:
    """Read ``<clip>.yaml`` beside this file."""
    return YAML(typ="safe").load((SCRIPTS / f"{clip}.yaml").read_text(encoding="utf-8"))


def find_shell(clip: str) -> str:
    """Return ``bash``; on Windows the one of Git, never the one of WSL.

    Raises:
        ClipError: No suitable ``bash`` is installed.
    """
    if os.name == "nt":
        git = shutil.which("git")
        for parent in Path(git).resolve().parents if git else ():
            candidate = parent / "bin" / "bash.exe"
            if candidate.is_file():
                return str(candidate)
        raise ClipError(f"{clip}: Git Bash is missing, install Git for Windows")
    found = shutil.which("bash")
    if not found:
        raise ClipError(f"{clip}: bash is missing")
    return found


def run_line(clip: str, line: str, folder: Path) -> tuple[int, str]:
    """Run ``line`` in ``folder`` with the tools of this checkout first on ``PATH``.

    Args:
        clip:
            Name of the clip.
        line:
            The command line, exactly as typed on screen.
        folder:
            Working directory.

    Returns:
        The exit code, and standard output and error in the order they were printed.
    """
    environment = dict(os.environ)
    environment.pop("BASH_ENV", None)
    environment.pop("PYTHONPATH", None)
    environment.update(
        DEMO_BIN=sysconfig.get_path("scripts"),
        GIT_CEILING_DIRECTORIES=str(folder.parent),
        NO_COLOR="1",
        PYTHONUNBUFFERED="1",
        PYTHONUTF8="1",
    )
    path = 'PATH="$(cygpath -u "$DEMO_BIN" 2>/dev/null || printf %s "$DEMO_BIN"):$PATH"'
    try:
        done = subprocess.run(  # noqa: S603 - the lines of the reviewed clip scripts
            [find_shell(clip), "--noprofile", "--norc", "-c", f"{path}\n{line}"],
            cwd=folder,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise ClipError(f"{clip}: command `{line}` did not end in 120 s") from error
    return done.returncode, done.stdout.replace("\r\n", "\n")


def _fill(text: str, names: dict[str, str]) -> str:
    """Replace each captured ``<NAME>`` of ``text`` by its value."""
    for name, value in names.items():
        text = text.replace(f"<{name}>", value)
    return text


def _capture(clip: str, step: dict[str, Any], output: str, names: dict[str, str]) -> None:
    """Keep the values a step reads from its output, for the lines that follow."""
    for name, pattern in step.get("capture", {}).items():
        found = re.search(pattern, output)
        if not found:
            raise ClipError(f"{clip}: `{step.get('type', step.get('run'))}` printed no {name}")
        names[name] = found.group(1)


def prepare(clip: str, actions: list[dict[str, Any]], folder: Path, names: dict[str, str]) -> None:
    """Apply the hidden preparation of a script.

    Args:
        clip:
            Name of the clip.
        actions:
            ``copy`` (a file or folder of the checkout, ``to`` a place of ``folder``, optionally
            without the lines matching ``drop_lines``), ``replace`` (a file, ``with`` pairs of old
            and new text, each old text required) or ``run`` (a command, ``exit`` 0 by default).
        folder:
            The temporary folder.
        names:
            Values captured so far.

    Raises:
        ClipError: A text to replace is absent or a command fails.
    """
    for action in actions:
        if "copy" in action:
            source, target = ROOT / action["copy"], folder / action["to"]
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target)
                continue
            text = source.read_text(encoding="utf-8")
            if "drop_lines" in action:
                dropped = re.compile(action["drop_lines"])
                text = "".join(
                    line for line in text.splitlines(keepends=True) if not dropped.match(line)
                )
            target.write_text(text, encoding="utf-8", newline="\n")
        elif "replace" in action:
            target = folder / _fill(action["replace"], names)
            text = target.read_text(encoding="utf-8")
            for old, new in action["with"]:
                old, new = _fill(old, names), _fill(new, names)
                if old not in text:
                    raise ClipError(f"{clip}: {action['replace']} does not hold {old!r}")
                text = text.replace(old, new)
            target.write_text(text, encoding="utf-8", newline="\n")
        else:
            line = _fill(action["run"], names)
            code, output = run_line(clip, line, folder)
            check_exit(clip, line, code, action.get("exit", 0), output)
            _capture(clip, action, output, names)


def run_story(clip: str, folder: Path, script: dict[str, Any] | None = None) -> Story:
    """Prepare ``folder``, run the typed commands of a clip and check what they print.

    Args:
        clip:
            Name of the clip.
        folder:
            An empty folder; the preparation and the commands write in it.
        script:
            Content of the clip's script; read from ``<clip>.yaml`` when omitted.

    Returns:
        The exchanges and report pages to draw.

    Raises:
        ClipError: A command exits with another code, or an output holds a refused path.
    """
    script = load_script(clip) if script is None else script
    folder.mkdir(parents=True, exist_ok=True)
    story = Story(clip, float(script["seconds"]), frame_ms=script.get("frame_ms", FRAME_MS))
    names: dict[str, str] = {}
    prepare(clip, script.get("prepare", []), folder, names)
    for step in script["commands"]:
        line = _fill(step["type"].rstrip("\n"), names)
        code, output = run_line(clip, line, folder)
        output = scrub(output, folder)
        check_exit(clip, line, code, step.get("exit", 0), output)
        check_no_paths(output, folder, clip, f"the output of `{line}`")
        _capture(clip, step, output, names)
        prepare(clip, step.get("then", []), folder, names)
        story.exchanges.append(Exchange(line, output, float(step["pause"])))
    if "report" in script:
        story.site = script["report"]["site"]
        story.pages = [
            Page(_fill(page["path"], names), float(page["seconds"]))
            for page in script["report"]["pages"]
        ]
        writer = story.exchanges[-1].line
        for page in story.pages:
            file = folder / story.site / page.path
            if not file.is_file():
                raise ClipError(f"{clip}: the report has no page {page.path}")
            where = f"page {page.path} of `{writer}`"
            check_no_paths(file.read_text(encoding="utf-8"), folder, clip, where)
        if sum(page.seconds for page in story.pages) < REPORT_SECONDS:
            raise ClipError(f"{clip}: the report is shown for less than {REPORT_SECONDS:g} s")
    return story


def storyboard(story: Story) -> list[Frame]:
    """Return the terminal screens of a story, each with its duration.

    Args:
        story:
            The exchanges to type and print.

    Returns:
        The frames, in order, without any drawing.
    """
    frames: list[Frame] = []
    past: list[tuple[str, str]] = []
    cursor = ("cursor", " ")
    for index, exchange in enumerate(story.exchanges):
        prompt = [*past, ("prompt", "$ ")]
        if index == 0:
            frames.append(Frame((*prompt, cursor), round(START_SECONDS * 1000)))
        for end in range(CHUNK, len(exchange.line) + CHUNK, CHUNK):
            typed = ("command", exchange.line[:end])
            frames.append(Frame((*prompt, typed, cursor), story.frame_ms))
        frames[-1].ms += round(ENTER_SECONDS * 1000)
        output = exchange.output
        if output and not output.endswith("\n"):
            output += "\n"
        past = [*prompt, ("command", exchange.line + "\n"), ("output", output)]
        frames.append(Frame((*past, ("prompt", "$ "), cursor), round(exchange.pause * 1000)))
    return frames


def planned_seconds(story: Story) -> float:
    """Return the length a story will have, without drawing it."""
    terminal = sum(frame.ms for frame in storyboard(story)) / 1000
    return terminal + sum(page.seconds for page in story.pages)


# -------------------------------------------------------------------------------------- drawing
@contextmanager
def chromium(clip: str) -> Iterator[Any]:
    """Start the Chromium of Playwright.

    Raises:
        ClipError: Pillow, Playwright or Chromium is missing.
    """
    try:
        import PIL.Image  # noqa: F401
    except ImportError as error:
        raise ClipError(f"{clip}: Pillow is missing, {SETUP}") from error
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError as error:
        raise ClipError(f"{clip}: Playwright and its Chromium are missing, {SETUP}") from error
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except Error as error:
            raise ClipError(f"{clip}: Chromium is missing or cannot start, {SETUP}") from error
        try:
            yield browser
        finally:
            browser.close()


def _terminal_html() -> str:
    """Return the empty terminal; ``draw(parts)`` fills it and scrolls to the last line."""
    rows = (HEIGHT - 2 * MARGIN) // LINE_HEIGHT
    return f"""<!doctype html><meta charset="utf-8"><style>
html, body {{ margin: 0; overflow: hidden; background: {COLOURS["background"]}; }}
#screen {{ position: absolute; left: {MARGIN}px; top: {(HEIGHT - rows * LINE_HEIGHT) // 2}px;
  width: {WIDTH - 2 * MARGIN}px; height: {rows * LINE_HEIGHT}px; overflow: hidden;
  font: {FONT_SIZE}px/{LINE_HEIGHT}px {FONTS}; color: {COLOURS["text"]};
  white-space: pre-wrap; word-break: break-all; font-variant-ligatures: none; }}
.prompt {{ color: {COLOURS["prompt"]}; font-weight: bold; }}
.command {{ font-weight: bold; }}
.cursor {{ background: {COLOURS["text"]}; }}
</style><div id="screen"></div><script>
function draw(parts) {{
  const screen = document.getElementById("screen");
  screen.replaceChildren(...parts.map(([name, text]) => {{
    const span = document.createElement("span");
    span.className = name;
    span.textContent = text;
    return span;
  }}));
  screen.scrollTop = screen.scrollHeight;
}}
</script>"""


def _bar_html(path: str) -> str:
    """Return the bar above a report page: the page's path relative to the folder, only."""
    return f"""<!doctype html><meta charset="utf-8"><style>
body {{ margin: 0; overflow: hidden; background: {COLOURS["bar"]}; color: {COLOURS["bar_text"]};
  font: {FONT_SIZE}px/{BAR_HEIGHT}px {FONTS}; padding-left: {MARGIN}px; }}
</style><body>{path}</body>"""


def _image(data: bytes) -> Any:
    from PIL import Image

    return Image.open(io.BytesIO(data)).convert("RGB")


def draw(story: Story, folder: Path, browser: Any) -> list[tuple[Any, int]]:
    """Draw a story: the terminal screens, then the report pages.

    Args:
        story:
            What :func:`run_story` returned.
        folder:
            The folder it ran in, where the report site is.
        browser:
            A Playwright browser.

    Returns:
        The images with their durations in milliseconds.

    Raises:
        ClipError: A report page shows an unfilled ``<...>`` of a scaffold.
    """
    from PIL import Image

    pictures: list[tuple[Any, int]] = []
    terminal = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
    terminal.set_content(_terminal_html())
    for frame in storyboard(story):
        terminal.evaluate("parts => draw(parts)", list(frame.parts))
        pictures.append((_image(terminal.screenshot()), frame.ms))
    if not story.pages:
        return pictures
    context = browser.new_context(
        viewport={"width": WIDTH, "height": HEIGHT - BAR_HEIGHT}, color_scheme="light"
    )
    report = context.new_page()
    bar = browser.new_page(viewport={"width": WIDTH, "height": BAR_HEIGHT})
    for page in story.pages:
        where = f"page {page.path} of `{story.exchanges[-1].line}`"
        report.goto((folder / story.site / page.path).resolve().as_uri())
        report.evaluate("document.fonts.ready")
        visible = report.inner_text("body")
        unfilled = re.search(r"<[A-Za-z][^<>\n]*>", visible)
        if unfilled:
            raise ClipError(f"{story.clip}: {where} shows the gap {unfilled.group()}")
        check_no_paths(visible, folder, story.clip, where)
        bar.set_content(_bar_html(f"{story.site}/{page.path}"))
        picture = Image.new("RGB", (WIDTH, HEIGHT))
        picture.paste(_image(bar.screenshot()), (0, 0))
        picture.paste(_image(report.screenshot()), (0, BAR_HEIGHT))
        pictures.append((picture, round(page.seconds * 1000)))
    context.close()
    return pictures


def encode(pictures: list[tuple[Any, int]], path: Path) -> None:
    """Write the pictures as one GIF that loops without end, with one palette for all of them."""
    from PIL import Image

    # The longest screens hold every colour of the clip.
    samples = [image for image, _ in sorted(pictures, key=lambda item: item[1])[-8:]]
    sheet = Image.new("RGB", (WIDTH, HEIGHT * len(samples)))
    for index, image in enumerate(samples):
        sheet.paste(image, (0, HEIGHT * index))
    palette = sheet.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    images = [image.quantize(palette=palette, dither=Image.Dither.NONE) for image, _ in pictures]
    images[0].save(
        path,
        format="GIF",
        save_all=True,
        append_images=images[1:],
        duration=[ms for _, ms in pictures],
        loop=0,
        optimize=False,
    )


def gif_facts(data: bytes) -> tuple[list[int], int, int | None]:
    """Return the frame durations (ms), the width and the loop count of a GIF."""
    from PIL import Image, ImageSequence

    with Image.open(io.BytesIO(data)) as image:
        loop = image.info.get("loop")
        width = image.width
        durations = [frame.info.get("duration", 0) for frame in ImageSequence.Iterator(image)]
    return durations, width, loop


def check_gif(clip: str, data: bytes, seconds: float) -> None:
    """Refuse a GIF outside the limits of a clip.

    Args:
        clip:
            Name of the clip.
        data:
            The GIF.
        seconds:
            Length the script aims at.

    Raises:
        ClipError: Too heavy, too long, too short, a short last frame, wrong width or no
            endless loop.
    """
    if len(data) > MAX_BYTES:
        raise ClipError(f"{clip}: the GIF weighs {len(data)} bytes, over {MAX_BYTES}")
    durations, width, loop = gif_facts(data)
    length = sum(durations) / 1000
    if abs(length - seconds) > TOLERANCE_SECONDS:
        raise ClipError(
            f"{clip}: the clip lasts {length:.2f} s, "
            f"more than {TOLERANCE_SECONDS:g} s away from {seconds:g} s"
        )
    if durations[-1] < LAST_FRAME_SECONDS * 1000:
        raise ClipError(f"{clip}: the last frame holds less than {LAST_FRAME_SECONDS} s")
    if width != WIDTH:
        raise ClipError(f"{clip}: the GIF is {width} pixels wide, not {WIDTH}")
    if loop != 0:
        raise ClipError(f"{clip}: the GIF does not loop without end")


def publish(clip: str, built: Path, destination: Path, seconds: float) -> None:
    """Replace the committed GIF by ``built``, only when it passes :func:`check_gif`."""
    check_gif(clip, built.read_bytes(), seconds)
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".tmp")
    try:
        shutil.copyfile(built, partial)
        os.replace(partial, destination)
    finally:
        partial.unlink(missing_ok=True)


def build(clip: str, output: Path = OUTPUT) -> Path:
    """Build one clip in a new temporary folder, removed at the end even after a failure.

    Args:
        clip:
            Name of the clip.
        output:
            Folder of the GIFs.

    Returns:
        The GIF written.

    Raises:
        ClipError: The clip breaks a rule; its GIF is left as it was.
    """
    destination = output / f"{clip}.gif"
    with tempfile.TemporaryDirectory(prefix="okf-demo-", ignore_cleanup_errors=True) as temporary:
        # The long, resolved name is the one the tools print.
        folder = Path(os.path.realpath(temporary)) / "demo"
        with chromium(clip) as browser:
            story = run_story(clip, folder)
            pictures = draw(story, folder, browser)
        built = folder.parent / destination.name
        encode(pictures, built)
        publish(clip, built, destination, story.seconds)
    return destination


def main(argv: list[str] | None = None) -> int:
    """Build the clips named on the command line, or all three."""
    names = sys.argv[1:] if argv is None else argv
    unknown = [name for name in names if name not in CLIPS]
    if unknown:
        print(f"demo-clips: unknown clip {unknown[0]}, known: {', '.join(CLIPS)}", file=sys.stderr)
        return 2
    try:
        for clip in names or CLIPS:
            path = build(clip)
            data = path.read_bytes()
            length = sum(gif_facts(data)[0]) / 1000
            print(f"{path.relative_to(ROOT).as_posix()}: {length:.1f} s, {len(data)} bytes")
    except ClipError as error:
        print(f"demo-clips: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
