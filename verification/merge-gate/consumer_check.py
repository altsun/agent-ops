#!/usr/bin/env python3
"""Offline consumer distribution and inventory integrity check."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

USES = re.compile(
    r"^altsun/agent-ops/\.github/workflows/merge-gate\.yml@([0-9a-f]{40})$"
)
HEAD_SHA = re.compile(r"^\$\{\{\s*needs\.resolve\.outputs\.head_sha\s*\}\}$")
BRIDGE = Path(".github/workflows/merge-gate-trigger.yml")
LOCAL = Path(".github/merge-gate/profile.v1.json")
CANONICAL = Path(".github/merge-gate/canonical-profile.v1.json")


def blob(root: Path, path: str) -> bytes:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "show", f"HEAD:{path}"],
            capture_output=True,
            check=True,
        )
        return result.stdout
    except (OSError, subprocess.CalledProcessError):
        return (root / path).read_bytes()


def fail(message: str) -> None:
    print(f"FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)


def _load_bridge(bridge: str) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(bridge)
    except yaml.YAMLError as error:
        raise ValueError("bridge is not valid YAML") from error
    if not isinstance(parsed, dict):
        raise ValueError("bridge root is not a mapping")
    return parsed


def _trigger_section(bridge: dict[str, Any]) -> dict[str, Any]:
    value = bridge.get("on")
    if value is None:
        value = bridge.get(True)
    return value if isinstance(value, dict) else {}


def _workflow_names(bridge: dict[str, Any]) -> list[Any]:
    workflow_run = _trigger_section(bridge).get("workflow_run")
    if not isinstance(workflow_run, dict):
        raise ValueError("workflow_run trigger is absent")
    names = workflow_run.get("workflows")
    if not isinstance(names, list):
        raise ValueError("workflow_run workflow list is absent")
    return names


def _reusable_workflow_pin(bridge: dict[str, Any]) -> str:
    jobs = bridge.get("jobs")
    if not isinstance(jobs, dict):
        raise ValueError("bridge does not contain a jobs mapping")
    calls: list[tuple[str, dict[str, Any]]] = []
    invalid_agent_ops_use = False
    for job in jobs.values():
        if not isinstance(job, dict):
            continue
        uses = job.get("uses")
        if not isinstance(uses, str):
            continue
        match = USES.fullmatch(uses)
        if match:
            calls.append((match.group(1), job))
        elif "agent-ops" in uses:
            invalid_agent_ops_use = True
    if invalid_agent_ops_use or len(calls) != 1:
        raise ValueError(
            "bridge does not contain a full-SHA reusable workflow pin and matching revision"
        )
    pin, job = calls[0]
    with_section = job.get("with")
    if not isinstance(with_section, dict):
        raise ValueError(
            "bridge does not contain a full-SHA reusable workflow pin and matching revision"
        )
    revision = with_section.get("policy-revision")
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError(
            "bridge does not contain a full-SHA reusable workflow pin and matching revision"
        )
    if pin != revision:
        raise ValueError("bridge workflow pin and policy revision differ")
    head_sha = with_section.get("head-sha")
    if not isinstance(head_sha, str) or not HEAD_SHA.fullmatch(head_sha.strip()):
        raise ValueError(
            "bridge does not pass the trusted resolved head-sha to the reusable workflow"
        )
    return pin


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--canonical-profile", type=Path)
    args = parser.parse_args(argv)
    root = args.repo_root.resolve()
    try:
        local = json.loads(blob(root, str(LOCAL)).decode("utf-8"))
        bridge = blob(root, str(BRIDGE)).decode("utf-8")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        fail(f"required distribution file is unreadable: {error}")
    if not isinstance(local, dict) or local.get("schema_version") != 1:
        fail("local profile schema_version is not 1")
    repository = local.get("repository")
    if not isinstance(repository, str) or not re.fullmatch(r"altsun/[A-Za-z0-9_.-]+", repository):
        fail("local profile repository is invalid")
    local_jobs = local.get("required_jobs")
    commands = local.get("test_commands")
    if (
        not isinstance(local_jobs, list)
        or not local_jobs
        or not isinstance(commands, list)
        or not commands
        or any(not isinstance(item, str) or not item.strip() for item in commands)
    ):
        fail("local profile has an empty or malformed inventory")
    try:
        bridge_data = _load_bridge(bridge)
        pin = _reusable_workflow_pin(bridge_data)
        bridge_workflows = _workflow_names(bridge_data)
    except ValueError as error:
        fail(str(error))
    if (
        not isinstance(bridge_workflows, list)
        or not bridge_workflows
        or any(not isinstance(item, str) or not item for item in bridge_workflows)
    ):
        fail("bridge workflow_run list is malformed")
    canonical_path = args.canonical_profile
    if canonical_path is None:
        canonical_path = root / CANONICAL
    try:
        canonical = json.loads(blob(root, str(CANONICAL)).decode("utf-8")) if canonical_path == root / CANONICAL else json.loads(canonical_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        if args.canonical_profile is None:
            fail(
                "canonical profile is required for a successful integrity check; "
                "pass --canonical-profile or provide .github/merge-gate/canonical-profile.v1.json "
                f"({error})"
            )
        fail(f"canonical profile is unreadable: {error}")
    if not isinstance(canonical, dict) or canonical.get("schema_version") != 1:
        fail("canonical profile schema_version is not 1")
    if canonical.get("repository") != repository:
        fail("canonical and local profile repositories differ")
    required = canonical.get("required_workflows")
    if not isinstance(required, list) or not required:
        fail("canonical mandatory workflow inventory is empty")
    required_names: set[str] = set()
    workflow_specs: list[tuple[str, set[str], str]] = []
    for item in required:
        if not isinstance(item, dict):
            fail("canonical required workflow is malformed")
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            fail("canonical required workflow is missing a non-empty string name")
        path = item.get("path")
        jobs = item.get("required_jobs")
        digest = item.get("file_sha256")
        if (
            not isinstance(path, str)
            or not path.strip()
            or not isinstance(jobs, list)
            or not jobs
            or any(not isinstance(job, str) or not job.strip() for job in jobs)
            or not isinstance(digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
        ):
            fail("canonical required workflow has an invalid identity or job list")
        required_names.add(name)
        workflow_specs.append((path, set(jobs), digest))
    if not required_names.issubset(set(bridge_workflows)):
        fail("bridge workflow_run list omits one or more required workflow names")
    canonical_jobs: dict[str, set[str]] = {}
    checked_files: list[str] = []
    for path, jobs, digest in workflow_specs:
        actual = hashlib.sha256(blob(root, path)).hexdigest()
        if actual != digest:
            fail(f"workflow file digest drifted for {path}")
        canonical_jobs[path] = jobs
        checked_files.append(path)
    local_by_path: dict[str, set[str]] = {}
    for item in local_jobs:
        if not isinstance(item, dict):
            fail("local required job is malformed")
        path = item.get("workflow_path")
        name = item.get("name")
        if (
            not isinstance(path, str)
            or not path.strip()
            or not isinstance(name, str)
            or not name.strip()
        ):
            fail("local required job is missing workflow_path or name")
        local_by_path.setdefault(path, set()).add(name)
    for path, jobs in canonical_jobs.items():
        if not jobs.issubset(local_by_path.get(path, set())):
            fail(f"local profile removes canonical jobs for {path}")
    canonical_digest = hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    output: dict[str, Any] = {
        "schema_version": 1,
        "ok": True,
        "repository": repository,
        "pin": pin,
        "local_profile_sha256": hashlib.sha256(
            json.dumps(local, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest(),
        "canonical_profile_sha256": canonical_digest,
        "required_jobs": len(local_jobs),
    }
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
