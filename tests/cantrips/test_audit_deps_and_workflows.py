"""Tests for cantrips/audit_deps.py, cantrips/audit_workflows.py, and .github/workflows/."""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cantrips import audit_deps, audit_workflows  # noqa: E402


def test_collect_requirements_files_finds_root_and_cantrips_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "requirements.txt").write_text("httpx>=0.25\n", encoding="utf-8")
    cantrips_dir = tmp_path / "cantrips"
    cantrips_dir.mkdir()
    (cantrips_dir / "requirements.txt").write_text("ruff>=0.6\n", encoding="utf-8")

    monkeypatch.setattr(audit_deps, "_REPO_ROOT", tmp_path)
    found = audit_deps.collect_requirements_files()
    assert [path.relative_to(tmp_path).as_posix() for path in found] == [
        "requirements.txt",
        "cantrips/requirements.txt",
    ]


def test_run_audit_invokes_pip_audit_with_fix_dry_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    req = tmp_path / "requirements.txt"
    req.write_text("httpx>=0.25\n", encoding="utf-8")
    recorded_commands: list[list[str]] = []

    def fake_run(command: list[str], check: bool = False) -> subprocess.CompletedProcess:
        recorded_commands.append(command)
        return subprocess.CompletedProcess(args=command, returncode=0)

    monkeypatch.setattr(audit_deps, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(subprocess, "run", fake_run)

    exit_code = audit_deps.run_audit(req, fix_dry_run=True)
    assert exit_code == 0
    assert recorded_commands == [
        [sys.executable, "-m", "pip_audit", "-r", str(req), "--fix", "--dry-run"]
    ]


def test_run_environment_audit_tolerates_offline_dns_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_run(*args, **kwargs) -> subprocess.CompletedProcess:
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=1,
            stdout="",
            stderr="Temporary failure in name resolution",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert audit_deps.run_environment_audit(fix_dry_run=False) == 0


def test_run_environment_audit_fails_on_vulnerability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_run(*args, **kwargs) -> subprocess.CompletedProcess:
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=1,
            stdout="Found 1 known vulnerability in 1 package",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert audit_deps.run_environment_audit(fix_dry_run=False) == 1


def test_find_zizmor_executable_searches_candidate_directories(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    binary_name = "zizmor.exe" if audit_workflows.os.name == "nt" else "zizmor"
    fake_binary = tmp_path / binary_name
    fake_binary.write_text("#!/bin/sh\n", encoding="utf-8")

    monkeypatch.setattr(
        audit_workflows,
        "candidate_script_directories",
        lambda: [tmp_path / "empty", tmp_path],
    )
    assert audit_workflows.find_zizmor_executable() == fake_binary


# The one write permission a workflow may hold.  Trusted publishing to
# PyPI needs GitHub to mint an identity token for the job doing the
# upload ("id-token: write").  It lets the job prove who it is; it does
# not let the job change the repository.
TRUSTED_PUBLISHING_PERMISSION = ("id-token", "write")


def write_permissions_beyond_trusted_publishing(job: dict) -> list[str]:
    """Return the job's write grants, leaving out a permitted id-token grant.

    ``id-token: write`` is permitted only in a job that runs in a named
    deployment environment, because the environment is where a person
    sets a required reviewer and where PyPI's trusted-publisher entry
    points.  Without one, any job could ask for an upload token.
    """
    job_permissions = job.get("permissions", {})
    if not isinstance(job_permissions, dict):
        return []
    job_has_environment = bool(job.get("environment"))
    offending_grants: list[str] = []
    for scope_name, access_level in job_permissions.items():
        if access_level != "write":
            continue
        is_trusted_publishing = (scope_name, access_level) == TRUSTED_PUBLISHING_PERMISSION
        if is_trusted_publishing and job_has_environment:
            continue
        offending_grants.append(f"{scope_name}: {access_level}")
    return offending_grants


def load_every_workflow() -> list[tuple[Path, dict]]:
    """Return (path, parsed YAML) for every workflow file in the repo."""
    workflows_dir = REPO_ROOT / ".github" / "workflows"
    workflow_files = sorted(workflows_dir.glob("*.yml")) + sorted(
        workflows_dir.glob("*.yaml")
    )
    assert workflow_files, "Expected at least one workflow in .github/workflows/"
    return [
        (path, yaml.safe_load(path.read_text(encoding="utf-8"))) for path in workflow_files
    ]


def test_workflows_have_no_write_permissions_or_pull_request_target() -> None:
    """Acceptance 4: no workflow has write permissions or uses pull_request_target.

    The single exception is ``id-token: write`` in a job that runs in a
    deployment environment (trusted publishing, see publish.yml).
    """
    for workflow_path, parsed in load_every_workflow():
        raw_text = workflow_path.read_text(encoding="utf-8")
        assert "pull_request_target" not in raw_text, (
            f"{workflow_path.name} must not use pull_request_target"
        )
        triggers = parsed.get("on") or parsed.get(True) or {}
        assert "pull_request_target" not in triggers

        top_permissions = parsed.get("permissions", {})
        assert top_permissions != "write-all"
        if isinstance(top_permissions, dict):
            assert "write" not in top_permissions.values()

        for job_name, job in parsed.get("jobs", {}).items():
            job_permissions = job.get("permissions", {})
            assert job_permissions != "write-all", (
                f"{workflow_path.name}:{job_name} uses write-all"
            )
            assert not write_permissions_beyond_trusted_publishing(job), (
                f"{workflow_path.name}:{job_name} grants write permission"
            )


def test_id_token_write_without_an_environment_is_rejected() -> None:
    job_without_environment = {"permissions": {"contents": "read", "id-token": "write"}}
    assert write_permissions_beyond_trusted_publishing(job_without_environment) == [
        "id-token: write"
    ]


def test_id_token_write_inside_an_environment_is_allowed() -> None:
    publishing_job = {
        "environment": {"name": "pypi"},
        "permissions": {"contents": "read", "id-token": "write"},
    }
    assert write_permissions_beyond_trusted_publishing(publishing_job) == []


def test_an_environment_does_not_excuse_other_write_permissions() -> None:
    publishing_job = {
        "environment": "pypi",
        "permissions": {"contents": "write", "id-token": "write"},
    }
    assert write_permissions_beyond_trusted_publishing(publishing_job) == ["contents: write"]


def test_only_the_tag_triggered_publish_job_can_mint_identity_tokens() -> None:
    jobs_with_identity_tokens: list[str] = []
    for workflow_path, parsed in load_every_workflow():
        for job_name, job in parsed.get("jobs", {}).items():
            if job.get("permissions", {}).get("id-token") == "write":
                jobs_with_identity_tokens.append(f"{workflow_path.name}:{job_name}")
    assert jobs_with_identity_tokens == ["publish.yml:publish"]

    publish_workflow = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8")
    )
    publish_triggers = publish_workflow.get("on") or publish_workflow.get(True)
    # Publishing starts from a pushed release tag only -- never from a
    # pull request, whose code anyone can propose.
    assert publish_triggers == {"push": {"tags": ["v*"]}}


def test_publish_job_installs_only_hash_pinned_packages() -> None:
    # Every step of the publish job could mint an upload token, so any
    # package it installs must be pinned by hash.
    publish_workflow = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8")
    )
    install_commands = [
        step["run"]
        for step in publish_workflow["jobs"]["publish"]["steps"]
        if "pip install" in step.get("run", "")
    ]
    assert install_commands, "expected the publish job to install its tools"
    for install_command in install_commands:
        assert "--require-hashes" in install_command, install_command


def test_ci_matrix_tests_every_python_the_package_claims_to_support() -> None:
    with (REPO_ROOT / "pyproject.toml").open("rb") as pyproject_file:
        classifiers = tomllib.load(pyproject_file)["project"]["classifiers"]
    classifier_prefix = "Programming Language :: Python :: 3."
    claimed_pythons = sorted(
        classifier.removeprefix("Programming Language :: Python :: ")
        for classifier in classifiers
        if classifier.startswith(classifier_prefix)
    )
    ci_workflow = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    )
    matrix = ci_workflow["jobs"]["install-matrix"]["strategy"]["matrix"]
    assert sorted(matrix["python-version"]) == claimed_pythons
    assert sorted(matrix["operating-system"]) == [
        "macos-latest",
        "ubuntu-latest",
        "windows-latest",
    ]
