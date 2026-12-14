"""Suite-wide test isolation."""

from __future__ import annotations

import os

import pytest
import rich.console

# Typer decides once, when it is first imported, whether to force terminal
# styling on its help output, and it does so whenever GITHUB_ACTIONS,
# FORCE_COLOR or PY_COLORS is set.  Styled help splits option names with
# escape codes ("--" + codes + "execute"), so every test that reads --help
# passed locally and failed in CI.  This must run before any test module
# imports Typer, which is why it is here at import time and not in a fixture.
os.environ["_TYPER_FORCE_DISABLE_TERMINAL"] = "1"

# Rich has the same kind of import-time decision on Windows.  Each CLI
# module builds its ``Console()`` when imported, and on Windows Rich asks
# the real console whether it understands escape sequences.  A CI runner
# (or any redirected output) answers no, so Rich switches to "legacy
# Windows" mode: one column narrower and ASCII progress bars.  Tests that
# read rendered output were written for a modern terminal -- which is what
# Windows Terminal and the VS Code terminal are -- so every console in the
# suite is built as one.  Elsewhere this changes nothing: the check always
# answers False off Windows.
rich.console.detect_legacy_windows = lambda: False


@pytest.fixture(autouse=True)
def _isolated_working_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Run every test from its own empty directory.

    ``AppConfig.load_from_file()`` creates a default ``config.yaml`` in the
    current directory when none exists, and the CLI and TUI call it at
    startup.  Without this, any test that boots the app writes that file into
    the repository root, where the secrets gate stage then flags it.
    """
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))

