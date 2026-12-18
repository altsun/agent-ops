#!/usr/bin/env python3
"""Offline positive/negative controls for OSV Scanner v2.8.0; no real advisories."""
import argparse
from copy import deepcopy
from hashlib import file_digest
from pathlib import Path
import json
import os
import subprocess
import tempfile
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
    demand(source in {manifest, "/locks/" + manifest, "./" + manifest, emitted_path}, f"wrong source {source!r}")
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
                       "wrong advisory identity", "duplicate pin", "wrong source", "no status"):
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
            else:
                status = 0
            try:
                assert_receipt(ecosystem, model, status)
            except ValueError:
                count += 1
            else:
                raise RuntimeError(f"survived verifier mutation: {ecosystem} {mutant}")
        print(f"oracle positive control {ecosystem}: {len(pins)} pins, {len(advs)} expected matches")
    print(f"negative verifier controls rejected {count}/16 (engine not used for these controls)")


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


def execute(args):
    reject_mutants()
    verify_bounded_gate()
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
        for ecosystem, manifest in MANIFEST.items():
            if binary:
                prefix = ["/usr/bin/unshare", "-Urn", "--", str(binary)]
                source, config = manifest, "osv-scanner.toml"
                env = {"HOME": str(root / "home"), "PATH": "/usr/bin:/bin",
                       "OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY": str(cache)}
            else:
                # Unprivileged networkless container, no pull during this run.
                # Bind children explicitly as the production script does.
                for folder in (locks, cache, *cache.rglob("*")):
                    folder.chmod(0o755 if folder.is_dir() else 0o644)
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
    parser.add_argument("--work-dir", default=None)
    parser.add_argument("--receipt-dir", default=None)
    execute(parser.parse_args())
