"""Independent literal controls and native Git synthetic bundle-cache replay."""

import hashlib
import itertools
import json
import os
import random
import runpy
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PRE = Path(__file__).with_name("preflight.py")


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def blob(value):
    # Independent known-answer Git SHA-1 object identity from original fixture bytes.
    return hashlib.sha1(f"blob {len(value)}\0".encode() + value, usedforsecurity=False).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, sort_keys=True), encoding="utf-8")


class Fixture:
    def __init__(self, root):
        self.root = root
        self.source = root / "origin"
        self.source.mkdir()
        home = root / "fixture-home"
        home.mkdir()
        self.template = root / "fixture-template"
        self.template.mkdir()
        config = home / "empty"
        config.write_bytes(b"")
        exe = shutil.which("git")
        require(exe, "trusted local git missing")
        self.git = str(Path(exe).resolve())
        self.env = {
            k: os.environ[k]
            for k in ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT")
            if k in os.environ
        }
        self.env.update(
            {
                "GIT_CONFIG_GLOBAL": str(config),
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_ATTR_NOSYSTEM": "1",
                "GIT_ALLOW_PROTOCOL": "file",
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_NO_LAZY_FETCH": "1",
                "HOME": str(home),
                "USERPROFILE": str(home),
                "LC_ALL": "C",
                "LANG": "C",
                "GIT_AUTHOR_DATE": "2026-12-01T00:00:00Z",
                "GIT_COMMITTER_DATE": "2026-12-01T00:00:00Z",
            }
        )
        self.cmd(self.source, "init", "-b", "main", f"--template={self.template}")
        self.cmd(self.source, "config", "user.name", "Synthetic Fixture")
        self.cmd(self.source, "config", "user.email", "synthetic@example.invalid")
        self.cmd(self.source, "config", "core.autocrlf", "false")
        self.locks = {"package-lock.json": b'{"fixture":1}\n', "uv.lock": b"fixture = 1\n"}
        for name, value in self.locks.items():
            (self.source / name).write_bytes(value)
        (self.source / "README.md").write_bytes(b"synthetic checkout only\n")
        rng = random.Random(42)
        (self.source / "payload.bin").write_bytes(rng.randbytes(2 * 1024 * 1024))
        self.commit("fixture base")
        self.old = self.observation()
        self.bundle("old.bundle")
        for step in range(3):
            (self.source / "payload.bin").write_bytes(rng.randbytes(2 * 1024 * 1024))
            self.locks["package-lock.json"] = f'{{"fixture":{step + 2}}}\n'.encode()
            (self.source / "package-lock.json").write_bytes(self.locks["package-lock.json"])
            self.commit(f"fixture snapshot {step}")
        self.current = self.observation()
        self.bundle("cache.bundle")
        # Real local metadata and untracked sentinels must never enter the output.
        self.cmd(self.source, "config", "synthetic.marker", "local-config-not-copied")
        (self.source / "untracked-synthetic.txt").write_bytes(b"not in Git")
        hooks = self.source / ".git/hooks"
        hooks.mkdir(exist_ok=True)
        (hooks / "pre-push").write_bytes(b"#!/bin/sh\n# synthetic local hook marker\nexit 1\n")
        self.sentinels = {
            p: digest(p)
            for p in (
                self.source / ".git/config",
                hooks / "pre-push",
                self.source / "untracked-synthetic.txt",
            )
        }

    def cmd(self, cwd, *args, allowed=(0,), data=None):
        r = subprocess.run(
            [self.git, "-C", str(cwd), *args],
            env=self.env,
            input=data,
            capture_output=True,
            timeout=120,
            check=False,
        )
        require(r.returncode in allowed, f"fixture git failed: {args[0]}")
        return r

    def commit(self, title):
        self.cmd(self.source, "add", "--", "README.md", "payload.bin", *self.locks)
        self.cmd(self.source, "commit", "-m", title)

    def observation(self):
        base = self.cmd(self.source, "rev-parse", "HEAD").stdout.decode().strip()
        tree = self.cmd(self.source, "rev-parse", "HEAD^{tree}").stdout.decode().strip()
        return {
            "schema": 1,
            "repository": "synthetic:cache-fixture",
            "ref": "refs/heads/main",
            "base": base,
            "tree": tree,
            "locks": {name: blob(value) for name, value in self.locks.items()},
        }

    def bundle(self, name, *extra):
        self.cmd(self.source, "bundle", "create", str(self.root / name), "refs/heads/main", *extra)

    def receipt(self, bundle, observation=None, declared=None, wrong_digest=None):
        observation = self.current if observation is None else observation
        declared = observation if declared is None else declared
        write_json(self.root / "observation.json", observation)
        write_json(
            self.root / "receipt.json",
            {
                "schema": 1,
                "source": declared,
                "bundle_sha256": wrong_digest or digest(self.root / bundle),
            },
        )

    def invoke(self, bundle="cache.bundle", *, program=PRE, keep=False, optimized=False):
        args = [sys.executable, "-I", "-B"]
        if optimized:
            args.append("-O")
        args += [str(program), "--workspace", str(self.root), "--bundle", bundle]
        if keep:
            args.append("--keep-checkout")
        r = subprocess.run(args, capture_output=True, text=True, timeout=180, check=False)
        try:
            result = json.loads(r.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError("preflight did not emit JSON") from exc
        return r.returncode, result

    def expect(self, name, reason, bundle="cache.bundle", **kwargs):
        code, report = self.invoke(bundle, **kwargs)
        require(
            (code, report.get("status"), report.get("reason")) == (1, "HOLD", reason),
            f"{name}: expected {reason}, received {report}",
        )
        return name


def test_cases(f):
    controls = []
    f.receipt("cache.bundle")
    code, result = f.invoke(keep=True)
    require(code == 0 and result["status"] == "SOURCE_READY", "valid fixture rejected")
    require(
        result["base"] == f.current["base"]
        and result["tree"] == f.current["tree"]
        and result["locks"] == f.current["locks"],
        "exact source mismatch",
    )
    require(
        result["authority"] == dict.fromkeys(("push", "hook", "merge", "deploy"), False),
        "overclaim authority",
    )
    checkout = f.root / result["checkout"]
    require(checkout.is_dir() and checkout != f.source, "independent checkout missing")
    require(
        not (checkout / "untracked-synthetic.txt").exists()
        and not (checkout / ".git/hooks/pre-push").exists()
        and not (checkout / ".git/objects/info/alternates").exists(),
        "source state copied",
    )
    require(
        f.cmd(checkout, "config", "--local", "--get", "synthetic.marker", allowed=(1,)).returncode
        == 1,
        "source config copied",
    )
    require(f.cmd(checkout, "remote").stdout == b"", "unexpected remote authority")
    require(
        f.cmd(checkout, "status", "--porcelain", "--untracked-files=all").stdout == b"",
        "dirty actual checkout",
    )
    require(
        all((checkout / name).read_bytes() == value for name, value in f.locks.items()),
        "independent raw lock oracle mismatch",
    )
    require(
        all(digest(path) == expected for path, expected in f.sentinels.items()),
        "source config/worktree/hook mutated",
    )
    require(digest(f.root / "cache.bundle") == result["bundle_sha256"], "cache mutated")
    controls.append("valid-full-independent")

    f.receipt("cache.bundle", declared=f.old)
    controls.append(f.expect("stale-cache-receipt", "source_provenance_mismatch"))
    f.receipt("old.bundle")
    controls.append(f.expect("stale-bundle-head", "bundle_head_mismatch", "old.bundle"))
    tree = {**f.current, "tree": "0" * 40}
    f.receipt("cache.bundle", observation=tree)
    controls.append(f.expect("wrong-tree", "tree_mismatch"))
    lock = {**f.current, "locks": {**f.current["locks"], "uv.lock": "0" * 40}}
    f.receipt("cache.bundle", observation=lock)
    controls.append(f.expect("wrong-lock-blob", "lock_blob_mismatch"))
    missing = {**f.current, "locks": {"missing.lock": "0" * 40}}
    f.receipt("cache.bundle", observation=missing)
    controls.append(f.expect("missing-lock", "lock_missing"))
    unsafe = {**f.current, "locks": {"../private.lock": "0" * 40}}
    f.receipt("cache.bundle", observation=unsafe)
    controls.append(f.expect("unsafe-lock", "lock_schema"))
    wrong_scope = {**f.current, "repository": "https://example.invalid/repo"}
    f.receipt("cache.bundle", observation=wrong_scope)
    controls.append(f.expect("non-synthetic", "synthetic_scope"))
    f.receipt("cache.bundle", wrong_digest="0" * 64)
    controls.append(f.expect("wrong-cache-digest", "bundle_digest_mismatch"))
    data = (f.root / "cache.bundle").read_bytes()
    (f.root / "truncate.bundle").write_bytes(data[:-128])
    f.receipt("truncate.bundle")
    controls.append(f.expect("resealed-truncated-pack", "bundle_clone_failed", "truncate.bundle"))
    f.bundle("incremental.bundle", "^" + f.old["base"])
    f.receipt("incremental.bundle")
    controls.append(
        f.expect("missing-base-incremental", "bundle_not_complete", "incremental.bundle")
    )
    f.cmd(f.source, "branch", "extra", f.current["base"])
    f.bundle("extra.bundle", "refs/heads/extra")
    f.receipt("extra.bundle")
    controls.append(f.expect("extra-ref", "bundle_head_mismatch", "extra.bundle"))
    f.receipt("cache.bundle")
    p = f.root / "observation.json"
    p.write_text(
        p.read_text(encoding="utf-8").replace('"schema": 1', '"schema": 1, "schema": 1'),
        encoding="utf-8",
    )
    controls.append(f.expect("duplicate-json", "duplicate_json_key"))
    f.receipt("cache.bundle")
    controls.append(f.expect("optimized-entrypoint", "optimized_python_disabled", optimized=True))

    # Shallow source: record actual construction outcome and preflight disposition.
    shallow = f.root / "shallow"
    f.cmd(
        f.root,
        "clone",
        "--depth=1",
        "--no-tags",
        "--branch",
        "main",
        f.source.as_uri(),
        str(shallow),
    )
    require(
        f.cmd(shallow, "rev-parse", "--is-shallow-repository").stdout.strip() == b"true",
        "shallow fixture not shallow",
    )
    make = f.cmd(
        shallow,
        "bundle",
        "create",
        str(f.root / "shallow.bundle"),
        "refs/heads/main",
        allowed=(0, 1, 128),
    )
    if make.returncode == 0:
        f.receipt("shallow.bundle")
        code, report = f.invoke("shallow.bundle")
        require(
            code == 1
            and report["status"] == "HOLD"
            and report["reason"]
            in (
                "bundle_not_complete",
                "bundle_clone_failed",
                "shallow_checkout",
                "missing_objects",
                "object_integrity",
            ),
            f"shallow bundle incorrectly admitted: {report}",
        )
        controls.append("shallow-bundle-" + report["reason"])
    else:
        controls.append("shallow-bundle-construction-refused")
    return controls


def actual_mutants(f):
    text = PRE.read_text(encoding="utf-8")
    tests = (
        (
            "skip-source-provenance",
            'require(receipt["source"] == observation, "source_provenance_mismatch")',
            'require(True, "source_provenance_mismatch")',
            "cache.bundle",
            f.current,
            f.old,
            None,
            "source_provenance_mismatch",
        ),
        (
            "skip-digest",
            'require(digest == receipt["bundle_sha256"], "bundle_digest_mismatch")',
            'require(True, "bundle_digest_mismatch")',
            "cache.bundle",
            f.current,
            f.current,
            "0" * 64,
            "bundle_digest_mismatch",
        ),
        (
            "skip-exact-ref",
            'require(heads == expected_head, "bundle_head_mismatch")',
            'require(True, "bundle_head_mismatch")',
            "extra.bundle",
            f.current,
            f.current,
            None,
            "bundle_head_mismatch",
        ),
        (
            "skip-tree",
            '== source["tree"].encode(),\n        "tree_mismatch",',
            'or True,\n        "tree_mismatch",',
            "cache.bundle",
            {**f.current, "tree": "0" * 40},
            None,
            None,
            "tree_mismatch",
        ),
        (
            "skip-lock-blob",
            'require(mode == "100644" and oid == expected, "lock_blob_mismatch")',
            'require(True, "lock_blob_mismatch")',
            "cache.bundle",
            {**f.current, "locks": {**f.current["locks"], "uv.lock": "0" * 40}},
            None,
            None,
            "lock_blob_mismatch",
        ),
    )
    killed = []
    for name, old, replacement, bundle, obs, declared, wrong_digest, reason in tests:
        require(text.count(old) == 1, f"mutation anchor missing: {name}")
        f.receipt(bundle, observation=obs, declared=declared, wrong_digest=wrong_digest)
        f.expect(name + "-baseline", reason, bundle)
        program = f.root / f"{name}.py"
        program.write_text(text.replace(old, replacement, 1), encoding="utf-8")
        code, report = f.invoke(bundle, program=program)
        require(
            code == 0 and report["status"] == "SOURCE_READY",
            f"mutant not demonstrated: {name} {report}",
        )
        killed.append(name)
    return killed


def model():
    # Independently transcribed bounded conjunction: current identity, digest,
    # complete object closure, exact tree, locks, safe topology, clean independent
    # checkout, immutable cache. Only all-valid is accepted; no authority inferred.
    def decision(facts):
        for value in facts:
            if not value:
                return False
        return True

    worlds = tuple(itertools.product((False, True), repeat=8))
    actual = [decision(bits) for bits in worlds]
    expected = [False] * 255 + [True]
    fp = sum(a and not b for a, b in zip(actual, expected, strict=True))
    fn = sum(b and not a for a, b in zip(actual, expected, strict=True))
    require((sum(actual), fp, fn) == (1, 0, 0), "bounded policy oracle mismatch")
    return {"worlds": len(worlds), "accepted": sum(actual), "FP": fp, "FN": fn}


def benchmark(f):
    cold, warm = [], []
    hashes = []
    for i in range(3):
        name = f"cold-{i}.bundle"
        start = time.perf_counter()
        f.bundle(name)
        f.receipt(name)
        code, result = f.invoke(name)
        cold.append(time.perf_counter() - start)
        require(code == 0 and result["base"] == f.current["base"], "cold benchmark failed")
        hashes.append(result["bundle_sha256"])
        f.receipt("cache.bundle")
        start = time.perf_counter()
        code, result = f.invoke()
        warm.append(time.perf_counter() - start)
        require(code == 0 and result["base"] == f.current["base"], "warm benchmark failed")
    return {
        "fixture_base": f.current["base"],
        "bundle_bytes": (f.root / "cache.bundle").stat().st_size,
        "cold_seconds": [round(x, 4) for x in cold],
        "warm_seconds": [round(x, 4) for x in warm],
        "cold_median": round(statistics.median(cold), 4),
        "warm_median": round(statistics.median(warm), 4),
        "same_cold_bundle_digest": len(set(hashes + [digest(f.root / "cache.bundle")])) == 1,
        "scope": "local bundle construction+validation vs reused bundle validation; no network",
    }


def bad_tree(f):
    # Git index creates a synthetic symlink object without creating an OS symlink.
    oid = f.cmd(f.source, "hash-object", "-w", "--stdin", data=b"README.md").stdout.decode().strip()
    f.cmd(f.source, "update-index", "--add", "--cacheinfo", f"120000,{oid},synthetic-link")
    f.cmd(f.source, "commit", "-m", "synthetic unsupported tree")
    new = f.observation()
    f.bundle("symlink.bundle")
    f.receipt("symlink.bundle", observation=new)
    return f.expect("unsupported-symlink-tree", "unsupported_tree_entry", "symlink.bundle")


def topology_controls(f):
    # Construct Git trees directly: no case-colliding OS files are created.
    base_rows = f.cmd(f.source, "ls-tree", "-z", f.current["base"]).stdout
    oid = f.current["locks"]["uv.lock"].encode()
    cases = (
        ("same-directory", ("A/one", "A/two"), True),
        ("directory-case-conflict", ("A/one", "a/two"), False),
        ("nested-directory-case-conflict", ("A/B/one", "A/b/two"), False),
        ("file-directory-conflict", ("A", "a/two"), False),
        ("file-case-conflict", ("A", "a"), False),
    )

    def oracle(paths):
        # Pairwise segment comparison rather than prefix-map implementation.
        for first, second in itertools.combinations(paths, 2):
            left, right = first.split("/"), second.split("/")
            for x, y in zip(left, right, strict=False):
                if x.lower() != y.lower():
                    break
                if x != y:
                    return False
            else:
                return False
        return True

    def tree(paths, initial=b""):
        folders = {}
        rows = initial
        for path in paths:
            if "/" in path:
                parent, child = path.split("/", 1)
                folders.setdefault(parent, []).append(child)
            else:
                rows += b"100644 blob " + oid + b"\t" + path.encode() + b"\0"
        for name, children in folders.items():
            child_oid = tree(children)
            rows += b"040000 tree " + child_oid + b"\t" + name.encode() + b"\0"
        return f.cmd(f.source, "mktree", "-z", data=rows).stdout.strip()

    controls = []
    # A targeted mutant of the actual tree guard, reproducing the old whole-path
    # check, is evaluated before any checkout, equally on Windows and Linux.
    original = PRE.read_text(encoding="utf-8")
    old = '            require(previous == identity, "portable_path_conflict")'
    require(original.count(old) == 1, "topology mutation anchor missing")
    program = f.root / "mutant-topology.py"
    program.write_text(original.replace(old, "            pass", 1), encoding="utf-8")
    mutated = runpy.run_path(str(program))
    real = runpy.run_path(str(PRE))
    mutant_parent = f.root / "topology-mutant"
    mutant_parent.mkdir()
    real_git = real["Git"](mutant_parent)
    killed = []
    for name, paths, valid in cases:
        require(oracle(paths) is valid, f"topology oracle mismatch {name}")
        tree_oid = tree(paths, base_rows).decode()
        commit = (
            f.cmd(f.source, "commit-tree", tree_oid, "-p", f.current["base"], "-m", name)
            .stdout.decode()
            .strip()
        )
        f.cmd(f.source, "update-ref", "refs/heads/main", commit)
        observation = f.observation()
        bundle = name + ".bundle"
        f.bundle(bundle)
        f.receipt(bundle, observation=observation)
        if valid:
            code, report = f.invoke(bundle)
            require(code == 0 and report["status"] == "SOURCE_READY", name + ": positive")
        else:
            f.expect(name, "portable_path_conflict", bundle)
            # Guard mutation deliberately admits the topology at the actual
            # tree inspection boundary, never checks out conflicting paths.
            admitted = mutated["tree_entries"](real_git, f.source, commit)
            require(set(paths) <= set(admitted), "topology mutant not demonstrated")
            killed.append(name)
        controls.append(name)
    f.cmd(f.source, "update-ref", "refs/heads/main", f.current["base"])
    require(len(killed) == 4, "topology mutant not killed by all four controls")
    return controls, "skip-portable-path-prefix"


def main():
    if not __debug__:
        raise SystemExit("Cache verification requires assertions enabled")
    with tempfile.TemporaryDirectory(prefix="git-object-cache-synthetic-") as temp:
        f = Fixture(Path(temp))
        controls = test_cases(f)
        mutants = actual_mutants(f)
        bench = benchmark(f)
        topology, topology_mutant = topology_controls(f)
        controls.extend(topology)
        mutants.append(topology_mutant)
        controls.append(bad_tree(f))
        print(
            json.dumps(
                {
                    "status": "PASS",
                    "model": model(),
                    "controls": controls,
                    "controls_count": len(controls),
                    "actual_source_mutants": mutants,
                    "benchmark": bench,
                    "python": sys.version.split()[0],
                    "git": f.cmd(f.root, "--version").stdout.decode().strip(),
                    "platform": sys.platform,
                    "limit": "synthetic bundle/checkout only; no live source or authority",
                },
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
