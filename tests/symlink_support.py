"""Skip the tests that need a symbolic link or a junction on a host that refuses one."""

from __future__ import annotations

import functools
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

_ADVICE = (
    "On Windows, enable Developer Mode or run the tests from an elevated (administrator) session."
)


def _cause(error: BaseException) -> str:
    """Describe why a link was refused, without any path.

    Args:
        error: Exception raised by ``Path.symlink_to``.

    Returns:
        ``WinError <n>: <text>``, ``errno <n>: <text>`` or the exception's text.
    """
    if isinstance(error, OSError):
        winerror = getattr(error, "winerror", None)
        if winerror is not None:
            return f"WinError {winerror}: {error.strerror}"
        if error.errno is not None:
            return f"errno {error.errno}: {error.strerror}"
    return str(error) or type(error).__name__


def probe_symlinks(directory: Path) -> str | None:
    """Try to create a symbolic link in a directory.

    Args:
        directory: Existing directory that receives a small file and a link to it.

    Returns:
        ``None`` when the link is created, otherwise the skip message.
    """
    target = directory / "symlink-probe-target"
    target.write_text("probe", encoding="utf-8")
    try:
        (directory / "symlink-probe-link").symlink_to(target)
    except (OSError, NotImplementedError) as error:
        return f"This host refuses to create symbolic links ({_cause(error)}). {_ADVICE}"
    return None


@functools.lru_cache(maxsize=1)
def symlink_refusal() -> str | None:
    """Probe the host once per process.

    Returns:
        ``None`` when symbolic links can be created, otherwise the skip message.
    """
    with tempfile.TemporaryDirectory(prefix="okf-symlink-probe-") as directory:
        return probe_symlinks(Path(directory))


def require_symlinks() -> None:
    """Skip the running test when the host refuses to create symbolic links."""
    refusal = symlink_refusal()
    if refusal is not None:
        pytest.skip(refusal)


def symlink_or_skip(link: Path, target: Path, *, target_is_directory: bool = False) -> None:
    """Create a symbolic link, or skip the test when the host refuses them.

    A failure after a successful probe is a real fault and is raised.

    Args:
        link: Path of the link to create.
        target: Path the link points to.
        target_is_directory: Whether the target is a directory (needed on Windows).
    """
    require_symlinks()
    link.symlink_to(target, target_is_directory=target_is_directory)


def try_junction(link: Path, target: Path) -> bool:
    """Create a Windows directory junction, which needs no special right.

    Args:
        link: Path of the junction to create.
        target: Directory the junction points to.

    Returns:
        ``False`` off Windows or when the host refuses, otherwise ``True``.
    """
    if sys.platform != "win32":
        return False
    done = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)],  # noqa: S607
        capture_output=True,
        check=False,
    )
    return done.returncode == 0


def junction_or_skip(link: Path, target: Path) -> None:
    """Create a Windows directory junction, or skip the test when there is none.

    Args:
        link: Path of the junction to create.
        target: Directory the junction points to.
    """
    if not try_junction(link, target):
        pytest.skip("junctions cannot be created on this host")
