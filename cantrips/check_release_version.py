#!/usr/bin/env python3
"""
CANTRIP: check-release-version

PURPOSE:
    Make sure every place that states Coursewright's version agrees,
    so a release never ships one number on PyPI and another in
    ``coursewright --version``.

    The version is written down in two files:
      * ``pyproject.toml``  -- ``[project] version``, which is what pip,
        PyPI and the built wheel's file name use;
      * ``src/coursewright/__init__.py`` -- ``__version__``, which is
        what the running program reports.

    With no arguments the cantrip checks that those two agree.  That is
    the ``version`` stage of the gate (verify.toml), so a release
    commit that bumps one file and forgets the other fails in seconds.

    With ``--tag`` it also checks a git tag against them.  The publish
    workflow passes the tag that triggered it, so pushing ``v0.3.0``
    while the files still say ``0.2.0`` stops the release before
    anything is built or uploaded.

    Neither file is imported: ``pyproject.toml`` is read with the
    standard library's ``tomllib`` and ``__init__.py`` is parsed with
    ``ast``.  Importing the package would pull in its runtime
    dependencies, and this check must run before they are installed.

USAGE:
    python cantrips/check_release_version.py
    python cantrips/check_release_version.py --tag v0.3.0

DEPENDENCIES:
    - Python 3.11+ (standard library only)

FUNCTIONS (quick map):
    - build_argument_parser:        Defines the optional --tag flag
    - display_cantrip_header:       Announces which cantrip is running
    - read_pyproject_version:       The version pip and PyPI will see
    - read_package_dunder_version:  The version the program reports
    - version_from_release_tag:     Strip the leading "v" from a tag
    - find_version_disagreements:   Every mismatch, as readable lines
    - main:                         Orchestrates the flow, sets exit code
"""

from __future__ import annotations

import argparse
import ast
import sys
import tomllib
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
PYPROJECT_PATH = REPOSITORY_ROOT / "pyproject.toml"
PACKAGE_INIT_PATH = REPOSITORY_ROOT / "src" / "coursewright" / "__init__.py"

# Release tags are written "v" + the version, e.g. "v0.3.0".  The
# publish workflow only runs for tags that start with this prefix.
RELEASE_TAG_PREFIX = "v"


def build_argument_parser() -> argparse.ArgumentParser:
    """Define the command line: one optional release tag to compare."""
    parser = argparse.ArgumentParser(
        description="Check that pyproject.toml, __init__.py and a tag agree.",
    )
    parser.add_argument(
        "--tag",
        default=None,
        help='release tag to compare as well, for example "v0.3.0"',
    )
    return parser


def display_cantrip_header(cantrip_name: str) -> None:
    """Print a header announcing which cantrip is running."""
    border = "=" * 40
    print(f"\n{border}")
    print(f"  Cantrip: {cantrip_name}")
    print(f"{border}\n")


def read_pyproject_version(pyproject_path: Path) -> str:
    """Return ``[project] version`` from a ``pyproject.toml`` file.

    Raises:
        KeyError: The file has no ``[project] version`` entry, which
            would also make the package impossible to build.
    """
    with pyproject_path.open("rb") as pyproject_file:
        pyproject_table = tomllib.load(pyproject_file)
    return str(pyproject_table["project"]["version"])


def read_package_dunder_version(package_init_path: Path) -> str:
    """Return the string assigned to ``__version__`` in an ``__init__.py``.

    The file is parsed, not imported, so this works before the
    package's dependencies are installed.  Only a plain assignment of a
    string literal counts: ``__version__ = "0.3.0"``.

    Raises:
        ValueError: No such assignment exists in the file.
    """
    module_tree = ast.parse(package_init_path.read_text(encoding="utf-8"))
    for statement in module_tree.body:
        if not isinstance(statement, ast.Assign):
            continue
        assigns_dunder_version = any(
            isinstance(target, ast.Name) and target.id == "__version__"
            for target in statement.targets
        )
        assigned_value = statement.value
        is_string_literal = isinstance(assigned_value, ast.Constant) and isinstance(
            assigned_value.value, str
        )
        if assigns_dunder_version and is_string_literal:
            return assigned_value.value
    raise ValueError(f'no __version__ = "..." assignment in {package_init_path}')


def version_from_release_tag(release_tag: str) -> str:
    """Return the version a release tag names: ``"v0.3.0"`` -> ``"0.3.0"``.

    Raises:
        ValueError: The tag does not start with the release prefix, so
            it is not a release tag at all.
    """
    if not release_tag.startswith(RELEASE_TAG_PREFIX):
        raise ValueError(
            f'release tags start with "{RELEASE_TAG_PREFIX}", got "{release_tag}"'
        )
    return release_tag.removeprefix(RELEASE_TAG_PREFIX)


def find_version_disagreements(
    pyproject_version: str,
    package_version: str,
    tag_version: str | None,
) -> list[str]:
    """Return one readable line per source that disagrees with pyproject.toml.

    ``pyproject.toml`` is the reference because it is what PyPI shows.
    An empty list means every source agrees.
    """
    disagreements: list[str] = []
    if package_version != pyproject_version:
        disagreements.append(
            f"src/coursewright/__init__.py says {package_version}, "
            f"pyproject.toml says {pyproject_version}"
        )
    if tag_version is not None and tag_version != pyproject_version:
        disagreements.append(
            f"the release tag says {tag_version}, pyproject.toml says {pyproject_version}"
        )
    return disagreements


def main() -> None:
    """Entry point -- compare every version source and set the exit code."""
    arguments = build_argument_parser().parse_args()
    display_cantrip_header("check-release-version")

    pyproject_version = read_pyproject_version(PYPROJECT_PATH)
    package_version = read_package_dunder_version(PACKAGE_INIT_PATH)
    tag_version = None
    if arguments.tag is not None:
        try:
            tag_version = version_from_release_tag(arguments.tag)
        except ValueError as error:
            print(f"ERROR: {error}")
            sys.exit(1)

    print(f"pyproject.toml           {pyproject_version}")
    print(f"coursewright.__version__ {package_version}")
    if tag_version is not None:
        print(f"release tag              {tag_version}  ({arguments.tag})")
    print()

    disagreements = find_version_disagreements(pyproject_version, package_version, tag_version)
    if disagreements:
        for disagreement in disagreements:
            print(f"MISMATCH: {disagreement}")
        print("\nBump every version source together, then try again.")
        sys.exit(1)

    print("Versions agree.")


if __name__ == "__main__":
    main()
