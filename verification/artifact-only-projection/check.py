"""Independent offline witnesses; no upload, release, credentials or provider."""
import hashlib
import importlib.util
import io
import itertools
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = (HERE / "build.py").read_text(encoding="utf-8")


def module(source):
    spec = importlib.util.spec_from_loader("projection", loader=None)
    subject = importlib.util.module_from_spec(spec)
    exec(compile(source, "build.py", "exec"), subject.__dict__)
    return subject


M = module(SOURCE)


def need(value, reason):
    if not value:
        raise RuntimeError(reason)


def held(fn, *args):
    try:
        fn(*args)
    except M.Hold:
        return True
    return False


GOOD = {
    "repo": "altsun/agent-ops",
    "head_repo": "altsun/agent-ops",
    "event": "pull_request",
    "action": "opened",
    "branch": "mana/agentops-artifact-only-2404-20270102",
    "base_ref": "main",
    "base_sha": "c89b8de05a84534e872311e2772f87ccca221b3d",
    "attempt": "1",
    "run_id": "123",
    "pr": "456",
    "head": "a" * 40,
}
BAD = {
    "repo": "other/agent-ops", "head_repo": "fork/agent-ops",
    "event": "push", "action": "synchronize",
    "branch": "mana/other", "base_ref": "dev", "base_sha": "b" * 40,
    "attempt": "2", "run_id": "0", "pr": "0", "head": "not-an-oid",
}
fp = fn = positive = 0
for world in itertools.product((False, True), repeat=len(BAD)):
    context = GOOD | {k: BAD[k] for k, flip in zip(BAD, world, strict=True) if flip}
    expected = not any(world)
    observed = not held(M.validate_context, context)
    positive += observed
    fp += observed and not expected
    fn += expected and not observed
need((positive, fp, fn) == (1, 0, 0), "world mismatch")
need(held(M.validate_context, GOOD | {"head": GOOD["base_sha"]}), "head equals base")

# Literal expected changed paths independent of subject PATHS.
PATHS = [
    ".github/workflows/artifact-only-projection.yml",
    "verification/artifact-only-projection/README.md",
    "verification/artifact-only-projection/build.py",
    "verification/artifact-only-projection/check.py",
]
DIFF = [("A", p) for p in PATHS]
PARENTS = [GOOD["base_sha"]]
M.validate_change(GOOD["head"], PARENTS, DIFF, GOOD)
change_negatives = [
    ("b" * 40, PARENTS, DIFF),
    (GOOD["head"], [], DIFF),
    (GOOD["head"], PARENTS + ["b" * 40], DIFF),
    (GOOD["head"], ["b" * 40], DIFF),
    (GOOD["head"], PARENTS, DIFF[:-1]),
    (GOOD["head"], PARENTS, DIFF + [("A", "other.txt")]),
    (GOOD["head"], PARENTS, [("M", DIFF[0][1])] + DIFF[1:]),
    (GOOD["head"], PARENTS, DIFF + [DIFF[0]]),
]
for head, parents, diff in change_negatives:
    need(held(M.validate_change, head, parents, diff, GOOD), "change drift")

# Independently known tar members, metadata, payload and stable ordering.
ENTRIES = {
    "z.txt": ("100644", "f" * 40, b"two"),
    "a.sh": ("100755", "b" * 40, b"one\n"),
}
archive = M.archive_bytes(ENTRIES)
need(archive == M.archive_bytes(dict(reversed(list(ENTRIES.items())))), "order")
with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tf:
    members = tf.getmembers()
    actual = [
        (m.name, m.mode, m.uid, m.gid, m.mtime, m.uname, m.gname, tf.extractfile(m).read())
        for m in members
    ]
    need(actual == [
        ("NOT-A-RELEASE/a.sh", 0o755, 0, 0, 0, "", "", b"one\n"),
        ("NOT-A-RELEASE/z.txt", 0o644, 0, 0, 0, "", "", b"two"),
    ], "independent tar oracle")
M.verify_archive(archive, ENTRIES)
need(held(M.verify_archive, archive, ENTRIES | {"extra": ("100644", "c"*40, b"x")}),
     "missing member")
need(held(M.verify_archive, archive, ENTRIES | {"z.txt": ("100644", "f"*40, b"bad")}),
     "changed content")
need(held(M.verify_archive, archive, ENTRIES | {"z.txt": ("100755", "f"*40, b"two")}),
     "changed mode")
need(held(M.archive_bytes, {"z": ("100644", "a"*40, b"x" * (256*1024))}),
     "size cap")

# Actual disposable Git objects; no network, tag, ref sharing or release commands.
def command(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0")
    return subprocess.check_output(["git", "-C", str(root), *args], env=env, timeout=20)


with tempfile.TemporaryDirectory(prefix="ao-projection-fixture-") as directory:
    root = Path(directory)
    command(root, "init", "--quiet")
    (root / "example.txt").write_bytes(b"public synthetic marker\n")
    (root / "not-in-projection.txt").write_bytes(b"excluded synthetic marker\n")
    command(root, "add", "--", "example.txt", "not-in-projection.txt")
    command(root, "-c", "user.name=Synthetic", "-c",
            "user.email=synthetic@example.invalid", "-c", "commit.gpgsign=false",
            "commit", "--quiet", "-m", "Synthetic-only fixture")
    commit = command(root, "rev-parse", "HEAD").decode().strip()
    marker = b"public synthetic marker\n"
    oid = hashlib.sha1(b"blob " + str(len(marker)).encode() + b"\0" + marker).hexdigest()
    pin = {"example.txt": ("100644", oid, len(marker))}
    (root / "example.txt").write_bytes(b"dirty working tree is not evidence\n")
    result = M.project(root, commit, pin)
    need(result == {"example.txt": ("100644", oid, marker)}, "committed blob only")
    for bad in (
        {"example.txt": ("100755", oid, len(marker))},
        {"example.txt": ("100644", "a"*40, len(marker))},
        {"example.txt": ("100644", oid, len(marker)+1)},
        {"missing.txt": ("100644", oid, len(marker))},
    ):
        need(held(M.project, root, commit, bad), "invalid pin")
    # Actual full build entrypoint on a disposable synthetic repository only.
    # Replace only the fixed public pins and base in a private in-memory test module.
    # The real source and hosted workflow remain unaltered.
    for path in PATHS:
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"synthetic addition\n")
    command(root, "add", "--", *PATHS)
    command(root, "-c", "user.name=Synthetic", "-c",
            "user.email=synthetic@example.invalid", "-c", "commit.gpgsign=false",
            "commit", "--quiet", "-m", "Four synthetic additions")
    child = command(root, "rev-parse", "HEAD").decode().strip()
    fixture = module(SOURCE)
    fixture.BASE = commit
    fixture.EXPECTED = pin
    context = GOOD | {"head": child, "base_sha": commit}
    destination = root / "test-output"
    if sys.version_info[:2] == (3, 12):
        receipt = fixture.build(root, destination, context)
        need(receipt["release_authority"] == "NONE"
             and receipt["provenance"] == "RUN_CORRELATED_NOT_SIGNED_RELEASE"
             and receipt["kind"] == "SOURCE_PROJECTION_ONLY_NOT_RELEASE", "no release authority")
        need(receipt["head"] == child and receipt["base"] == commit
             and receipt["run_id"] == 123 and receipt["run_attempt"] == 1, "run identity")
        need(set(p.name for p in destination.iterdir()) == {
            "source-projection.NOT-RELEASE.tar", "source-projection.NOT-RELEASE.json"
        }, "output set")
        raw = (destination / "source-projection.NOT-RELEASE.tar").read_bytes()
        need(receipt["archive"]["sha256"] == hashlib.sha256(raw).hexdigest(), "receipt digest")
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as tf:
            need(tf.getnames() == ["NOT-A-RELEASE/example.txt"], "literal output member")
            need(tf.extractfile(tf.getmembers()[0]).read() == marker, "literal output marker")
        try:
            fixture.build(root, destination, context)
        except FileExistsError:
            pass
        else:
            raise RuntimeError("overwrote existing output")
        print("synthetic full build and no-overwrite PASS")
    else:
        try:
            fixture.build(root, destination, context)
        except fixture.Hold as error:
            need(str(error) == "runner_python" and not destination.exists(), "runtime HOLD")
        else:
            raise RuntimeError("unsupported runtime admitted")
        print("synthetic full build runtime HOLD (actual build NOT RUN)")

    # Actual omission test: wrong tracking blob pin must be rejected by exact pin guard.
    mutated = module(SOURCE.replace(
        'require((mode, oid, int(size)) == expected[path], "pin_mismatch")', "pass", 1))
    need(mutated.project(root, commit, {"example.txt": ("100755", oid, len(marker))}) == result,
         "pin mutant did not admit wrong mode")

# Guard omission mutants must each admit its known-negative witness (not merely crash).
mutants = 0
for key, reason in (
    ("repo", "repository"), ("head_repo", "head_repository"),
    ("event", "event"), ("action", "action"), ("branch", "branch"),
    ("base_ref", "base_ref"), ("base_sha", "base_revision"), ("attempt", "attempt"),
):
    # Wrong repository also fails head_repo consistency unless both values change.
    value = GOOD | {key: BAD[key]}
    if key == "repo":
        value["head_repo"] = value["repo"]
    lines = SOURCE.splitlines()
    targets = [i for i, line in enumerate(lines) if line.strip().endswith(f', "{reason}")')]
    need(len(targets) == 1, "mutant target")
    lines[targets[0]] = "    pass"
    changed = module("\n".join(lines))
    changed.validate_context(GOOD)
    need(held(M.validate_context, value), "negative not rejected")
    changed.validate_context(value)
    mutants += 1
# A mutated change-projection guard demonstrably admits unrelated files.
changed = module(SOURCE.replace('require(sorted(diff) == expected, "exact_additions")', "pass", 1))
changed.validate_change(GOOD["head"], PARENTS, DIFF + [("A", "other.txt")], GOOD)
mutants += 2  # exact additions and prior real pin mutant

# Exact finite diagnostic shape, no raw error or path leak.
for reason, version, expected_reason, expected_version in (
    ("runner_python", (3, 14, 4), "runner_python", [3, 14, 4]),
    ("pin_mismatch", (3, 12, 3), "pin_mismatch", [3, 12, 3]),
    ("operational_error", (3, 12, 3), "operational_error", [3, 12, 3]),
    ("SYNTHETIC_CANARY_PRIVATE_PATH", (3, 12, 3), "other_hold", [3, 12, 3]),
    (None, (3, 12, 3), "other_hold", [3, 12, 3]),
    ("runner_python", (3, True, 3), "runner_python", None),
    ("runner_python", (3, 12, -1), "runner_python", None),
    ("runner_python", (3, 12, 1000), "runner_python", None),
    ("runner_python", ("3", 12, 3), "runner_python", None),
    ("runner_python", [3, 12, 3], "runner_python", None),
):
    need(M.failure_receipt(reason, version) == {
        "status": "HOLD_SOURCE_PROJECTION", "reason": expected_reason,
        "python_version": expected_version,
    }, "bounded diagnostic")
# Actual CLI failure, fake values only and no artifact writes, no inherited secrets.
with tempfile.TemporaryDirectory(prefix="ao-diagnostic-fixture-") as directory:
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "PATH") if k in os.environ}
    env.update({"PROJECTION_" + k.upper(): v for k, v in GOOD.items()})
    env["PROJECTION_REPO"] = "SYNTHETIC_CANARY_PRIVATE_PATH"
    env["RUNNER_TEMP"] = directory
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(HERE / "build.py")],
        cwd=directory, env=env, capture_output=True, timeout=10, check=False,
    )
    need(result.returncode == 1 and result.stdout == b"" and not list(Path(directory).iterdir()),
         "actual CLI fail-closed")
    need(json.loads(result.stderr) == {
        "status": "HOLD_SOURCE_PROJECTION", "reason": "repository",
        "python_version": list(sys.version_info[:3]),
    }, "actual sanitized reason")
    need(b"SYNTHETIC_CANARY_PRIVATE_PATH" not in result.stderr, "canary leakage")
# Actual omission mutant: unsupported reason would leak the synthetic sentinel.
changed = module(SOURCE.replace(
    'reason if type(reason) is str and reason in HOLD_REASONS else "other_hold"',
    'reason', 1))
need(changed.failure_receipt("SYNTHETIC_CANARY_PRIVATE_PATH", (3, 12, 3))["reason"]
     == "SYNTHETIC_CANARY_PRIVATE_PATH", "diagnostic allowlist mutant")
mutants += 1

# Exact public base source is separate from the fixture; no artifact is written.
if "--public-base" in sys.argv:
    root = HERE.parents[1]
    entries = M.project(root, GOOD["base_sha"], M.EXPECTED)
    need(len(entries) == 28, "literal member count")
    # Independently compare the existing packaging allowlist via its read-only
    # collector, not its package builder/gate/writer.
    package_spec = importlib.util.spec_from_file_location(
        "existing_projection", root / "scripts/release_package.py")
    package = importlib.util.module_from_spec(package_spec)
    package_spec.loader.exec_module(package)
    prior = package.collect_files(root, GOOD["base_sha"])
    need(len(prior) == 28 and {row["path"] for row in prior} == set(entries),
         "existing allowlist set")
    for row in prior:
        mode, _, content = entries[row["path"]]
        need(row["content"] == content and row["mode"] == int(mode[-3:], 8)
             and row["size"] == len(content)
             and row["sha256"] == hashlib.sha256(content).hexdigest(), "existing allowlist data")
    data = M.archive_bytes(entries)
    M.verify_archive(data, entries)
    need(data == M.archive_bytes(entries), "base byte determinism")
    print(json.dumps({
        "public_base": GOOD["base_sha"], "members": 28,
        "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        "payload_bytes": sum(len(v[2]) for v in entries.values()),
    }, sort_keys=True))

if "--yaml" in sys.argv:
    import yaml
    w = yaml.load((HERE.parents[1] / PATHS[0]).read_text(), Loader=yaml.BaseLoader)
    need(set(w) == {"name", "on", "permissions", "jobs"}, "workflow keys")
    need(w["on"] == {"pull_request": {"types": ["opened"], "paths": [PATHS[0]]}},
         "workflow trigger")
    need(w["permissions"] == {"contents": "read"}, "permissions")
    need(set(w["jobs"]) == {"source-projection"}, "one job")
    job = w["jobs"]["source-projection"]
    need(job["runs-on"] == "ubuntu-24.04" and job["timeout-minutes"] == "4", "runner")
    need(len(job["steps"]) == 3, "three steps")
    checkout, build, upload = job["steps"]
    need(checkout == {
        "uses": "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
        "with": {"ref": "${{ github.event.pull_request.head.sha }}",
                 "fetch-depth": "2", "persist-credentials": "false", "fetch-tags": "false"},
    }, "checkout pin")
    need(build["run"].strip() == (
        "set -euo pipefail\numask 077\n"
        "/usr/bin/python3 -I -B verification/artifact-only-projection/build.py"
    ), "build entry")
    need(upload["uses"] == "actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9",
         "upload pin")
    need(upload["with"]["retention-days"] == "1" and upload["with"]["overwrite"] == "false",
         "storage bound")
    need(upload["with"]["if-no-files-found"] == "error", "missing artifact")
    need(upload["with"]["path"].splitlines() == [
        "${{ runner.temp }}/agent-ops-source-projection/source-projection.NOT-RELEASE.tar",
        "${{ runner.temp }}/agent-ops-source-projection/source-projection.NOT-RELEASE.json",
    ], "exact upload paths")
    need(build["env"] == {
        "PROJECTION_REPO": "${{ github.repository }}",
        "PROJECTION_HEAD_REPO": "${{ github.event.pull_request.head.repo.full_name }}",
        "PROJECTION_BRANCH": "${{ github.event.pull_request.head.ref }}",
        "PROJECTION_BASE_REF": "${{ github.event.pull_request.base.ref }}",
        "PROJECTION_BASE_SHA": "${{ github.event.pull_request.base.sha }}",
        "PROJECTION_HEAD": "${{ github.event.pull_request.head.sha }}",
        "PROJECTION_EVENT": "${{ github.event_name }}",
        "PROJECTION_ACTION": "${{ github.event.action }}",
        "PROJECTION_ATTEMPT": "${{ github.run_attempt }}",
        "PROJECTION_RUN_ID": "${{ github.run_id }}",
        "PROJECTION_PR": "${{ github.event.pull_request.number }}",
    }, "event fields")
    need(set(build) == {"name", "shell", "env", "run"} and build["shell"] == "bash",
         "build scope")
    need(set(upload) == {"uses", "with"} and set(upload["with"]) == {
        "name", "path", "if-no-files-found", "retention-days", "compression-level",
        "overwrite",
    }, "upload scope")
    need(upload["with"]["name"] == "NOT-A-RELEASE-source-projection-${{ github.run_id }}-attempt1"
         and upload["with"]["compression-level"] == "6", "artifact name and compression")
    need(set(job) == {"if", "runs-on", "timeout-minutes", "steps"}, "job keys")
    need(job["if"].strip() == (
        "github.repository == 'altsun/agent-ops' && "
        "github.event.pull_request.head.repo.full_name == github.repository && "
        "github.event.pull_request.head.ref == 'mana/agentops-artifact-only-2404-20270102' && "
        "github.event.pull_request.base.ref == 'main' && "
        "github.event.pull_request.base.sha == 'c89b8de05a84534e872311e2772f87ccca221b3d' && "
        "github.run_attempt == 1"
    ), "literal job condition")
    print("workflow structural controls PASS")

print(json.dumps({
    "worlds": 2**len(BAD), "positive": positive, "FP": fp, "FN": fn,
    "change_negatives": len(change_negatives), "archive_controls": 5,
    "actual_git_negative_pins": 4, "mutants": mutants, "diagnostic_controls": 11,
}, sort_keys=True))
