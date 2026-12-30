"""Fail-closed local release gate: verify CI, provenance and allowlisted package.

The gate reuses the existing tag CI result as evidence and invokes the existing
`verification/provenance/check.py` in authenticated-record comparison mode. It
never publishes, creates tags or contacts GitHub.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import release_package
from release_package import ReleaseError, canonical_json, require, sha256_hex

EXPECTED_REPOSITORY = "altsun/agent-ops"
EXPECTED_WORKFLOW = "checks"
EXPECTED_WORKFLOW_PATH = ".github/workflows/ci.yml"
# Exact reviewed checks workflow accepts push branches [main] and tags [**].
# A different workflow requires independent review before a release.
REVIEWED_CI_SHA256 = "3675fa95e326f4fa115bdcf0a92c5267efeb1077281e371cf3f914f3902e584a"
PROVENANCE_FIELDS = {
    "repository",
    "tag",
    "commit",
    "tag_object",
    "source_sha256",
    "evidence_sha256",
}
REQUIRED_GATES = (
    "repository_exact",
    "checkout_exact",
    "version_exact",
    "tag_exact",
    "ci_present",
    "ci_identity",
    "ci_success",
    "provenance_present",
    "provenance_binding",
    "provenance_verified",
    "package_verified",
)


def decide(gates: dict[str, bool | None]) -> str:
    return "accept" if all(gates.get(name) is True for name in REQUIRED_GATES) else "reject"


def _read_file(path: Path, code: str) -> bytes:
    try:
        require(path.is_file(), code)
        data = path.read_bytes()
    except OSError as error:
        raise ReleaseError(code) from error
    require(bool(data), code)
    return data


def _parse_json(data: bytes, code: str) -> Any:
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ReleaseError(code) from error


def _git_output(repo: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_ALLOW_PROTOCOL="",
        GIT_NO_LAZY_FETCH="1",
        GIT_TERMINAL_PROMPT="0",
        GIT_ATTR_NOSYSTEM="1",
    )
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            env=env,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise ReleaseError("git_unavailable") from error
    require(result.returncode == 0, "git_command_failed")
    try:
        return result.stdout.decode("utf-8").strip()
    except UnicodeDecodeError as error:
        raise ReleaseError("git_output_not_utf8") from error


def validate_ci_identity(value: Any, repository: str, tag: str, commit: str) -> None:
    require(isinstance(value, dict), "invalid_ci_evidence")
    require(set(value) == release_package.CI_REQUIRED, "invalid_ci_evidence_fields")
    require(value.get("repository") == repository, "ci_repository_mismatch")
    require(value.get("workflow") == EXPECTED_WORKFLOW, "ci_workflow_mismatch")
    require(value.get("workflow_path") == EXPECTED_WORKFLOW_PATH, "ci_workflow_path_mismatch")
    require(value.get("event") == "push", "ci_event_mismatch")
    require(value.get("head_sha") == commit, "ci_commit_mismatch")
    require(value.get("head_branch") == tag, "ci_tag_mismatch")


def validate_provenance_binding(
    record: Any,
    metadata: dict[str, Any],
    archive_bytes: bytes,
    evidence_bytes: bytes,
) -> dict[str, Any]:
    release_package.validate_provenance_record(record, metadata)
    require(record["source_sha256"] == sha256_hex(archive_bytes), "provenance_source_mismatch")
    require(record["evidence_sha256"] == sha256_hex(evidence_bytes), "provenance_evidence_mismatch")
    return record


def run_provenance_check(
    repo_root: Path,
    repository: str,
    tag: str,
    commit: str,
    expected: Path,
    signers: Path,
    archive: Path,
    evidence: Path,
    github_merge_authority: Path | None = None,
    github_merge_signature: Path | None = None,
    github_merge_principal: str | None = None,
    github_webflow_key: Path | None = None,
    ci_binding: tuple[str, int, int] | None = None,
) -> None:
    checker = repo_root / "verification/provenance/check.py"
    require(checker.is_file(), "provenance_checker_unavailable")
    require(
        _read_file(checker, "provenance_checker_unavailable")
        == release_package._read_metadata_blob(repo_root, commit, "verification/provenance/check.py"),
        "provenance_checker_source_mismatch",
    )
    interpreter = [sys.executable, "-I", "-B"] + (["-O"] if sys.flags.optimize else [])
    optional = (github_merge_authority, github_merge_signature, github_merge_principal, github_webflow_key)
    require(all(value is not None for value in optional) or all(value is None for value in optional),
            "incomplete_github_merge_authority")
    extra = []
    if github_merge_authority is not None:
        require(ci_binding is not None, "missing_github_merge_ci_binding")
        digest, run_id, attempt = ci_binding
        require(type(run_id) is int and run_id > 0 and type(attempt) is int and attempt == 1,
                "invalid_github_merge_ci_binding")
        extra = ["--github-merge-authority", str(github_merge_authority.resolve()),
                 "--github-merge-signature", str(github_merge_signature.resolve()),
                 "--github-merge-principal", github_merge_principal,
                 "--github-webflow-key", str(github_webflow_key.resolve()),
                 "--github-merge-ci-sha256", digest,
                 "--github-merge-ci-run-id", str(run_id),
                 "--github-merge-ci-run-attempt", str(attempt)]
    try:
        result = subprocess.run(
            [
                *interpreter,
                str(checker),
                "--repo",
                repository,
                "--tag",
                tag,
                "--commit",
                commit,
                "--signers",
                str(signers),
                "--archive",
                str(archive),
                "--evidence",
                str(evidence),
                "--expected",
                str(expected),
                *extra,
            ],
            cwd=repo_root,
            capture_output=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise ReleaseError("provenance_checker_unavailable") from error
    if result.returncode != 0:
        code = "provenance_check_failed"
        stderr = result.stderr.decode("utf-8", errors="replace").strip()
        if stderr.startswith("Rejected: "):
            reason = stderr.removeprefix("Rejected: ").splitlines()[0]
            if reason and all(ch.isalnum() or ch in " _-:" for ch in reason):
                code = "provenance_check_failed:" + reason.replace(" ", "_")
        raise ReleaseError(code)


def _release_plan(result: dict[str, Any], ci: dict[str, Any], provenance: dict[str, Any],
                  repository: str) -> dict[str, Any]:
    body = (
        f"# agent-ops {result['tag']}\n\n"
        f"- Repository: `{repository}`\n"
        f"- Version: `{result['version']}`\n"
        f"- Commit: `{result['commit']}`\n"
        f"- Tag: `{result['tag']}`\n"
        f"- Tag object: `{result['tag_object']}`\n"
        f"- Source archive SHA-256: `{provenance['source_sha256']}`\n"
        f"- Evidence SHA-256: `{provenance['evidence_sha256']}`\n"
        f"- CI run: {ci['html_url']} (attempt {ci['run_attempt']})\n"
        f"- Package archive SHA-256: `{result['archive_sha256']}`\n\n"
        "Allowlisted catalog configuration package. Not a deployment or production attestation.\n"
    )
    assets = [
        {
            "name": Path(result["archive"]).name,
            "sha256": result["archive_sha256"],
            "size": Path(result["archive"]).stat().st_size,
        },
        {
            "name": Path(result["manifest"]).name,
            "sha256": result["manifest_sha256"],
            "size": Path(result["manifest"]).stat().st_size,
        },
        {
            "name": Path(result["checksum"]).name,
            "sha256": result["checksum_sha256"],
            "size": Path(result["checksum"]).stat().st_size,
        },
    ]
    assets.sort(key=lambda item: item["name"])
    return {
        "schema_version": 1,
        "repository": repository,
        "tag": result["tag"],
        "commit": result["commit"],
        "tag_object": result["tag_object"],
        "name": f"agent-ops {result['tag']}",
        "body": body,
        "assets": assets,
    }


def run_gate(
    repo_root: Path,
    repository: str,
    tag: str,
    commit: str,
    ci_evidence_path: Path,
    expected_path: Path,
    signers_path: Path,
    archive_path: Path,
    evidence_path: Path,
    output_dir: Path,
    github_merge_authority: Path | None = None,
    github_merge_signature: Path | None = None,
    github_merge_principal: str | None = None,
    github_webflow_key: Path | None = None,
) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    ci_evidence_path = ci_evidence_path.resolve()
    expected_path = expected_path.resolve()
    signers_path = signers_path.resolve()
    archive_path = archive_path.resolve()
    evidence_path = evidence_path.resolve()
    output_dir = output_dir.resolve()
    gates: dict[str, bool | None] = {name: False for name in REQUIRED_GATES}
    errors: list[str] = []
    result: dict[str, Any] | None = None
    ci: Any = None
    provenance: Any = None

    def stage(name: str, function: Any) -> Any:
        value = function()
        gates[name] = True
        return value

    try:
        require(repository == EXPECTED_REPOSITORY, "repository_mismatch")
        gates["repository_exact"] = True

        def checkout_check() -> None:
            release_package.validate_commit(repo_root, commit)
            require(_git_output(repo_root, "rev-parse", "HEAD") == commit, "head_commit_mismatch")
            require(_git_output(repo_root, "status", "--porcelain", "--untracked-files=all") == "", "checkout_dirty")

        stage("checkout_exact", checkout_check)
        version = stage("version_exact", lambda: release_package.read_project_version(repo_root, commit))
        tag_object = stage(
            "tag_exact", lambda: release_package.validate_tag(repo_root, tag, commit, version)
        )
        metadata = {
            "repository": repository,
            "version": version,
            "tag": tag,
            "tag_object": tag_object,
            "commit": commit,
        }

        def ci_present() -> tuple[dict[str, Any], bytes]:
            data = _read_file(ci_evidence_path, "missing_ci_evidence")
            value = _parse_json(data, "invalid_ci_evidence")
            require(isinstance(value, dict), "invalid_ci_evidence")
            return value, data

        ci, ci_raw = stage("ci_present", ci_present)
        def ci_identity() -> None:
            validate_ci_identity(ci, repository, tag, commit)
            require(
                sha256_hex(release_package._read_metadata_blob(repo_root, commit, EXPECTED_WORKFLOW_PATH))
                == REVIEWED_CI_SHA256,
                "ci_trigger_source_unreviewed",
            )

        stage("ci_identity", ci_identity)
        stage("ci_success", lambda: release_package.validate_ci_evidence(ci, metadata))

        def provenance_present() -> tuple[dict[str, Any], bytes, bytes, bytes]:
            expected_bytes = _read_file(expected_path, "missing_provenance_record")
            signers_bytes = _read_file(signers_path, "missing_provenance_signers")
            archive_bytes = _read_file(archive_path, "missing_source_archive")
            evidence_bytes = _read_file(evidence_path, "missing_evidence")
            record = _parse_json(expected_bytes, "invalid_provenance_record")
            require(isinstance(record, dict), "invalid_provenance_record")
            require(bool(signers_bytes), "missing_provenance_signers")
            return record, expected_bytes, archive_bytes, evidence_bytes

        provenance, expected_bytes, archive_bytes, evidence_bytes = stage(
            "provenance_present", provenance_present
        )
        stage(
            "provenance_binding",
            lambda: validate_provenance_binding(provenance, metadata, archive_bytes, evidence_bytes),
        )
        stage(
            "provenance_verified",
            lambda: run_provenance_check(
                repo_root,
                repository,
                tag,
                commit,
                expected_path,
                signers_path,
                archive_path,
                evidence_path,
                github_merge_authority,
                github_merge_signature,
                github_merge_principal,
                github_webflow_key,
                (sha256_hex(ci_raw), ci["run_id"], ci["run_attempt"])
                if github_merge_authority is not None else None,
            ),
        )

        def build_and_verify() -> dict[str, Any]:
            built = release_package.build_package(
                repo_root,
                commit,
                tag,
                repository,
                output_dir,
                ci_evidence=ci,
                provenance_record=provenance,
                provenance_record_sha256=sha256_hex(expected_bytes),
            )
            release_package.verify_package(built)
            plan = _release_plan(built, ci, provenance, repository)
            release_package.atomic_write(
                output_dir.resolve() / "release-plan.json",
                (json.dumps(plan, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8"),
            )
            return built

        result = stage("package_verified", build_and_verify)
    except ReleaseError as error:
        errors.append(error.code)

    if decide(gates) != "accept" or result is None:
        raise ReleaseError(errors[-1] if errors else "gate_rejected")
    if not (isinstance(ci, dict) and isinstance(provenance, dict)):
        raise ReleaseError("gate_rejected")
    return {
        "gate": "accept",
        "version": result["version"],
        "tag": result["tag"],
        "tag_object": result["tag_object"],
        "commit": result["commit"],
        "repository": result["repository"],
        "archive": str(result["archive"]),
        "archive_sha256": result["archive_sha256"],
        "manifest": str(result["manifest"]),
        "manifest_sha256": result["manifest_sha256"],
        "checksum": str(result["checksum"]),
        "checksum_sha256": result["checksum_sha256"],
        "release_plan": str(output_dir.resolve() / "release-plan.json"),
        "ci_run_id": ci["run_id"],
        "ci_run_attempt": ci["run_attempt"],
        "source_sha256": provenance["source_sha256"],
        "evidence_sha256": provenance["evidence_sha256"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--repository", default=EXPECTED_REPOSITORY)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--ci-evidence", type=Path, required=True)
    parser.add_argument("--expected", type=Path, required=True)
    parser.add_argument("--signers", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    for option in ("github-merge-authority", "github-merge-signature", "github-webflow-key"):
        parser.add_argument("--" + option, type=Path)
    parser.add_argument("--github-merge-principal")
    args = parser.parse_args(argv)
    try:
        result = run_gate(
            args.repo_root,
            args.repository,
            args.tag,
            args.commit,
            args.ci_evidence,
            args.expected,
            args.signers,
            args.archive,
            args.evidence,
            args.output_dir,
            args.github_merge_authority,
            args.github_merge_signature,
            args.github_merge_principal,
            args.github_webflow_key,
        )
    except ReleaseError as error:
        print(f"Rejected: {error.code}", file=sys.stderr)
        return 1
    print(canonical_json(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
