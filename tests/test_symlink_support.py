"""Tests of the shared helper that skips symlink tests on a host that refuses symbolic links."""

from __future__ import annotations

from pathlib import Path

import pytest

import tests.symlink_support as support


def _refuse_with(error: BaseException, monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every ``Path.symlink_to`` call raise *error*."""

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise error

    monkeypatch.setattr(Path, "symlink_to", refuse)


def _windows_privilege_error() -> OSError:
    error = OSError(22, "A required privilege is not held by the client")
    error.winerror = 1314  # type: ignore[attr-defined]
    return error


def test_probe_reports_the_windows_privilege_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The message has the cause and both remedies, and never the probe's directory."""
    _refuse_with(_windows_privilege_error(), monkeypatch)

    message = support.probe_symlinks(tmp_path)

    assert message is not None
    assert "WinError 1314: A required privilege is not held by the client" in message
    assert "Developer Mode" in message
    assert "elevated" in message
    assert str(tmp_path) not in message
    assert tmp_path.name not in message


def test_probe_reports_an_os_error_without_a_windows_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another ``OSError`` gives its errno and text."""
    _refuse_with(OSError(1, "Operation not permitted"), monkeypatch)

    message = support.probe_symlinks(tmp_path)

    assert message is not None
    assert "errno 1: Operation not permitted" in message
    assert "Developer Mode" in message


def test_probe_reports_not_implemented_with_its_text_or_type(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``NotImplementedError`` gives its text, or its type name when empty."""
    _refuse_with(NotImplementedError("no symlinks here"), monkeypatch)
    with_text = support.probe_symlinks(tmp_path)
    _refuse_with(NotImplementedError(), monkeypatch)
    without_text = support.probe_symlinks(tmp_path)

    assert with_text is not None
    assert "(no symlinks here)" in with_text
    assert without_text is not None
    assert "(NotImplementedError)" in without_text


def test_probe_returns_none_when_the_link_is_created(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A probe that succeeds gives ``None``."""
    created: list[Path] = []

    def accept(link: Path, *_args: object, **_kwargs: object) -> None:
        created.append(link)

    monkeypatch.setattr(Path, "symlink_to", accept)

    assert support.probe_symlinks(tmp_path) is None
    assert len(created) == 1


def test_require_symlinks_skips_with_the_message(monkeypatch: pytest.MonkeyPatch) -> None:
    """A refused probe skips the test with the probe's message."""
    monkeypatch.setattr(support, "symlink_refusal", lambda: "refused message")

    with pytest.raises(pytest.skip.Exception, match="refused message"):
        support.require_symlinks()


def test_require_symlinks_does_nothing_when_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    """An accepted probe lets the test run."""
    monkeypatch.setattr(support, "symlink_refusal", lambda: None)

    support.require_symlinks()


def test_symlink_or_skip_skips_without_trying_a_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When the probe was refused, no link is attempted."""
    monkeypatch.setattr(support, "symlink_refusal", lambda: "refused message")
    attempts: list[Path] = []
    monkeypatch.setattr(Path, "symlink_to", lambda self, *_a, **_k: attempts.append(self))

    with pytest.raises(pytest.skip.Exception, match="refused message"):
        support.symlink_or_skip(tmp_path / "link", tmp_path / "target")

    assert attempts == []


def test_symlink_or_skip_raises_a_failure_after_a_successful_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A later failure is a real fault: it is raised, not hidden as a skip."""
    monkeypatch.setattr(support, "symlink_refusal", lambda: None)
    _refuse_with(OSError(13, "Permission denied"), monkeypatch)

    with pytest.raises(OSError, match="Permission denied"):
        support.symlink_or_skip(tmp_path / "link", tmp_path / "target")


def test_symlink_or_skip_creates_the_link_with_its_arguments(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The target and the directory flag are passed to ``symlink_to``."""
    monkeypatch.setattr(support, "symlink_refusal", lambda: None)
    calls: list[tuple[Path, Path, bool]] = []

    def record(self: Path, target: Path, target_is_directory: bool = False) -> None:
        calls.append((self, target, target_is_directory))

    monkeypatch.setattr(Path, "symlink_to", record)

    support.symlink_or_skip(tmp_path / "link", tmp_path / "target", target_is_directory=True)

    assert calls == [(tmp_path / "link", tmp_path / "target", True)]
