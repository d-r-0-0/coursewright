#!/usr/bin/env python3
"""
CANTRIP: check-wheel-install

PURPOSE:
    Prove that the wheel we would upload to PyPI actually works after a
    plain ``pip install``, the way a student or instructor would get it.

    An editable install (``pip install -e .``) reads code and data
    straight from ``src/``, so it hides packaging mistakes: a template
    left out of ``[tool.setuptools.package-data]``, a dependency that is
    only present because the dev extra pulled it in, a console script
    that points at the wrong function.  This cantrip catches those by
    doing what a real user does, in a throwaway place:

      1. build a wheel from this checkout (or take one that already
         exists, with ``--dist``);
      2. create a brand-new virtual environment in a temporary folder;
      3. ``pip install`` the wheel into it, which fetches the runtime
         dependencies from PyPI exactly as a user's install would;
      4. run the installed ``coursewright --version`` and check that it
         reports the version in ``pyproject.toml``;
      5. load a bundled data file through ``importlib.resources`` to
         show that package data made it into the wheel.

    CI runs this on Linux, macOS and Windows for every supported
    Python, and the publish workflow runs it on the exact wheel it is
    about to upload.  Contributors can run the same command locally.

USAGE:
    python cantrips/check_wheel_install.py               # build, then check
    python cantrips/check_wheel_install.py --dist dist   # check a built wheel

DEPENDENCIES:
    - Python 3.11+
    - build (pip install -e ".[dev]"), only when no --dist is given
    - network access to PyPI, for the wheel's runtime dependencies

FUNCTIONS (quick map):
    - build_argument_parser:          Defines the optional --dist flag
    - display_cantrip_header:         Announces which cantrip is running
    - run_step:                       Run one command, stop loudly on failure
    - build_wheel_into:               Build this checkout's wheel
    - find_single_wheel:              Pick the one wheel in a folder
    - virtualenv_executable:          Path to a tool inside a venv, per OS
    - install_wheel_into_fresh_venv:  Make a venv and pip install the wheel
    - check_reported_version:         Run ``coursewright --version``
    - check_bundled_data_loads:       Load a data file from the install
    - main:                           Orchestrates the flow
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent

# Reuse the version reader instead of parsing pyproject.toml twice.
sys.path.insert(0, str(REPOSITORY_ROOT))
from cantrips.check_release_version import (  # noqa: E402
    PYPROJECT_PATH,
    read_pyproject_version,
)

# One data file that only works if [tool.setuptools.package-data] is
# right.  It is the file whose loss first taught us to test this (see
# tests/test_packaging.py).
BUNDLED_DATA_PACKAGE = "coursewright.design.standards"
BUNDLED_DATA_FILE_NAME = "oscqr_evidence.toml"


class InstallCheckFailure(Exception):
    """A step of the install check failed; the message says which."""


def build_argument_parser() -> argparse.ArgumentParser:
    """Define the command line: an optional folder holding a built wheel."""
    parser = argparse.ArgumentParser(
        description="Install this project's wheel into a fresh venv and smoke-test it.",
    )
    parser.add_argument(
        "--dist",
        type=Path,
        default=None,
        help="folder with exactly one built wheel; omit to build one now",
    )
    return parser


def display_cantrip_header(cantrip_name: str) -> None:
    """Print a header announcing which cantrip is running."""
    border = "=" * 40
    print(f"\n{border}")
    print(f"  Cantrip: {cantrip_name}")
    print(f"{border}\n")


def run_step(
    step_description: str,
    command: list[str],
    working_directory: Path,
) -> str:
    """Run one command and return its standard output.

    Output is captured so a passing step stays quiet; on failure it is
    printed in full, because that output is the only clue to the cause.

    Raises:
        InstallCheckFailure: The command exited with a non-zero status.
    """
    print(f"--- {step_description} ---")
    sys.stdout.flush()
    completed = subprocess.run(
        command,
        cwd=working_directory,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        print(completed.stdout)
        print(completed.stderr, file=sys.stderr)
        raise InstallCheckFailure(f"{step_description} failed (exit {completed.returncode})")
    return completed.stdout


def build_wheel_into(output_directory: Path) -> None:
    """Build a wheel from this checkout into ``output_directory``.

    ``python -m build`` builds in an isolated environment, so the result
    does not depend on what happens to be installed in this one.
    """
    run_step(
        "Building the wheel",
        [sys.executable, "-m", "build", "--wheel", "--outdir", str(output_directory)],
        working_directory=REPOSITORY_ROOT,
    )


def find_single_wheel(dist_directory: Path) -> Path:
    """Return the only ``.whl`` file in ``dist_directory``.

    Raises:
        InstallCheckFailure: There is no wheel, or more than one, so
            it is unclear which one would be uploaded.
    """
    wheels = sorted(dist_directory.glob("*.whl"))
    if len(wheels) != 1:
        found = ", ".join(wheel.name for wheel in wheels) or "none"
        raise InstallCheckFailure(
            f"expected exactly one wheel in {dist_directory}, found: {found}"
        )
    return wheels[0]


def virtualenv_executable(virtualenv_directory: Path, executable_name: str) -> Path:
    """Return the path of a program installed in a virtual environment.

    Windows keeps a venv's programs in ``Scripts\\`` with an ``.exe``
    suffix; every other platform keeps them in ``bin/`` with none.
    """
    if os.name == "nt":
        return virtualenv_directory / "Scripts" / f"{executable_name}.exe"
    return virtualenv_directory / "bin" / executable_name


def install_wheel_into_fresh_venv(wheel_path: Path, virtualenv_directory: Path) -> Path:
    """Create a new venv, install ``wheel_path`` into it, return its python."""
    run_step(
        "Creating a fresh virtual environment",
        [sys.executable, "-m", "venv", str(virtualenv_directory)],
        working_directory=virtualenv_directory.parent,
    )
    virtualenv_python = virtualenv_executable(virtualenv_directory, "python")
    run_step(
        f"Installing {wheel_path.name}",
        [str(virtualenv_python), "-m", "pip", "install", "--quiet", str(wheel_path.resolve())],
        working_directory=virtualenv_directory.parent,
    )
    return virtualenv_python


def check_reported_version(virtualenv_directory: Path, expected_version: str) -> None:
    """Run the installed ``coursewright --version`` and compare its answer.

    Running the console script also proves the entry point in
    ``[project.scripts]`` exists and the whole command tree imports.

    Raises:
        InstallCheckFailure: The command failed or reported another version.
    """
    coursewright_command = virtualenv_executable(virtualenv_directory, "coursewright")
    reported_output = run_step(
        "Running the installed coursewright --version",
        [str(coursewright_command), "--version"],
        working_directory=virtualenv_directory.parent,
    )
    expected_output = f"coursewright {expected_version}"
    if expected_output not in reported_output:
        raise InstallCheckFailure(
            f'expected "{expected_output}", '
            f'the installed command printed "{reported_output.strip()}"'
        )


def check_bundled_data_loads(virtualenv_python: Path) -> None:
    """Load a bundled data file from the installed package, not from src/.

    The check runs from the temporary folder, so ``src/`` is not on the
    import path and only the installed copy can answer.

    Raises:
        InstallCheckFailure: The data file is missing from the install.
    """
    loader_snippet = (
        "from importlib import resources; "
        f"data_file = resources.files('{BUNDLED_DATA_PACKAGE}') / '{BUNDLED_DATA_FILE_NAME}'; "
        "assert data_file.is_file(), data_file"
    )
    run_step(
        f"Loading {BUNDLED_DATA_FILE_NAME} from the installed package",
        [str(virtualenv_python), "-c", loader_snippet],
        working_directory=virtualenv_python.parent,
    )


def main() -> None:
    """Entry point -- build or find the wheel, install it, smoke-test it."""
    arguments = build_argument_parser().parse_args()
    display_cantrip_header("check-wheel-install")
    expected_version = read_pyproject_version(PYPROJECT_PATH)

    with tempfile.TemporaryDirectory(prefix="coursewright-install-") as scratch_name:
        scratch_directory = Path(scratch_name)
        try:
            dist_directory = arguments.dist
            if dist_directory is None:
                dist_directory = scratch_directory / "dist"
                build_wheel_into(dist_directory)
            wheel_path = find_single_wheel(dist_directory)

            virtualenv_directory = scratch_directory / "venv"
            virtualenv_python = install_wheel_into_fresh_venv(wheel_path, virtualenv_directory)
            check_reported_version(virtualenv_directory, expected_version)
            check_bundled_data_loads(virtualenv_python)
        except InstallCheckFailure as failure:
            print(f"\nINSTALL CHECK FAILED: {failure}")
            sys.exit(1)

    print(f"\nInstall check passed: {wheel_path.name} installs and runs.")


if __name__ == "__main__":
    main()
