"""One bounded public-source projection, deliberately not a release package."""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path

BASE = "c89b8de05a84534e872311e2772f87ccca221b3d"
BRANCH = "mana/agentops-artifact-only-2404-20270102"
PREFIX = "NOT-A-RELEASE"
ARCHIVE = "source-projection.NOT-RELEASE.tar"
RECEIPT = "source-projection.NOT-RELEASE.json"
MAX_BYTES = 256 * 1024
PATHS = (
    ".github/workflows/artifact-only-projection.yml",
    "verification/artifact-only-projection/README.md",
    "verification/artifact-only-projection/build.py",
    "verification/artifact-only-projection/check.py",
)
PINS = (
    ".codex/hooks.json "
    "100644 deffac973448cdf6f444085b535b8f69f7e84ad6 18\n"
    ".githooks/pre-push "
    "100755 fb11b39edfc8a99b0a9cf3cf9b929cdcf8763c50 2301\n"
    "LICENSE "
    "100644 638b3203e975cb552b6924954dccd11078060878 1063\n"
    "catalog/agents.yaml "
    "100644 91e655d29a8728a2a9191382556c593b7fa23446 418\n"
    "catalog/profiles/backend-python.yaml "
    "100644 d7b7ce9e53e33652d418c310a347f3575fa6384c 45\n"
    "catalog/profiles/backend-typescript.yaml "
    "100644 2a434ea24e3819eea04816b2564895c1b7c9fa35 49\n"
    "catalog/profiles/default.yaml "
    "100644 752f8935776ae7e4f3ccc2521823be196ec24d85 21\n"
    "catalog/rules/core/coderabbit.md "
    "100644 fc791c55484508a66a5d84005f76d93110f7b585 1762\n"
    "catalog/rules/core/coding.md "
    "100644 762df1d8693a86975b3d57787d43a6050c9d350e 606\n"
    "catalog/rules/core/git.md "
    "100644 d7c3cc5ebf3db68f9d466c8846d085e8c331758b 14635\n"
    "catalog/rules/core/repository-size.md "
    "100644 4466c7d3981899c9340cca87bd42b3cffa286656 2269\n"
    "catalog/rules/core/security.md "
    "100644 4b9765fd809af86bf544fbfebc29656ffb558438 243\n"
    "catalog/rules/core/verification.md "
    "100644 06fae4a94d1b0ddbc283c118c0c4c504e635e9a5 22007\n"
    "catalog/rules/stacks/python.md "
    "100644 4688d735025a77d896c288f3b073d546952672f9 168\n"
    "catalog/rules/stacks/typescript.md "
    "100644 2407e30a2d749e20abddb86c1e7ea9b99f63fb8d 162\n"
    "catalog/skills/capture-knowledge/SKILL.md "
    "100644 12aec117703f5ccc14e13c5150230f49edd86209 4374\n"
    "catalog/skills/capture-knowledge/agents/openai.yaml "
    "100644 9fe4892e2a9a16abfc4051dbe7a273cbb9fc09f3 248\n"
    "catalog/skills/code-review/SKILL.md "
    "100644 d4da8b358c44f0a46348da7b177d959f130c9b96 439\n"
    "catalog/skills/codex-setup-refresh-fix/SKILL.md "
    "100644 23415ebb1f3c3880f59b0f9b3e056f8dcfb1775c 5261\n"
    "catalog/skills/fix-bug/SKILL.md "
    "100644 44d4a288aef10cbf5a585aefd3feae04530d51ff 352\n"
    "catalog/skills/github-pr-workflow/SKILL.md "
    "100644 a765e94325f23584a845fcf29a3aaf400d843232 10831\n"
    "catalog/skills/github-pr-workflow/agents/openai.yaml "
    "100644 a14523df204a003fc800e0db26e88737b75e889c 270\n"
    "catalog/skills/github-pr-workflow/references/verification.md "
    "100644 92af81a4cb252dcdc4d4d0deeb20c27ef152a18b 3514\n"
    "catalog/skills/implement-feature/SKILL.md "
    "100644 6eabba0d38bca7b4ff784991cb59f1d0beb8426c 440\n"
    "catalog/skills/write-tests/SKILL.md "
    "100644 4ef98e982b19529cf5048b7da6a926342886cddb 407\n"
    "catalog/verification/coderabbit/check_policy.py "
    "100644 680cb39b5dd3b5124009fd4822257bdd91c8cc7e 9388\n"
    "config/defaults.yaml "
    "100644 7dd01d34f40fa56ca81f48992feac7567c827827 150\n"
    "schemas/project-manifest.v1.schema.json "
    "100644 710af0be7292ff4a2130acf8c6268dbdaec85340 2590\n"
)
EXPECTED = {
    path: (mode, oid, int(size))
    for path, mode, oid, size in (line.split() for line in PINS.splitlines())
}


class Hold(ValueError):
    pass


def require(value, reason):
    if not value:
        raise Hold(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def validate_context(context):
    require(context["repo"] == "altsun/agent-ops", "repository")
    require(context["head_repo"] == context["repo"], "head_repository")
    require(context["event"] == "pull_request", "event")
    require(context["action"] == "opened", "action")
    require(context["branch"] == BRANCH, "branch")
    require(context["base_ref"] == "main", "base_ref")
    require(context["base_sha"] == BASE, "base_revision")
    require(context["attempt"] == "1", "attempt")
    for key in ("run_id", "pr"):
        require(re.fullmatch(r"[1-9][0-9]{0,19}", context[key]), "id")
    require(re.fullmatch(r"[0-9a-f]{40}", context["head"]), "head")
    require(context["head"] != BASE, "head_is_base")


def git(repo, *args):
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
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        env=env,
        capture_output=True,
        timeout=20,
        check=False,
    )
    require(result.returncode == 0, "git_failure")
    require(len(result.stdout) <= MAX_BYTES, "git_output_size")
    return result.stdout


def validate_change(head, parents, diff, context):
    require(head == context["head"], "checkout_head")
    require(parents == [BASE], "sole_parent")
    expected = sorted(("A", path) for path in PATHS)
    require(sorted(diff) == expected, "exact_additions")


def project(repo, commit, expected):
    names = list(sorted(expected))
    raw = git(repo, "ls-tree", "-r", "-l", "-z", "--full-tree", commit, "--", *names)
    entries = {}
    for row in raw.split(b"\0"):
        if not row:
            continue
        meta, path = row.decode("ascii").split("\t")
        mode, kind, oid, size = meta.split()
        require(path in expected and path not in entries, "unexpected_entry")
        require(kind == "blob" and mode in ("100644", "100755"), "non_regular")
        require((mode, oid, int(size)) == expected[path], "pin_mismatch")
        require(0 < int(size) <= MAX_BYTES, "blob_bound")
        content = git(repo, "cat-file", "blob", oid)
        require(len(content) == int(size), "blob_size")
        object_bytes = b"blob " + str(len(content)).encode("ascii") + b"\0" + content
        require(hashlib.sha1(object_bytes).hexdigest() == oid, "blob_identity")
        entries[path] = (mode, oid, content)
    require(set(entries) == set(expected), "missing_entry")
    require(sum(len(x[2]) for x in entries.values()) <= MAX_BYTES, "total_size")
    return entries


def archive_bytes(entries):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for path in sorted(entries):
            mode, _, content = entries[path]
            member = tarfile.TarInfo(f"{PREFIX}/{path}")
            member.size = len(content)
            member.mode = 0o755 if mode == "100755" else 0o644
            member.mtime = member.uid = member.gid = 0
            member.uname = member.gname = ""
            archive.addfile(member, io.BytesIO(content))
    data = output.getvalue()
    require(len(data) <= MAX_BYTES, "archive_bound")
    return data


def verify_archive(data, entries):
    require(len(data) <= MAX_BYTES, "archive_bound")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        members = archive.getmembers()
        require([m.name for m in members] == [
            f"{PREFIX}/{p}" for p in sorted(entries)
        ], "archive_members")
        for member, path in zip(members, sorted(entries), strict=True):
            mode, _, content = entries[path]
            require(member.isfile(), "archive_regular")
            require(member.mode == (0o755 if mode == "100755" else 0o644), "archive_mode")
            require(member.mtime == member.uid == member.gid == 0, "archive_metadata")
            require(member.uname == member.gname == "", "archive_owner")
            stream = archive.extractfile(member)
            require(stream is not None and stream.read() == content, "archive_content")


def build(repo, output, context):
    validate_context(context)
    require(sys.version_info[:2] == (3, 12), "runner_python")
    head = git(repo, "rev-parse", "HEAD").decode("ascii").strip()
    parents = git(repo, "show", "-s", "--format=%P", head).decode("ascii").split()
    fields = git(repo, "diff-tree", "--no-commit-id", "--no-renames", "-r",
                 "--name-status", "-z", BASE, head).decode("ascii").split("\0")
    require(fields.pop() == "" and len(fields) % 2 == 0, "diff_shape")
    validate_change(head, parents, list(zip(fields[::2], fields[1::2], strict=True)), context)
    entries = project(repo, head, EXPECTED)
    data = archive_bytes(entries)
    require(data == archive_bytes(entries), "deterministic_build")
    verify_archive(data, entries)
    receipt = {
        "kind": "SOURCE_PROJECTION_ONLY_NOT_RELEASE",
        "repository": context["repo"],
        "base": BASE,
        "head": head,
        "event": "pull_request",
        "action": "opened",
        "run_id": int(context["run_id"]),
        "run_attempt": 1,
        "pr": int(context["pr"]),
        "python": sys.version.split()[0],
        "release_authority": "NONE",
        "provenance": "RUN_CORRELATED_NOT_SIGNED_RELEASE",
        "archive": {"name": ARCHIVE, "size": len(data), "sha256": sha(data)},
        "files": [
            {"path": path, "mode": mode, "git_blob": oid, "size": len(content),
             "sha256": sha(content)}
            for path, (mode, oid, content) in sorted(entries.items())
        ],
    }
    receipt_bytes = (json.dumps(receipt, sort_keys=True, separators=(",", ":")) + "\n").encode()
    require(len(data) + len(receipt_bytes) <= MAX_BYTES, "artifact_total_bound")
    output.mkdir(exist_ok=False)
    (output / ARCHIVE).write_bytes(data)
    (output / RECEIPT).write_bytes(receipt_bytes)
    verify_archive((output / ARCHIVE).read_bytes(), entries)
    require((output / RECEIPT).read_bytes() == receipt_bytes, "receipt_readback")
    return receipt


def main():
    context = {
        key: os.environ["PROJECTION_" + key.upper()]
        for key in (
            "repo", "head_repo", "event", "action", "branch", "base_ref",
            "base_sha", "attempt", "run_id", "pr", "head",
        )
    }
    output = Path(os.environ["RUNNER_TEMP"]) / "agent-ops-source-projection"
    receipt = build(Path("."), output, context)
    print(json.dumps({
        "kind": receipt["kind"], "files": len(receipt["files"]),
        "archive": receipt["archive"], "release_authority": "NONE",
    }, sort_keys=True))


HOLD_REASONS = frozenset({
    "repository", "head_repository", "event", "action", "branch", "base_ref",
    "base_revision", "attempt", "id", "head", "head_is_base", "git_failure",
    "git_output_size", "checkout_head", "sole_parent", "exact_additions",
    "unexpected_entry", "non_regular", "pin_mismatch", "blob_bound",
    "blob_size", "blob_identity", "missing_entry", "total_size", "archive_bound",
    "archive_members", "archive_regular", "archive_mode", "archive_metadata",
    "archive_owner", "archive_content", "runner_python", "diff_shape",
    "deterministic_build", "artifact_total_bound", "receipt_readback",
    "operational_error",
})


def failure_receipt(reason, version):
    # Never log exception messages, paths, environment values or raw arguments.
    safe_reason = reason if type(reason) is str and reason in HOLD_REASONS else "other_hold"
    safe_version = (
        list(version)
        if type(version) is tuple and len(version) == 3
        and all(type(v) is int and 0 <= v <= 999 for v in version)
        else None
    )
    return {
        "status": "HOLD_SOURCE_PROJECTION",
        "reason": safe_reason,
        "python_version": safe_version,
    }


if __name__ == "__main__":
    try:
        main()
    except Hold as error:
        print(json.dumps(failure_receipt(str(error), sys.version_info[:3])), file=sys.stderr)
        sys.exit(1)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, tarfile.TarError):
        print(json.dumps(failure_receipt("operational_error", sys.version_info[:3])),
              file=sys.stderr)
        sys.exit(1)
