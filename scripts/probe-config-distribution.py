"""Produce or compare sanitized, offline distribution evidence from synthetic projects."""

import argparse
import json
import os
import platform
import re
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from agentops.catalog import config_status, distribute, fingerprint, read_yaml, resolve, section
from agentops.settings import load_settings

PROJECT = "54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c"
STABLE_FIELDS = ("project_id", "manifest_hash", "catalog_commit", "config_revision",
                 "renderer_version", "skills", "managed_outputs")
SHA256 = re.compile(r"sha256:[0-9a-f]{64}\Z")
COMMIT = re.compile(r"[0-9a-f]{40}\Z")


def git_env():
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ATTR_NOSYSTEM="1",
               GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="file")
    return env


def git_local(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], env=git_env(), check=True,
                          capture_output=True, text=True, timeout=30).stdout.strip()


def make_report(repo, commit, device_id, manual_eol):
    if manual_eol not in ("lf", "crlf"):
        raise ValueError("invalid_manual_eol")
    if not COMMIT.fullmatch(commit):
        raise ValueError("full_catalog_commit_required")
    device_id = str(UUID(device_id))
    with tempfile.TemporaryDirectory(prefix="agentops distribution ") as directory:
        root = Path(directory).resolve()
        source, project, data = root / "catalog", root / "project", root / "user"
        project.mkdir()
        data.mkdir()
        # Local clone only. Keep source checkout and existing user settings untouched.
        git_local(root, "clone", "--no-local", "--no-checkout", str(repo.resolve()), str(source))
        git_local(source, "checkout", "--detach", commit)
        if git_local(source, "rev-parse", "HEAD") != commit:
            raise ValueError("catalog_commit_mismatch")
        (data / "config.json").write_text(json.dumps({
            "device_id": device_id, "api_url": "http://127.0.0.1:1", "environment": "test",
        }), encoding="utf-8")
        manifest = project / ".agentops.yaml"
        manifest.write_bytes((f"schema_version: 1\nproject:\n  id: {PROJECT}\n"
                              f"  slug: synthetic\ncatalog:\n  ref: {commit}\n"
                              "  profile: backend-python\n").encode())
        manual = b"Synthetic manual instructions." + (b"\r\n" if manual_eol == "crlf" else b"\n")
        agents = project / "AGENTS.md"
        agents.write_bytes(manual)
        with (patch.dict(os.environ, git_env(), clear=True),
              patch("agentops.catalog.user_data_path", return_value=data)):
            resolved = resolve(source, project)
            distribute(project, resolved, dry_run=False, adopt=True)
            status = config_status(project)
            noop = distribute(project, resolved) == ""
        lock = json.loads((project / ".agentops.lock.json").read_text(encoding="utf-8"))
        actual = {}
        outputs = []
        for item in lock["managed_outputs"]:
            content = (project / item["path"]).read_bytes().decode("utf-8")
            if item["mode"] == "section":
                content = section(content)
            if content is None:
                raise ValueError("missing_managed_section")
            actual[item["path"]] = content
            outputs.append({**item, "content_hash": fingerprint(content)})
        skills = [{"name": item["name"], "content_hash": fingerprint({
            path: content for path, content in actual.items()
            if path.startswith(f'.agents/skills/{item["name"]}/')
        })} for item in lock["skills"]]
        source_eol = {}
        for path in ("config/defaults.yaml", "catalog/rules/core/coding.md",
                     "catalog/skills/fix-bug/SKILL.md"):
            raw = (source / path).read_bytes()
            source_eol[path] = ("mixed" if b"\r\n" in raw and b"\n" in raw.replace(b"\r\n", b"")
                                else "crlf" if b"\r\n" in raw else "lf")
        observed = (status["status"] == "synced" and not resolved["unreproducible"] and noop
                    and agents.read_bytes().startswith(manual) and actual == resolved["files"]
                    and outputs == lock["managed_outputs"] and skills == lock["skills"])
        return {"schema_version": 1, "evidence": "synthetic_distribution_on_local_runtime",
                "os": platform.system(), "python": platform.python_version(),
                "probe_device_id": load_settings(data).device_id, "project_id": PROJECT,
                "manifest_hash": fingerprint(read_yaml(manifest)), "catalog_commit": commit,
                "config_revision": lock["config_revision"],
                "renderer_version": lock["renderer_version"],
                "skills": skills, "managed_outputs": outputs, "source_eol": source_eol,
                "manual_eol": manual_eol, "observed": observed}


def valid_report(report):
    try:
        return (report["schema_version"] == 1
                and report["evidence"] == "synthetic_distribution_on_local_runtime"
                and report["observed"] is True
                and str(UUID(report["probe_device_id"])) == report["probe_device_id"]
                and report["project_id"] == PROJECT
                and COMMIT.fullmatch(report["catalog_commit"]) is not None
                and all(SHA256.fullmatch(report[field]) for field in
                        ("manifest_hash", "config_revision"))
                and isinstance(report["renderer_version"], str)
                and all(isinstance(report[field], list) and report[field]
                        and all(SHA256.fullmatch(item["content_hash"]) for item in report[field])
                        for field in ("skills", "managed_outputs")))
    except (KeyError, ValueError, TypeError, AttributeError):
        return False


def compare(first, second):
    valid = valid_report(first) and valid_report(second)
    differences = [field for field in STABLE_FIELDS if first.get(field) != second.get(field)]
    distinct = valid and first["probe_device_id"] != second["probe_device_id"]
    return {"evidence": "comparison_of_reported_local_runs", "reports_valid": valid,
            "distinct_probe_device_ids": distinct, "different_fields": differences,
            "observed": valid and distinct and not differences,
            "physical_device_identity_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    probe = sub.add_parser("probe")
    probe.add_argument("--catalog", type=Path, required=True)
    probe.add_argument("--commit", required=True)
    probe.add_argument("--device-id", required=True, help="Synthetic UUID, unique per test device")
    probe.add_argument("--manual-eol", choices=("lf", "crlf"),
                       default="crlf" if os.name == "nt" else "lf")
    check = sub.add_parser("compare")
    check.add_argument("first", type=Path)
    check.add_argument("second", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "probe":
            report = make_report(args.catalog, args.commit, args.device_id, args.manual_eol)
        else:
            reports = [json.loads(path.read_text(encoding="utf-8-sig"))
                       for path in (args.first, args.second)]
            if not all(isinstance(value, dict) for value in reports):
                raise ValueError("invalid_report")
            report = compare(*reports)
    except (OSError, ValueError, subprocess.SubprocessError):
        # Never print raw exceptions, personal paths, or catalog text.
        print(json.dumps({"observed": False, "error": "probe_or_comparison_failed"}))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["observed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
