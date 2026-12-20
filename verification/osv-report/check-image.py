#!/usr/bin/env python3
"""Offline positive/negative controls for OSV Scanner v2.8.0; no real advisories."""
import argparse
from copy import deepcopy
from hashlib import file_digest, sha256
from pathlib import Path
import json
import os
import sys
import stat
import subprocess
import tempfile
from textwrap import dedent
from zipfile import ZipFile, ZIP_DEFLATED

RELEASE_SHA = "8ef2f8645e489d8801cfa658c6e7baca2a51e8972170a09e80bedd4ccb768494"
EXPECTED_IMAGE = "ghcr.io/google/osv-scanner:v2.8.0@sha256:50fc3820dc8119bb4475c8d2ae4a0c9483b66335595a9e0efa4dad230faa5b90"
STAMP = "2026-12-17T00:00:00Z"
NPM_EXACT, NPM_SPAN = "agentops-fixture-npm-explicit", "agentops-fixture-npm-range"
PY_EXACT, PY_SPAN = "agentops-fixture-py-explicit", "agentops-fixture-py-range"
PY_INCL, PY_LEGACY = "agentops-fixture-py-inclusive", "agentops-fixture-py-legacy"

# Literal independent oracle. Values are deliberately just below, on and
# above the fixture boundaries; no version matching logic is shared with OSV.
WANTED = {
    "npm": {
        NPM_EXACT: {"1.2.3": {"TEST-OSV-NPM-EXACT"}, "1.2.4": set()},
        NPM_SPAN: {"0.9.9": set(), "1.0.0": {"TEST-OSV-NPM-RANGE"},
                   "1.9.9": {"TEST-OSV-NPM-RANGE"}, "2.0.0": set(), "2.0.1": set()},
    },
    "PyPI": {
        PY_EXACT: {"1.2.3": {"TEST-OSV-PY-EXACT"}, "1.2.4": set()},
        PY_SPAN: {"0.9.9": set(), "1.0.0": {"TEST-OSV-PY-RANGE"},
                  "1.9.9": {"TEST-OSV-PY-RANGE"}, "2.0.0": set(), "2.0.1": set()},
        PY_INCL: {"1.0rc1": set(), "1.0": {"TEST-OSV-PY-LAST"},
                  "1.0.post1": {"TEST-OSV-PY-LAST"}, "1.0.post2": set()},
        # Explicit-version matching at the pinned SCALIBR commit is literal.
        # This deliberately documents a legacy-spelling miss, not clean coverage.
        PY_LEGACY: {"1.0.post7": set()},
    },
}
LOCKS = {
    "npm": (("agentops-fixture-npm-explicit", ("1.2.3", "1.2.4")),
            ("agentops-fixture-npm-range", ("0.9.9", "1.0.0", "1.9.9", "2.0.0", "2.0.1"))),
    "PyPI": (("agentops-fixture-py-explicit", ("1.2.3", "1.2.4")),
             ("agentops-fixture-py-range", ("0.9.9", "1.0.0", "1.9.9", "2.0.0", "2.0.1")),
             ("agentops-fixture-py-inclusive", ("1.0rc1", "1.0", "1.0.post1", "1.0.post2")),
             ("agentops-fixture-py-legacy", ("1.0.post7",))),
}
MANIFEST = {"npm": "package-lock.json", "PyPI": "uv.lock"}


def advisory(key, ecosystem, name, *, versions=None, span=None, withdrawn=False):
    affected = {"package": {"ecosystem": ecosystem, "name": name}}
    if versions is not None:
        affected["versions"] = versions
    if span is not None:
        affected["ranges"] = [span]
    row = {"schema_version": "1.7.3", "id": key, "modified": STAMP, "published": STAMP,
           "summary": "synthetic test input, not a vulnerability", "affected": [affected]}
    if withdrawn:
        row["withdrawn"] = STAMP
    return row


def write_fixtures(root):
    locks = root / "locks"
    locks.mkdir()
    (root / "home").mkdir()
    (locks / "osv-scanner.toml").write_text("\n")
    # Model different nested paths so two versions of one npm package coexist.
    packages = {"": {"name": "agentops-synthetic-testing-only", "version": "1.0.0"}}
    for name, versions in LOCKS["npm"]:
        for index, version in enumerate(versions):
            prefix = "" if index == 0 else f"node_modules/agentops-fixture-parent-{index}/"
            packages[f"{prefix}node_modules/{name}"] = {
                "version": version, "resolved": f"https://registry.npmjs.org/{name}/-/{name}-{version}.tgz",
            }
    (locks / MANIFEST["npm"]).write_text(json.dumps(
        {"name": "agentops-synthetic-testing-only", "lockfileVersion": 3, "packages": packages}
    ) + "\n")
    rows = ["version = 1\n"]
    for name, versions in LOCKS["PyPI"]:
        for version in versions:
            rows.append(f'\n[[package]]\nname = "{name}"\nversion = "{version}"\n'
                        'source = { registry = "https://pypi.org/simple" }\n')
    (locks / MANIFEST["PyPI"]).write_text("".join(rows))

    dbs = {
        "npm": (
            advisory("TEST-OSV-NPM-EXACT", "npm", NPM_EXACT, versions=["v1.2.3"]),
            advisory("TEST-OSV-NPM-RANGE", "npm", NPM_SPAN,
                     span={"type": "SEMVER", "events": [{"introduced": "1.0.0"}, {"fixed": "2.0.0"}]}),
            advisory("TEST-OSV-NPM-WITHDRAWN", "npm", NPM_EXACT, versions=["1.2.4"], withdrawn=True),
            advisory("TEST-OSV-NPM-FOREIGN", "PyPI", NPM_EXACT, versions=["1.2.4"]),
        ),
        "PyPI": (
            advisory("TEST-OSV-PY-EXACT", "PyPI", PY_EXACT, versions=["1.2.3"]),
            advisory("TEST-OSV-PY-RANGE", "PyPI", PY_SPAN,
                     span={"type": "ECOSYSTEM", "events": [{"introduced": "1.0.0"}, {"fixed": "2.0.0"}]}),
            advisory("TEST-OSV-PY-LAST", "PyPI", PY_INCL,
                     span={"type": "ECOSYSTEM", "events": [{"introduced": "1.0"}, {"last_affected": "1.0.post1"}]}),
            advisory("TEST-OSV-PY-LEGACY-TAG", "PyPI", PY_LEGACY, versions=["1.0-7"]),
            advisory("TEST-OSV-PY-WITHDRAWN", "PyPI", PY_EXACT, versions=["1.2.4"], withdrawn=True),
            advisory("TEST-OSV-PY-FOREIGN", "npm", PY_EXACT, versions=["1.2.4"]),
        ),
    }
    for ecosystem, objects in dbs.items():
        folder = root / "cache" / "osv-scalibr" / ecosystem
        folder.mkdir(parents=True)
        with ZipFile(folder / "all.zip", "w", compression=ZIP_DEFLATED) as z:
            for obj in objects:
                z.writestr(obj["id"] + ".json", json.dumps(obj).encode("utf-8"))


def demand(ok, msg):
    if not ok:
        raise ValueError(msg)


def assert_receipt(ecosystem, report, status, emitted_path=None):
    manifest = MANIFEST[ecosystem]
    demand(status == 1 and not report.get("errors"), "engine status/error inconsistent with findings")
    rows = report.get("results")
    demand(isinstance(rows, list) and len(rows) == 1, "expected exactly one lock result")
    row = rows[0]
    source = row["source"]["path"]
    accepted_paths = {manifest, "/locks/" + manifest, "./" + manifest}
    if emitted_path is not None:
        accepted_paths.add(emitted_path)
    demand(isinstance(source, str) and source in accepted_paths, f"wrong source {source!r}")
    actual_pins, actual_ids = set(), set()
    for item in row["packages"]:
        pkg = item["package"]
        key = (pkg["ecosystem"], pkg["name"], pkg["version"])
        demand(key not in actual_pins, f"duplicate package tuple {key!r}")
        actual_pins.add(key)
        ids = item.get("vulnerabilities", [])
        demand(isinstance(ids, list), "malformed advisory list")
        for vuln in ids:
            match = (*key, vuln["id"])
            demand(match not in actual_ids, f"duplicate advisory tuple {match!r}")
            actual_ids.add(match)
    pins = {(ecosystem, name, v) for name, versions in WANTED[ecosystem].items() for v in versions}
    adv = {(ecosystem, name, v, a) for name, versions in WANTED[ecosystem].items()
           for v, ids in versions.items() for a in ids}
    demand(actual_pins == pins, f"lock inventory mismatch: missing={pins-actual_pins!r} extra={actual_pins-pins!r}")
    demand(actual_ids == adv, f"advisory tuple mismatch: missing={adv-actual_ids!r} extra={actual_ids-adv!r}")
    return pins, adv


def solved_fixture(ecosystem):
    # Positive control for the oracle, explicitly NOT evidence about the engine.
    return {"results": [{"source": {"path": MANIFEST[ecosystem]}, "packages": [
        {"package": {"ecosystem": ecosystem, "name": name, "version": version},
         "vulnerabilities": [{"id": i} for i in sorted(ids)]}
        for name, versions in WANTED[ecosystem].items() for version, ids in versions.items()
    ]}]}


def reject_mutants():
    count = 0
    for ecosystem in WANTED:
        report = solved_fixture(ecosystem)
        pins, advs = assert_receipt(ecosystem, report, 1)
        rows = report["results"][0]["packages"]
        prior = next(i for i, row in enumerate(rows) if row["vulnerabilities"])
        negative = next(i for i, row in enumerate(rows) if not row["vulnerabilities"])
        for mutant in ("omitted pin", "wrong ecosystem", "missed advisory", "out-of-range advisory",
                       "wrong advisory identity", "duplicate pin", "wrong source", "null source", "no status"):
            model = deepcopy(report)
            row = model["results"][0]
            pkg = row["packages"]
            status = 1
            if mutant == "omitted pin":
                pkg.pop(negative)
            elif mutant == "wrong ecosystem":
                pkg[prior]["package"]["ecosystem"] = "npm" if ecosystem == "PyPI" else "PyPI"
            elif mutant == "missed advisory":
                pkg[prior]["vulnerabilities"].clear()
            elif mutant == "out-of-range advisory":
                pkg[negative]["vulnerabilities"] = deepcopy(pkg[prior]["vulnerabilities"])
            elif mutant == "wrong advisory identity":
                pkg[prior]["vulnerabilities"][0]["id"] = "TEST-WRONG-ID"
            elif mutant == "duplicate pin":
                pkg.append(deepcopy(pkg[prior]))
            elif mutant == "wrong source":
                row["source"]["path"] = "unexpected.lock"
            elif mutant == "null source":
                row["source"]["path"] = None
            else:
                status = 0
            try:
                assert_receipt(ecosystem, model, status)
            except ValueError:
                count += 1
            else:
                raise RuntimeError(f"survived verifier mutation: {ecosystem} {mutant}")
        print(f"oracle positive control {ecosystem}: {len(pins)} pins, {len(advs)} expected matches")
    print(f"negative verifier controls rejected {count}/18 (engine not used for these controls)")


def verify_bounded_gate():
    # Exhaustively vary inventory membership and finding membership separately.
    # For each finite subdomain, only the full reference set may be accepted.
    inventory_cases = finding_cases = 0
    for ecosystem in WANTED:
        baseline = solved_fixture(ecosystem)
        rows = baseline["results"][0]["packages"]
        locations = [(i, a) for i, package in enumerate(rows) for a in package["vulnerabilities"]]
        for mask in range(1 << len(rows)):
            fixture = deepcopy(baseline)
            fixture["results"][0]["packages"] = [row for i, row in enumerate(rows) if mask & (1 << i)]
            try:
                assert_receipt(ecosystem, fixture, 1)
                actual = True
            except ValueError:
                actual = False
            demand(actual == (mask == (1 << len(rows)) - 1), f"inventory model disagreement {mask}")
            inventory_cases += 1
        for mask in range(1 << len(locations)):
            fixture = deepcopy(baseline)
            for row in fixture["results"][0]["packages"]:
                row["vulnerabilities"] = []
            for i, (row, advisory) in enumerate(locations):
                if mask & (1 << i):
                    fixture["results"][0]["packages"][row]["vulnerabilities"].append(advisory)
            try:
                assert_receipt(ecosystem, fixture, 1)
                actual = True
            except ValueError:
                actual = False
            demand(actual == (mask == (1 << len(locations)) - 1), f"finding model disagreement {mask}")
            finding_cases += 1
    print(f"bounded verifier PASS: {inventory_cases} inventory subsets and {finding_cases} advisory subsets")


def normalize_image_mounts(root):
    """Make only synthetic bind inputs readable by container UID 65534."""
    locks, cache = root / "locks", root / "cache"
    for path in (locks, cache, *locks.iterdir(), *cache.rglob("*")):
        path.chmod(0o755 if path.is_dir() else 0o644)


def verify_image_mount_modes(work_dir):
    # Independent path oracle: container may traverse the two bind roots and
    # their DB directories, but may not traverse the original scratch root.
    # It must read, not write or execute, each generated bind input.
    with tempfile.TemporaryDirectory(prefix="osv-mount-policy-", dir=work_dir) as directory:
        root = Path(directory)
        previous_umask = os.umask(0o077)
        try:
            write_fixtures(root)
        finally:
            os.umask(previous_umask)
        manifest_paths = (
            "locks/osv-scanner.toml", "locks/package-lock.json", "locks/uv.lock",
            "cache/osv-scalibr/npm/all.zip", "cache/osv-scalibr/PyPI/all.zip",
        )
        directory_paths = (
            "locks", "cache", "cache/osv-scalibr", "cache/osv-scalibr/npm", "cache/osv-scalibr/PyPI",
        )

        def inaccessible():
            return {name for name in manifest_paths if not stat.S_IMODE((root / name).stat().st_mode) & stat.S_IROTH}

        demand(inaccessible() == set(manifest_paths), "negative control requires owner-only fixture files")
        locks, cache = root / "locks", root / "cache"
        # Mutation control: emulate the original cache-only normalization.
        for path in (locks, cache, *cache.rglob("*")):
            path.chmod(0o755 if path.is_dir() else 0o644)
        demand(inaccessible() == set(manifest_paths[:3]), "control failed to reproduce unreadable locks/config")
        normalize_image_mounts(root)
        demand(not inaccessible(), "the container cannot read all bind inputs")
        for name in manifest_paths:
            demand(stat.S_IMODE((root / name).stat().st_mode) == 0o644, f"unexpected fixture mode: {name}")
        for name in directory_paths:
            demand(stat.S_IMODE((root / name).stat().st_mode) == 0o755, f"unexpected bind-directory mode: {name}")
        for path in (root, root / "home"):
            demand(stat.S_IMODE(path.stat().st_mode) == 0o700, "private scratch ancestor was exposed")
    print("bind permissions PASS under umask 077; old omission blocked all three lock/config paths")


def verify_ci_routing(workflow, work_dir):
    """Exercise the actual workflow shell path gate in an isolated tiny repo."""
    source = Path(workflow).read_text()
    step = source.split("      - name: Check whether this PR changes the OSV fixture or runner\n", 1)[1]
    block = step.split("        run: |\n", 1)[1].split("      - name: ", 1)[0]
    gate = dedent(block)
    watched_companion = (
        "verification/osv-report/npm-coverage.py",
        "verification/osv-report/report.py",
    )
    cases = (
        (".github/workflows/ci.yml", "enabled=true"),
        ("scripts/report-osv.sh", "enabled=true"),
        ("verification/osv-report/check-image.py", "enabled=true"),
        ("verification/osv-report/image-verification.md", "enabled=true"),
        (watched_companion[0], "enabled=true"),
        (watched_companion[1], "enabled=true"),
        ("verification/osv-report/test-npm-coverage.py", "enabled=false"),
        ("verification/osv-report/npm-coverage.md", "enabled=false"),
        ("verification/osv-report/image-release-result.txt", "enabled=false"),
        ("src/unrelated/example.py", "enabled=false"),
    )
    with tempfile.TemporaryDirectory(prefix="osv-route-policy-", dir=work_dir) as directory:
        root = Path(directory)
        repo = root / "repo"
        repo.mkdir()
        env = {
            "HOME": str(root),
            "PATH": "/usr/bin:/bin",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GITHUB_OUTPUT": str(root / "gate.txt"),
        }

        def git(*args):
            proc = subprocess.run(("git", *args), cwd=repo, env=env, capture_output=True,
                                  stdin=subprocess.DEVNULL, check=True)
            return proc.stdout.decode().strip()

        def run_gate(candidate=gate):
            output = Path(env["GITHUB_OUTPUT"])
            output.unlink(missing_ok=True)
            proc = subprocess.run(("bash", "-e", "-c", candidate), cwd=repo, env=env,
                                  stdin=subprocess.DEVNULL, capture_output=True, check=False)
            return proc.returncode, output.read_text().strip() if output.exists() else ""

        git("init", "-q")
        git("config", "user.name", "Synthetic OSV test")
        git("config", "user.email", "synthetic@example.invalid")
        git("config", "commit.gpgSign", "false")
        git("commit", "--allow-empty", "-qm", "Synthetic base")
        base = git("rev-parse", "HEAD")
        result, output = run_gate()
        demand(result != 0 and output == "", "missing diff parent must fail closed")
        for path, answer in cases:
            fixture = repo / path
            fixture.parent.mkdir(parents=True, exist_ok=True)
            fixture.write_text("synthetic\n")
            git("add", "--", path)
            git("commit", "-qm", "Synthetic change")
            demand(run_gate() == (0, answer), f"routing mismatch for {path}")
            if path in watched_companion:
                # Remove one actual shell allowlist operand at a time. This
                # negative must complete normally but skip the required job.
                mutant = gate.replace(" " + path, "", 1)
                demand(mutant != gate and run_gate(mutant) == (0, "enabled=false"),
                       f"missing watch-path control did not isolate {path}")
            if path == "src/unrelated/example.py":
                mutant = gate.replace(" " + watched_companion[0], " " + path, 1)
                demand(mutant != gate and run_gate(mutant) == (0, "enabled=true"),
                       "broadened watch-path control did not admit unrelated source")
            git("reset", "--hard", base)
        git("commit", "--allow-empty", "-qm", "Synthetic no change")
        demand(run_gate() == (0, "enabled=false"), "empty diff must not start the image")
    print("CI path gate PASS: six opt-ins, five no-op diffs, missing-parent failure; 3/3 route mutants detected")
    verify_ci_standalone_route(source)


def verify_ci_standalone_route(source):
    step = source.split("      - name: Verify offline OSV reporting and exact lock coverage\n", 1)[1]
    step = step.split("\n  osv-image-fixture:", 1)[0]
    demand(step.splitlines()[0].strip() == "if: runner.os == 'Linux'",
           "standalone companion suite must remain in the Linux client")
    block = dedent(step.split("        run: |\n", 1)[1])
    commands = (
        ("bash -n scripts/report-osv.sh", "syntax"),
        ("python3 verification/osv-report/check.py", "legacy"),
        ("python3 verification/osv-report/check-main-policy.py", "main-routing"),
        ("python3 verification/osv-report/test-npm-coverage.py", "npm-standalone"),
    )
    # Run that exact YAML shell body with inert command functions. Flags, paths
    # or extra commands fail closed; no real test suite or network is invoked.
    stub = r'''bash() {
  [[ "$#" == 2 && "$1" == -n && "$2" == scripts/report-osv.sh ]] || return 91
  printf 'syntax\n'
}
python3() {
  [[ "$#" == 1 ]] || return 92
  case "$1" in
    verification/osv-report/check.py) printf 'legacy\n' ;;
    verification/osv-report/check-main-policy.py) printf 'main-routing\n' ;;
    verification/osv-report/test-npm-coverage.py) printf 'npm-standalone\n' ;;
    *) return 93 ;;
  esac
}
'''
    def checked(candidate):
        result = subprocess.run(("/usr/bin/bash", "-e", "-c", stub + candidate),
                                env={"PATH": "/nonexistent"}, capture_output=True,
                                stdin=subprocess.DEVNULL, check=False, text=True)
        return result.returncode, result.stdout.splitlines()

    expected = [label for _, label in commands]
    demand(checked(block) == (0, expected), "regular Linux step missed required standalone checks")
    for command, label in commands:
        lines = block.splitlines()
        demand(lines.count(command) == 1, f"expected one regular Linux {label} command")
        incomplete = "\n".join(line for line in lines if line != command)
        demand(checked(incomplete) == (0, [item for item in expected if item != label]),
               f"standalone omission control for {label} changed the wrong commands")
    print("Linux client test routing PASS: syntax, legacy, main policy and npm standalone; 4/4 omissions detected")


# A single inert executable is installed under four tool names in a sterile
# PATH. It cannot call Docker, the GitHub repo, or any advisory endpoint.
ADAPTER = r'''
import email.utils
import json
import os
from pathlib import Path
import shutil
import sys
tool = Path(sys.argv[0]).name
args = sys.argv[1:]
root = Path(os.environ["OSV_FIXTURE_ROOT"])
scenario = os.environ["OSV_FIXTURE_SCENARIO"]
if tool == "git":
    if args == ["rev-parse", "HEAD"]:
        print("a" * 40)
        raise SystemExit(0)
    mode, _, _, ref = (args + [""] * 4)[:4]
    lock = ref if mode == "ls-tree" else args[-1].removeprefix("HEAD:")
    if lock not in {"uv.lock", "package-lock.json"}:
        raise ValueError("unexpected git manifest")
    with (root / "input-argv.jsonl").open("a") as journal:
        print(json.dumps(["git", lock]), file=journal)
    if mode == "ls-tree":
        print("100644 blob synthetic\t" + lock)
    elif mode == "show":
        sys.stdout.buffer.write((root / "locks" / lock).read_bytes())
    else:
        raise ValueError("unexpected git command")
elif tool == "curl":
    ecosystem = args[-1].split("/")[-2]
    if ecosystem not in {"npm", "PyPI"}:
        raise ValueError("unexpected advisory ecosystem")
    with (root / "input-argv.jsonl").open("a") as journal:
        print(json.dumps(["curl", ecosystem]), file=journal)
    if ecosystem == "npm" and scenario == "missing":
        raise SystemExit(22)
    shutil.copyfile(root / "cache/osv-scalibr" / ecosystem / "all.zip",
                    args[args.index("--output") + 1])
    Path(args[args.index("--dump-header") + 1]).write_text(
        "Last-Modified: " + email.utils.formatdate(
            0 if ecosystem == "npm" and scenario == "stale" else None, usegmt=True
        ) + "\n"
    )
    sys.stdout.write("200")
elif tool == "timeout":
    if args[:2] not in (["120s", "python3"], ["180s", "docker"], ["45s", "python3"]):
        raise ValueError("unexpected timeout command")
    os.execvp(args[1], args[1:])
elif tool == "docker":
    with (root / "docker-argv.jsonl").open("a") as journal:
        print(json.dumps(args), file=journal)
    if args[0] == "run":
        lock = Path(args[args.index("--lockfile") + 1]).name
        result = json.loads((root / (lock + ".receipt")).read_text())
        if lock == "package-lock.json":
            mounts = {arg.split(",dst=", 1)[1].split(",", 1)[0]: arg.split(",src=", 1)[1].split(",", 1)[0]
                      for arg in args if arg.startswith("type=bind,src=") and arg.endswith(",readonly")}
            staged_lock = Path(mounts["/locks"]) / lock
            staged_db = Path(mounts["/db"]) / "osv-scalibr/npm/all.zip"
            if any(p.stat().st_mode & 0o222 for p in (staged_lock, staged_db,
                                                       staged_lock.with_name("osv-scanner.toml"))):
                raise ValueError("npm staged files not sealed")
            if scenario == "changed":
                # Fixture simulates an out-of-band host writer, not Docker access.
                staged_db.chmod(0o644)
                with staged_db.open("ab") as db:
                    db.write(b"host-mutation-control")
            if scenario == "stale-after":
                (staged_lock.parent.parent / "npm.headers").write_text("Last-Modified: " +
                    email.utils.formatdate(0, usegmt=True) + "\n")
            if scenario == "diagnostics":
                print("MUST-NOT-LEAK-TEST", file=sys.stderr)
            if scenario in ("clean", "mismatch"):
                for pkg in result["results"][0]["packages"]:
                    pkg["vulnerabilities"] = []
                print(json.dumps(result))
                raise SystemExit(0)
        print(json.dumps(result))
        raise SystemExit(1)  # controlled fixture has findings
    if args[0] != "pull":
        raise ValueError("unexpected Docker command")
else:
    raise ValueError("unexpected adapter")
'''


def verify_runner_image_argv(runner, work_dir):
    runner = Path(runner).resolve()
    validator = runner.parent.parent / "verification" / "osv-report" / "report.py"
    original = runner.read_text()
    # These mutants preserve the expected pin assignment and all observations
    # other than one effective Docker image argument.
    old_pull = 'docker pull --platform=linux/amd64 "$image"'
    old_run = '--workdir /locks "$image" scan source'
    demand(original.count(old_pull) == original.count(old_run) == 1, "runner command shape changed; review argv test")
    alternate = "example.invalid/fixture-image@sha256:" + "9" * 64
    alternatives = {
        "pull": original.replace(old_pull, f'docker pull --platform=linux/amd64 "{alternate}"'),
    }
    for manifest in MANIFEST.values():
        substitute = f'$(if [[ "$lock" == "{manifest}" ]]; then printf %s "{alternate}"; else printf %s "$image"; fi)'
        alternatives[manifest] = original.replace(old_run, f'--workdir /locks "{substitute}" scan source')

    with tempfile.TemporaryDirectory(prefix="osv-argv-policy-", dir=work_dir) as directory:
        root = Path(directory)
        write_fixtures(root)
        for ecosystem, manifest in MANIFEST.items():
            (root / (manifest + ".receipt")).write_text(json.dumps(solved_fixture(ecosystem)))
        helper = root / "verification/osv-report"
        helper.mkdir(parents=True)
        (helper / "report.py").write_bytes(validator.read_bytes())
        companion = validator.with_name("npm-coverage.py")
        (helper / companion.name).write_bytes(companion.read_bytes())
        npm_zip = root / "cache/osv-scalibr/npm/all.zip"
        opaque_zip = npm_zip.read_bytes()
        # Keep #80's actual-image fixture unchanged (the legacy v-prefix is
        # valid for the pinned scanner). Only the separate inert join uses
        # strict metadata for its positive control.
        with ZipFile(npm_zip) as original_archive:
            rows = {m: original_archive.read(m) for m in original_archive.namelist()}
        rows["TEST-OSV-NPM-EXACT.json"] = rows["TEST-OSV-NPM-EXACT.json"].replace(b"v1.2.3", b"1.2.3")
        with ZipFile(npm_zip, "w", compression=ZIP_DEFLATED) as strict_archive:
            for name, data in rows.items():
                strict_archive.writestr(name, data)
        strict_zip = npm_zip.read_bytes()

        # Independent no-findings control: keep active npm advisories but
        # give them literal package identities absent from the locked domain.
        with ZipFile(npm_zip, "w", compression=ZIP_DEFLATED) as clear_archive:
            for i, (name, data) in enumerate(rows.items()):
                entry = json.loads(data)
                for affected in entry.get("affected", []):
                    pkg = affected.get("package", {})
                    if pkg.get("ecosystem") == "npm":
                        pkg["name"] = f"outside-fixture-domain-{i}"
                clear_archive.writestr(name, json.dumps(entry))
        clear_zip = npm_zip.read_bytes()
        bins, tmp = root / "bin", root / "tmp"
        bins.mkdir()
        tmp.mkdir(mode=0o700)
        for name in ("git", "curl", "timeout", "docker"):
            path = bins / name
            path.write_text("#!" + sys.executable + "\n" + ADAPTER)
            path.chmod(0o700)
        for name in ("mktemp", "mkdir", "rm", "cut", "chmod", "cmp", "sha256sum"):
            (bins / name).symlink_to("/usr/bin/" + name)
        (bins / "python3").symlink_to(sys.executable)
        env = {
            "PATH": str(bins), "HOME": str(root / "home"), "TMPDIR": str(tmp),
            "OSV_FIXTURE_ROOT": str(root),
        }

        def run_candidate(source, scenario="pass", *, npm_only=False):
            journal = root / "docker-argv.jsonl"
            inputs = root / "input-argv.jsonl"
            journal.unlink(missing_ok=True)
            inputs.unlink(missing_ok=True)
            script = root / "runner.sh"
            script.write_text(source)
            npm_zip.write_bytes({"unsupported": opaque_zip, "clean": clear_zip}.get(scenario, strict_zip))
            flags = ("--npm-only",) if npm_only else ()
            result = subprocess.run(("/usr/bin/bash", str(script), *flags),
                                    env=dict(env, OSV_FIXTURE_SCENARIO=scenario), cwd=root,
                                    capture_output=True, stdin=subprocess.DEVNULL,
                                    text=True, timeout=20, check=False)
            demand(not result.stderr, f"synthetic runner leaked stderr: {result.stderr!r}")
            lines = result.stdout.splitlines()
            pypi = "uv.lock: NOT SCANNED (automatic report covers npm only)" if npm_only else "uv.lock: FINDINGS"
            observed_inputs = [json.loads(row) for row in inputs.read_text().splitlines()]
            expected_manifests = ("package-lock.json",) if npm_only else ("uv.lock", "package-lock.json")
            expected_ecosystems = ("npm",) if npm_only else ("PyPI", "npm")
            demand(observed_inputs == ([["git", lock] for lock in expected_manifests for _ in range(2)]
                                       + [["curl", ecosystem] for ecosystem in expected_ecosystems]),
                   "unexpected lock read or advisory fetch")
            demand(len(lines) == 3 and lines[0] == pypi, "PyPI output or coverage lane changed")
            demand(lines[2].startswith("package-lock.json coverage:"), "missing npm coverage line")
            demand(all(token not in result.stdout for token in ("TEST-OSV-", "agentops-fixture", "MUST-NOT-LEAK-TEST")),
                   "coverage output leaked evidence payload")
            trace = [json.loads(line) for line in journal.read_text().splitlines()]
            commands = ["pull"]
            if not npm_only:
                commands.append("run")
            if scenario not in ("missing", "stale"):
                commands.append("run")
            demand([argv[0] for argv in trace] == commands, "unexpected number of scanner calls")
            return result.returncode, lines, trace

        def complete_trace(source):
            status, lines, trace = run_candidate(source)
            demand(status == 0 and lines[1] == "package-lock.json: FINDINGS", "synthetic receipt acceptance changed")
            demand(lines[2].startswith("package-lock.json coverage: TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT;"),
                   f"expected strict npm coverage agreement: {lines[2]!r}")
            for wanted in ("relevant-ids=2", "locked-pairs=7", "unresolved=0", "expected-tuples=3",
                           "scanner-tuples=3", "missing=0", "unexpected=0", "commit=" + "a" * 40,
                           "archive-sha256=" + sha256(strict_zip).hexdigest(),
                           "receipt-sha256=" + sha256((json.dumps(solved_fixture("npm")) + "\n").encode()).hexdigest(),
                           "lock-sha256=" + sha256((root / "locks" / MANIFEST["npm"]).read_bytes()).hexdigest()):
                demand(wanted in lines[2], f"runner omitted provenance or counts: {wanted}")
            return trace

        def check_images(trace):
            demand(trace[0] == ["pull", "--platform=linux/amd64", EXPECTED_IMAGE], "pull image mismatch")
            for manifest, argv in zip(("uv.lock", "package-lock.json"), trace[1:]):
                tail = ["scan", "source", "--offline", "--all-packages", "--format=json", "--verbosity=warn",
                        "--config", "/locks/osv-scanner.toml", "--lockfile", "/locks/" + manifest]
                demand(argv[-len(tail):] == tail, f"wrong or unbounded scan: {manifest}")
                demand(argv[-len(tail) - 1] == EXPECTED_IMAGE, f"{manifest} image mismatch")
                demand("--network=none" in argv and "--read-only" in argv, "scanner isolation flags missing")

        check_images(complete_trace(original))
        cases = {
            "missing": (2, "NOT SCANNED", "NOT VERIFIED (scan inputs unavailable)"),
            "stale": (2, "NOT SCANNED", "NOT VERIFIED (scan inputs unavailable)"),
            "stale-after": (0, "FINDINGS", "NOT VERIFIED (database freshness)"),
            "changed": (0, "FINDINGS", "NOT VERIFIED (invalid or changed companion input)"),
            "diagnostics": (2, "NOT SCANNED", "NOT VERIFIED (scanner diagnostics)"),
            "unsupported": (0, "FINDINGS", "MISMATCH OR UNSUPPORTED;"),
            "mismatch": (2, "NO MATCHES (ADVISORY MATCH COVERAGE UNVERIFIED)", "MISMATCH OR UNSUPPORTED;"),
        }
        for scenario, (want_status, want_report, want_coverage) in cases.items():
            status, lines, _ = run_candidate(original, scenario)
            demand(status == want_status and lines[1].startswith("package-lock.json: " + want_report)
                   and lines[2].startswith("package-lock.json coverage: " + want_coverage),
                   f"unexpected {scenario} routing/output: {status} {lines!r}")
            if scenario == "unsupported":
                demand("unresolved=1" in lines[2], "opaque relevant metadata silently accepted")
            if scenario == "mismatch":
                demand("missing=3" in lines[2], "false-clean exact inventory did not report missing tuples")
        print("npm coverage routing PASS: exact positive, 7 failure controls, unchanged report verdict/exit/PyPI")

        def check_main_lane(source, scenario, expected):
            want_status, want_label = expected
            status, lines, trace = run_candidate(source, scenario, npm_only=True)
            if scenario not in ("missing", "stale"):
                demand(len(trace) == 2 and trace[1][-1] == "/locks/package-lock.json"
                       and "--network=none" in trace[1] and "--read-only" in trace[1],
                       "automatic scanner is not the single isolated npm command")
            demand(status == want_status and lines[1] == "package-lock.json: " + want_label,
                   f"automatic {scenario} status/verdict not justified: {status} {lines!r}")
            if scenario in ("pass", "clean"):
                demand(lines[2].startswith("package-lock.json coverage: TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT;"),
                       "success lacked independent same-run agreement")
            if scenario == "clean":
                demand("expected-tuples=0; scanner-tuples=0;" in lines[2], "no-findings receipt was not empty")

        positives = {
            "pass": (0, "FINDINGS"),
            "clean": (0, "NO KNOWN FINDINGS (same-run npm advisory tuple agreement)"),
        }
        failures = {
            "missing": (2, "NOT SCANNED (scanner, manifest, or fresh database unavailable)"),
            "stale": (2, "NOT SCANNED (scanner, manifest, or fresh database unavailable)"),
            "stale-after": (2, "FINDINGS (advisory match coverage unverified)"),
            "changed": (2, "FINDINGS (advisory match coverage unverified)"),
            "diagnostics": (2, "NOT SCANNED"),
            "unsupported": (2, "FINDINGS (advisory match coverage unverified)"),
            "mismatch": (2, "NO MATCHES (ADVISORY MATCH COVERAGE UNVERIFIED)"),
        }
        for scenario, expected in (positives | failures).items():
            check_main_lane(original, scenario, expected)
        faults = (
            ("manifests=(package-lock.json)", "manifests=(uv.lock package-lock.json)", "pass", positives["pass"],
             "unexpected lock read or advisory fetch"),
            ("ecosystems=(npm)", "ecosystems=(PyPI npm)", "pass", positives["pass"],
             "unexpected lock read or advisory fetch"),
            ('exit "$((incomplete * 2))"', "exit 0", "mismatch", failures["mismatch"],
             "status/verdict not justified"),
        )
        for old, new, scenario, expected, reason in faults:
            demand(original.count(old) == 1, "automatic runner mutation anchor changed")
            try:
                check_main_lane(original.replace(old, new), scenario, expected)
            except ValueError as exc:
                demand(reason in str(exc), f"unintended mutation failure: {exc}")
            else:
                raise ValueError("automatic negative control survived")
        print("main npm-only runner PASS: 2 positive receipts, 7 operational controls, 3 mutations rejected")
        for key, candidate in alternatives.items():
            # The synthetic runner must still complete; only the intended
            # changed argument may explain failure of the independent check.
            trace = complete_trace(candidate)
            try:
                check_images(trace)
            except ValueError as exc:
                demand(str(exc) == f"{key} image mismatch", f"unexpected mutation detection: {exc}")
            else:
                raise ValueError(f"retained-pin argument mutation survived: {key}")
    print("production runner argv PASS: exact pinned pull and both scans; 3/3 override mutants rejected")


def execute(args):
    reject_mutants()
    verify_bounded_gate()
    verify_image_mount_modes(args.work_dir)
    if args.workflow:
        verify_ci_routing(args.workflow, args.work_dir)
    if args.runner:
        verify_runner_image_argv(args.runner, args.work_dir)
    if not args.binary and not args.image:
        print("actual scanner NOT RUN (model-only)")
        return
    binary = Path(args.binary).resolve() if args.binary else None
    if binary:
        with binary.open("rb") as s:
            digest = file_digest(s, "sha256").hexdigest()
        demand(digest == RELEASE_SHA, "official v2.8.0 binary digest mismatch")
    with tempfile.TemporaryDirectory(prefix="osv-synthetic-", dir=args.work_dir) as tmp:
        root = Path(tmp)
        write_fixtures(root)
        locks, cache = root / "locks", root / "cache"
        if args.image:
            normalize_image_mounts(root)
        for ecosystem, manifest in MANIFEST.items():
            if binary:
                prefix = ["/usr/bin/unshare", "-Urn", "--", str(binary)]
                source, config = manifest, "osv-scanner.toml"
                env = {"HOME": str(root / "home"), "PATH": "/usr/bin:/bin",
                       "OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY": str(cache)}
            else:
                # Unprivileged networkless container, no pull during this run.
                # Bind children explicitly as the production script does.
                prefix = ["docker", "run", "--pull=never", "--rm", "--platform=linux/amd64",
                          "--network=none", "--cap-drop=ALL", "--read-only",
                          "--security-opt=no-new-privileges", "--user", "65534:65534",
                          "--tmpfs", "/tmp:rw,nosuid,nodev", "--env", "HOME=/tmp",
                          "--env", "OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY=/db",
                          "--mount", f"type=bind,src={locks},dst=/locks,readonly",
                          "--mount", f"type=bind,src={cache},dst=/db,readonly",
                          "--workdir", "/locks", EXPECTED_IMAGE]
                source, config, env = f"/locks/{manifest}", "/locks/osv-scanner.toml", None
            command = prefix + ["scan", "source", "--offline", "--all-packages", "--format=json",
                                "--verbosity=warn", "--config", config, "--lockfile", source]
            out = subprocess.run(command, cwd=locks, env=env, stdin=subprocess.DEVNULL,
                                 capture_output=True, timeout=90, check=False)
            print(f"actual {ecosystem}: engine status {out.returncode}, stdout {len(out.stdout)} bytes,"
                  f" stderr {len(out.stderr)} bytes", flush=True)
            if args.receipt_dir:
                destination = Path(args.receipt_dir)
                destination.mkdir(parents=True, exist_ok=True)
                (destination / f"{ecosystem}.stdout.json").write_bytes(out.stdout)
                (destination / f"{ecosystem}.stderr.txt").write_bytes(out.stderr)
            demand(not out.stderr, f"unexpected scanner diagnostics: {out.stderr[:800]!r}")
            pins, matches = assert_receipt(ecosystem, json.loads(out.stdout), out.returncode, str(locks / manifest) if binary else None)
            print(f"actual {ecosystem} PASS: exact {len(pins)} inventory tuples, exact {len(matches)} advisory tuples")
            for match in sorted(matches):
                print("  " + " ".join(match))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--binary", help="exact SHA-256-pinned Linux v2.8.0 release executable")
    how.add_argument("--image", action="store_true", help="locally preloaded exact v2.8.0 image, no pull")
    parser.add_argument("--workflow", help="exercise the real CI path gate in a local synthetic Git repo")
    parser.add_argument("--runner", help="observe the exact production runner argv with inert synthetic tools")
    parser.add_argument("--work-dir", default=None)
    parser.add_argument("--receipt-dir", default=None)
    execute(parser.parse_args())
