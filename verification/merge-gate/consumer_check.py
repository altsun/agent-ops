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

USES = re.compile(
    r"uses:\s+altsun/agent-ops/\.github/workflows/merge-gate\.yml@([0-9a-f]{40})"
)
REVISION = re.compile(r"policy-revision:\s*([0-9a-f]{40})")
HEAD_SHA = re.compile(r"head-sha:\s*\$\{\{\s*needs\.resolve\.outputs\.head_sha\s*\}\}")
WORKFLOWS_INLINE = re.compile(r"^\s*workflows:\s*(\[[^\n]*\])\s*$", re.MULTILINE)
WORKFLOWS_BLOCK = re.compile(
    r"^\s*workflows:\s*\n((?:[ \t]*-[ \t]*[^\n]+\n?)+)", re.MULTILINE
)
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


def _workflow_names(bridge: str) -> list[Any]:
    inline = WORKFLOWS_INLINE.search(bridge)
    if inline:
        try:
            value = json.loads(inline.group(1))
        except json.JSONDecodeError as error:
            raise ValueError("workflow list is not a JSON-style array") from error
        return value if isinstance(value, list) else []
    block = WORKFLOWS_BLOCK.search(bridge)
    if not block:
        raise ValueError("workflow_run workflow list is absent")
    names: list[str] = []
    for line in block.group(1).splitlines():
        token = re.sub(r"^\s*-\s*", "", line).strip()
        if not token:
            continue
        if token.startswith('"'):
            try:
                value = json.loads(token)
            except json.JSONDecodeError as error:
                raise ValueError("quoted workflow name is malformed") from error
            if not isinstance(value, str):
                raise ValueError("workflow name is not a string")
            names.append(value)
        elif token.startswith("'") and token.endswith("'") and len(token) >= 2:
            names.append(token[1:-1].replace("''", "'"))
        else:
            names.append(token)
    return names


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
    pin_match = USES.search(bridge)
    revision_match = REVISION.search(bridge)
    if not pin_match or not revision_match:
        fail("bridge does not contain a full-SHA reusable workflow pin and matching revision")
    pin = pin_match.group(1)
    if pin != revision_match.group(1):
        fail("bridge workflow pin and policy revision differ")
    if not HEAD_SHA.search(bridge):
        fail("bridge does not pass the trusted resolved head-sha to the reusable workflow")
    try:
        bridge_workflows = _workflow_names(bridge)
    except ValueError as error:
        fail(f"bridge workflow_run list is invalid: {error}")
    if (
        not isinstance(bridge_workflows, list)
        or not bridge_workflows
        or any(not isinstance(item, str) or not item for item in bridge_workflows)
    ):
        fail("bridge workflow_run list is malformed")
    canonical_path = args.canonical_profile
    if canonical_path is None and (root / CANONICAL).exists():
        canonical_path = root / CANONICAL
    canonical_digest = None
    if canonical_path is not None:
        try:
            canonical = json.loads(blob(root, str(CANONICAL)).decode("utf-8")) if canonical_path == root / CANONICAL else json.loads(canonical_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            fail(f"canonical profile is unreadable: {error}")
        if not isinstance(canonical, dict) or canonical.get("schema_version") != 1:
            fail("canonical profile schema_version is not 1")
        if canonical.get("repository") != repository:
            fail("canonical and local profile repositories differ")
        required = canonical.get("required_workflows")
        if not isinstance(required, list) or not required:
            fail("canonical mandatory workflow inventory is empty")
        required_names = {
            item.get("name")
            for item in required
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        }
        if not required_names.issubset(set(bridge_workflows)):
            fail("bridge workflow_run list omits one or more required workflow names")
        canonical_jobs: dict[str, set[str]] = {}
        checked_files: list[str] = []
        for item in required:
            if not isinstance(item, dict):
                fail("canonical required workflow is malformed")
            path = item.get("path")
            jobs = item.get("required_jobs")
            digest = item.get("file_sha256")
            if (
                not isinstance(path, str)
                or not isinstance(jobs, list)
                or not jobs
                or not isinstance(digest, str)
                or not re.fullmatch(r"[0-9a-f]{64}", digest)
            ):
                fail("canonical required workflow has an invalid identity or job list")
            actual = hashlib.sha256(blob(root, path)).hexdigest()
            if actual != digest:
                fail(f"workflow file digest drifted for {path}")
            canonical_jobs[path] = set(jobs)
            checked_files.append(path)
        local_by_path: dict[str, set[str]] = {}
        for item in local_jobs:
            if not isinstance(item, dict):
                fail("local required job is malformed")
            path = item.get("workflow_path")
            name = item.get("name")
            if not isinstance(path, str) or not isinstance(name, str):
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
