"""Tests for cantrips/check_release_version.py and cantrips/check_wheel_install.py.

These cover the logic that decides pass or fail.  Building a real
wheel and installing it needs the network and takes a while, so that
end-to-end path runs in CI's install matrix and the publish workflow,
not here.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cantrips import check_release_version, check_wheel_install  # noqa: E402

# ── check_release_version ───────────────────────────────────────────


def test_this_checkout_states_one_version_everywhere() -> None:
    pyproject_version = check_release_version.read_pyproject_version(
        check_release_version.PYPROJECT_PATH
    )
    package_version = check_release_version.read_package_dunder_version(
        check_release_version.PACKAGE_INIT_PATH
    )
    assert pyproject_version == package_version


def test_read_pyproject_version_returns_the_project_table_version(tmp_path: Path) -> None:
    pyproject_path = tmp_path / "pyproject.toml"
    pyproject_path.write_text('[project]\nname = "demo"\nversion = "1.2.3"\n', encoding="utf-8")
    assert check_release_version.read_pyproject_version(pyproject_path) == "1.2.3"


def test_read_package_dunder_version_parses_without_importing(tmp_path: Path) -> None:
    package_init_path = tmp_path / "__init__.py"
    # The import would fail if the file were executed; parsing must not care.
    package_init_path.write_text(
        '"""Docstring."""\nimport package_that_does_not_exist\n__version__ = "4.5.6"\n',
        encoding="utf-8",
    )
    assert check_release_version.read_package_dunder_version(package_init_path) == "4.5.6"


def test_read_package_dunder_version_rejects_a_file_without_one(tmp_path: Path) -> None:
    package_init_path = tmp_path / "__init__.py"
    package_init_path.write_text("VERSION = '1.0'\n", encoding="utf-8")
    with pytest.raises(ValueError, match="__version__"):
        check_release_version.read_package_dunder_version(package_init_path)


def test_version_from_release_tag_strips_the_v_prefix() -> None:
    assert check_release_version.version_from_release_tag("v0.3.0") == "0.3.0"


def test_version_from_release_tag_rejects_a_tag_without_the_prefix() -> None:
    with pytest.raises(ValueError, match="start with"):
        check_release_version.version_from_release_tag("0.3.0")


def test_find_version_disagreements_is_empty_when_everything_agrees() -> None:
    assert check_release_version.find_version_disagreements("0.3.0", "0.3.0", "0.3.0") == []
    assert check_release_version.find_version_disagreements("0.3.0", "0.3.0", None) == []


def test_find_version_disagreements_names_each_source_that_differs() -> None:
    disagreements = check_release_version.find_version_disagreements("0.3.0", "0.2.0", "0.4.0")
    assert len(disagreements) == 2
    assert "__init__.py says 0.2.0" in disagreements[0]
    assert "release tag says 0.4.0" in disagreements[1]


def test_main_exits_non_zero_for_a_tag_that_does_not_match(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sys, "argv", ["check_release_version.py", "--tag", "v999.0.0"])
    with pytest.raises(SystemExit) as exit_info:
        check_release_version.main()
    assert exit_info.value.code == 1
    assert "MISMATCH" in capsys.readouterr().out


# ── check_wheel_install ─────────────────────────────────────────────


def test_find_single_wheel_returns_the_only_wheel(tmp_path: Path) -> None:
    wheel_path = tmp_path / "coursewright-0.3.0-py3-none-any.whl"
    wheel_path.write_bytes(b"")
    (tmp_path / "coursewright-0.3.0.tar.gz").write_bytes(b"")
    assert check_wheel_install.find_single_wheel(tmp_path) == wheel_path


@pytest.mark.parametrize("wheel_count", [0, 2])
def test_find_single_wheel_refuses_an_ambiguous_folder(tmp_path: Path, wheel_count: int) -> None:
    for wheel_number in range(wheel_count):
        (tmp_path / f"coursewright-0.{wheel_number}.0-py3-none-any.whl").write_bytes(b"")
    with pytest.raises(check_wheel_install.InstallCheckFailure, match="exactly one wheel"):
        check_wheel_install.find_single_wheel(tmp_path)


def test_virtualenv_executable_follows_the_platform_layout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    virtualenv_directory = Path("venv")

    monkeypatch.setattr(check_wheel_install.os, "name", "nt")
    windows_path = check_wheel_install.virtualenv_executable(virtualenv_directory, "python")
    assert windows_path == virtualenv_directory / "Scripts" / "python.exe"

    monkeypatch.setattr(check_wheel_install.os, "name", "posix")
    posix_path = check_wheel_install.virtualenv_executable(virtualenv_directory, "python")
    assert posix_path == virtualenv_directory / "bin" / "python"


def test_run_step_raises_with_the_step_name_when_a_command_fails(tmp_path: Path) -> None:
    failing_command = [sys.executable, "-c", "raise SystemExit(3)"]
    with pytest.raises(check_wheel_install.InstallCheckFailure, match="Doomed step.*exit 3"):
        check_wheel_install.run_step("Doomed step", failing_command, tmp_path)


def test_run_step_returns_standard_output_when_a_command_succeeds(tmp_path: Path) -> None:
    greeting_command = [sys.executable, "-c", "print('hello')"]
    assert check_wheel_install.run_step("Greeting", greeting_command, tmp_path) == "hello\n"


def test_check_reported_version_rejects_a_different_version(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        check_wheel_install,
        "run_step",
        lambda step_description, command, working_directory: "coursewright 0.1.0\n",
    )
    with pytest.raises(check_wheel_install.InstallCheckFailure, match="0.3.0"):
        check_wheel_install.check_reported_version(tmp_path / "venv", "0.3.0")
