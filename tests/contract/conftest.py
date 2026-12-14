"""Fixtures shared by the Canvas write-path contract tests.

Every contract test follows the same three steps:

1. **Arrange** a small synthetic course on a :class:`FakeCanvasServer`.
2. **Act** by running the real ``coursewright`` command line, exactly as an
   instructor would type it, through Typer's ``CliRunner``.
3. **Assert** the two write promises from :mod:`write_contract`.

The fixtures here do the plumbing for steps 1 and 2 so each test reads as
the scenario it checks and nothing else.
"""

from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from click.testing import Result
from fake_canvas_server import FakeCanvasServer
from typer.testing import CliRunner

import coursewright.ui.cli as cli_package
from coursewright.core.canvas.safe_write import default_backup_directory
from coursewright.core.config.settings import WORKSPACE_ENVIRONMENT_VARIABLE
from coursewright.ui.cli.main import app as coursewright_command_line

# The Canvas client factories the command modules import by name.  Each
# command looks the factory up in its *own* module namespace, so a fake has
# to be installed in every module that imported one.
CANVAS_CLIENT_FACTORY_NAMES = ("create_canvas_client",)


@pytest.fixture
def contract_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A private workspace for this test only, selected via the environment.

    The environment variable wins over every config file (see
    ``resolve_workspace_directory``), so no test can fall back to a real
    workspace on the machine running the suite.
    """
    workspace_directory = tmp_path / "private-workspace"
    workspace_directory.mkdir()
    monkeypatch.setenv(WORKSPACE_ENVIRONMENT_VARIABLE, str(workspace_directory))
    return workspace_directory


@pytest.fixture
def fake_canvas(contract_workspace: Path) -> FakeCanvasServer:
    """An empty fake Canvas that watches the workspace's backup folder."""
    return FakeCanvasServer(backup_directory=default_backup_directory(contract_workspace))


@pytest.fixture
def run_coursewright(
    fake_canvas: FakeCanvasServer, monkeypatch: pytest.MonkeyPatch
) -> Callable[..., Result]:
    """Return a function that runs ``coursewright <arguments>`` against the fake.

    Every command module's Canvas client factory is replaced by one that
    hands back a *real* ``CanvasClient`` wired to ``fake_canvas``, so the
    command, the library code below it and the client all run unchanged.

    Usage::

        result = run_coursewright(["ta", "honor-credit", "-c", "4242", "--execute"])
        result = run_coursewright([...], typed_input="y\\n")  # answers a prompt
    """
    real_client_wired_to_fake = fake_canvas.build_client()

    def build_client_for_fake(*_arguments: Any, **_keyword_arguments: Any) -> Any:
        return real_client_wired_to_fake

    for module_info in pkgutil.iter_modules(cli_package.__path__):
        command_module = importlib.import_module(f"{cli_package.__name__}.{module_info.name}")
        for factory_name in CANVAS_CLIENT_FACTORY_NAMES:
            if hasattr(command_module, factory_name):
                monkeypatch.setattr(command_module, factory_name, build_client_for_fake)
        # ``ta netacad-import`` reads a token file before building its
        # client; the fake needs no token, so skip the file read too.
        if hasattr(command_module, "load_api_key"):
            monkeypatch.setattr(command_module, "load_api_key", lambda *_a, **_k: "synthetic")

    def run(arguments: list[str], *, typed_input: str | None = None) -> Result:
        return CliRunner().invoke(coursewright_command_line, arguments, input=typed_input)

    return run
