"""Rerunnable bounded and native synthetic Git-object budget evidence."""

import hashlib
import itertools
import json
import os
import runpy
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPORT = Path(__file__).resolve().parents[2] / "scripts" / "report-repository-size.py"
MIB = 1048576
AS_OF = "2026-12-29"
REPO_ID = 123456


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


class Fixture:
    def __init__(self, root):
        self.root = root
        self.repo = root / "repo"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(
            {
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_ATTR_NOSYSTEM": "1",
                "GIT_ALLOW_PROTOCOL": "file",
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_AUTHOR_NAME": "Synthetic Fixture",
                "GIT_AUTHOR_EMAIL": "synthetic@example.invalid",
                "GIT_COMMITTER_NAME": "Synthetic Fixture",
                "GIT_COMMITTER_EMAIL": "synthetic@example.invalid",
                "GIT_AUTHOR_DATE": "2026-12-01T00:00:00Z",
                "GIT_COMMITTER_DATE": "2026-12-01T00:00:00Z",
                "LC_ALL": "C",
            }
        )
        self.git("init", "-b", "main")
        self.common = self.blob(b"common")
        self.historic = self.blob(b"previously removed")
        ancestor = self.commit({"common": self.common, "historic": self.historic})
        self.base = self.commit({"common": self.common}, ancestor)
        self.ten = self.blob(b"A" * (10 * MIB))
        self.pointer_data = (
            b"version https://git-lfs.github.com/spec/v1\n"
            b"oid sha256:" + b"f" * 64 + b"\nsize 999999999\n"
        )
        self.pointer = self.blob(self.pointer_data)
        intermediate = self.commit(
            {"common": self.common, "x": self.ten, "y": self.ten, "pointer": self.pointer},
            self.base,
        )
        self.deleted = self.commit(
            {"renamed": self.common, "resurrected": self.historic}, intermediate
        )
        self.twentyfive = self.blob(b"B" * (25 * MIB))
        self.pr_boundary = self.commit({"common": self.common, "new": self.twentyfive}, self.base)
        self.merge = self.commit(
            {"renamed": self.common, "new": self.twentyfive}, self.deleted, self.pr_boundary
        )
        self.fifty = self.blob(b"C" * (50 * MIB))
        self.fiftyplus = self.blob(b"D" * (50 * MIB + 1))
        self.other_fifty = self.blob(b"E" * (50 * MIB))
        self.exact_total = self.commit({"a": self.fifty, "b": self.other_fifty}, self.base)
        self.hold_boundary = self.commit({"common": self.common, "a": self.fifty}, self.base)
        self.hold = self.commit({"a": self.fifty, "b": self.fiftyplus}, self.base)
        self.git("update-ref", "refs/heads/main", self.merge)

    def git(self, *args, data=None, cwd=None):
        p = subprocess.run(
            ["git", "-C", str(cwd or self.repo), *args],
            input=data,
            env=self.env,
            capture_output=True,
            timeout=120,
            check=False,
        )
        require(p.returncode == 0, "fixture git " + args[0])
        return p.stdout

    def blob(self, data):
        # Independent Git blob identity oracle over literal fixture bytes.
        expected = hashlib.sha1(
            f"blob {len(data)}\0".encode() + data, usedforsecurity=False
        ).hexdigest()
        actual = self.git("hash-object", "-w", "--stdin", data=data).decode().strip()
        require(actual == expected, "fixture blob identity")
        return actual

    def commit(self, entries, *parents):
        tree = (
            self.git(
                "mktree",
                "-z",
                data=b"".join(
                    f"100644 blob {oid}\t{name}\0".encode() for name, oid in entries.items()
                ),
            )
            .decode()
            .strip()
        )
        args = [v for parent in parents for v in ("-p", parent)]
        return self.git("commit-tree", tree, *args, "-m", f"fixture {tree}").decode().strip()

    def run(self, head, *, base=None, repo=None, extra=(), program=REPORT, optimized=False):
        cmd = [sys.executable, "-I", "-B"]
        if optimized:
            cmd.append("-O")
        cmd += [
            str(program),
            "--repo",
            str(repo or self.repo),
            "--base",
            base or self.base,
            "--head",
            head,
            "--repository-id",
            str(REPO_ID),
            "--archived",
            "false",
            "--as-of",
            AS_OF,
            *extra,
        ]
        p = subprocess.run(cmd, capture_output=True, timeout=120, check=False, env=self.env)
        try:
            result = json.loads(p.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError("expected JSON report") from exc
        require(result["blocking_authority"] is False, "overclaimed authority")
        return p.returncode, result

    def config(self, value):
        p = self.root / "budget.json"
        p.write_text(json.dumps(value), encoding="utf-8")
        return ("--config", str(p))


def blobs(result, count, total, maximum, pointer=0):
    return (
        result.get("unique_new_blobs") == count
        and result.get("lfs_canonical_pointer_blobs") == pointer
        and result["metrics"]["pr_new_blobs"]["value"] == total
        and result["metrics"]["new_blob"]["value"] == maximum
        and result.get("lfs_external_content_verified") is False
    )


def controls(f):
    names = []

    def positive(name, head, count, total, maximum, pointer=0, **kwargs):
        rc, r = f.run(head, **kwargs)
        require(
            rc == 0
            and r["status"] == "LOCAL_BLOBS_REPORTED"
            and blobs(r, count, total, maximum, pointer),
            name,
        )
        names.append(name)
        return r

    def negative(name, reason, head, **kwargs):
        rc, r = f.run(head, **kwargs)
        require(rc == 2 and r["status"] == "UNVERIFIED" and r["reason"] == reason, name + str(r))
        names.append(name)

    r = positive("no_new_blobs", f.base, 0, 0, 0)
    require(
        r["metrics"]["repository_size"]["status"] == "UNVERIFIED"
        and r["metrics"]["growth_7d"]["status"] == "UNVERIFIED",
        "missing remote data overclaim",
    )
    pointer_size = len(f.pointer_data)
    r = positive(
        "deleted_intermediate_dedup_rename_lfs", f.deleted, 2, 10 * MIB + pointer_size, 10 * MIB, 1
    )
    require(r["metrics"]["new_blob"]["status"] == "WARNING", "exact blob warning")
    r = positive("merge_history", f.merge, 3, 35 * MIB + pointer_size, 25 * MIB, 1)
    require(r["metrics"]["pr_new_blobs"]["status"] == "WARNING", "merge total")
    r = positive("exact_pr_warning", f.pr_boundary, 1, 25 * MIB, 25 * MIB)
    require(r["metrics"]["pr_new_blobs"]["status"] == "WARNING", "exact PR warning")
    r = positive("exact_blob_proposed_hold", f.hold_boundary, 1, 50 * MIB, 50 * MIB)
    require(r["metrics"]["new_blob"]["status"] == "PROPOSED_HOLD", "exact blob hold")
    r = positive("exact_pr_proposed_hold", f.exact_total, 2, 100 * MIB, 50 * MIB)
    require(r["metrics"]["pr_new_blobs"]["status"] == "PROPOSED_HOLD", "exact PR hold")
    r = positive("above_pr_proposed_hold", f.hold, 2, 100 * MIB + 1, 50 * MIB + 1)
    require(r["metrics"]["pr_new_blobs"]["status"] == "PROPOSED_HOLD", "PR hold")
    r = positive(
        "repository_decimal_warning", f.base, 0, 0, 0, extra=("--github-reported-size-kb", "500000")
    )
    require(r["metrics"]["repository_size"]["status"] == "WARNING", "repo decimal boundary")
    r = positive(
        "repository_decimal_hold", f.base, 0, 0, 0, extra=("--github-reported-size-kb", "5000000")
    )
    require(r["metrics"]["repository_size"]["status"] == "PROPOSED_HOLD", "repo decimal hold")
    positive(
        "optimized_report_same", f.deleted, 2, 10 * MIB + pointer_size, 10 * MIB, 1, optimized=True
    )
    rc, r = f.run(f.base, extra=("--archived", "true"))
    require(rc == 0 and r["status"] == "ARCHIVED_NOT_EVALUATED" and r["metrics"] == {}, "archived")
    names.append("archived_not_evaluated")
    rc, r = f.run(f.base, extra=("--archived", "unknown"))
    require(rc == 2 and r["status"] == "UNVERIFIED_SCOPE", "unknown_archive_scope")
    names.append("unknown_archive_scope")
    negative("missing_commit", "missing_commit", f.base, base="0" * 40)
    negative("invalid_commit", "invalid_commit_id", f.base, base="main")
    data = {"schema_version": 1, "overrides": [], "exceptions": []}
    approval = {
        "repository_id": REPO_ID,
        "reason": "synthetic fixture",
        "approved_by": "synthetic reviewer",
        "expires_on": AS_OF,
    }
    scope = {"metric": "new_blob", "base": f.base, "head": f.deleted, "ceiling": 10 * MIB}
    expired = data | {"exceptions": [approval | scope]}
    active = data | {"exceptions": [approval | scope | {"expires_on": "2026-12-30"}]}
    rc, r = f.run(f.deleted, extra=f.config(expired))
    require(rc == 0 and r["metrics"]["new_blob"]["exception"] == "EXPIRED", "expired")
    names.append("expired_exception")
    rc, r = f.run(f.deleted, extra=f.config(active))
    require(
        rc == 0
        and r["metrics"]["new_blob"]["exception"] == "DECLARED_APPLICABLE"
        and r["metrics"]["new_blob"]["status"] == "WARNING",
        "active exception",
    )
    names.append("active_exception_preserves_signal")
    rc, r = f.run(f.merge, extra=f.config(active))
    require(rc == 0 and r["metrics"]["new_blob"]["exception"] == "NONE", "wrong_scope")
    names.append("wrong_exception_head")
    rc, r = f.run(
        f.deleted,
        extra=f.config(
            data | {"exceptions": [approval | scope | {"expires_on": "2026-12-30", "ceiling": 1}]}
        ),
    )
    require(rc == 0 and r["metrics"]["new_blob"]["exception"] == "CEILING_EXCEEDED", "ceiling")
    names.append("exception_ceiling")
    rc, r = f.run(
        f.deleted,
        extra=f.config(
            data | {"overrides": [approval | {"limits": {"blob_warning_bytes": 20 * MIB}}]}
        ),
    )
    require(
        rc == 0
        and r["override"] == "EXPIRED_DEFAULT_USED"
        and r["metrics"]["new_blob"]["status"] == "WARNING",
        "expired override",
    )
    names.append("expired_override")
    rc, r = f.run(
        f.deleted,
        extra=f.config(
            data
            | {
                "overrides": [
                    approval
                    | {"expires_on": "2026-12-30", "limits": {"blob_warning_bytes": 20 * MIB}}
                ]
            }
        ),
    )
    require(
        rc == 0
        and r["override"] == "DECLARED_ACTIVE"
        and r["metrics"]["new_blob"]["status"] == "WITHIN_THRESHOLD",
        "active override",
    )
    names.append("active_override")
    negative(
        "bool_limit",
        "invalid_limits",
        f.base,
        extra=f.config(data | {"overrides": [approval | {"limits": {"blob_warning_bytes": True}}]}),
    )
    negative(
        "duplicate_scope",
        "duplicate_exception_scope",
        f.base,
        extra=f.config(data | {"exceptions": [approval | scope, approval | scope]}),
    )
    shallow = f.root / "shallow"
    f.git("clone", "--no-checkout", "--depth=1", f.repo.as_uri(), str(shallow), cwd=f.root)
    negative("shallow_history", "shallow_history", f.merge, repo=shallow)
    return names, expired


def model():
    # Literal expected boundary tables independently specified from owner units.
    m = runpy.run_path(str(REPORT))
    ranges = ((500000, 5000000), (10485760, 52428800), (26214400, 104857600))
    cases = 0
    mismatches = 0
    for warning, hold in ranges:
        values = (0, warning - 1, warning, warning + 1, hold - 1, hold, hold + 1)
        expected = (
            "WITHIN_THRESHOLD",
            "WITHIN_THRESHOLD",
            "WARNING",
            "WARNING",
            "WARNING",
            "PROPOSED_HOLD",
            "PROPOSED_HOLD",
        )
        for value, want in zip(values, expected, strict=True):
            actual = m["level"](value, warning, hold)
            cases += 1
            mismatches += actual != want
    # Abstract independent set oracle for histories: base and head reachability
    # over three literal content identities, sizes 1/2/4, all finite combinations.
    worlds = 0
    for left, right in itertools.product(range(8), repeat=2):
        base = {i for i in range(3) if left & (1 << i)}
        head = {i for i in range(3) if right & (1 << i)}
        actual = sum(1 << i for i in head - base)
        expected = right & (7 - left)
        require(actual == expected, "bounded set oracle")
        worlds += 1
    require(mismatches == 0, "threshold model differences")
    return {"boundary_worlds": cases, "set_worlds": worlds, "FP": 0, "FN": 0}


def mutants(f, expired):
    text = REPORT.read_text(encoding="utf-8")
    anchors = (
        ("no_base_subtraction", "head_oids - base_oids", "head_oids", f.deleted, "blobs"),
        ("tip_only_history", '"--objects",', '"--max-count=1", "--objects",', f.deleted, "blobs"),
        ("exclusive_warning", "if value >= warning:", "if value > warning:", f.deleted, "warning"),
        (
            "expiry_inclusive",
            "if evaluated_on >= expiry:",
            "if evaluated_on > expiry:",
            f.deleted,
            "expiry",
        ),
    )
    killed = []
    for name, old, new, head, kind in anchors:
        require(text.count(old) == 1, "mutation anchor " + name)
        program = f.root / (name + ".py")
        program.write_text(text.replace(old, new), encoding="utf-8")
        extra = f.config(expired) if kind == "expiry" else ()
        rc, r = f.run(head, extra=extra, program=program)
        require(rc == 0, "mutant unrelated failure " + name)
        if kind == "blobs":
            changed = not blobs(r, 2, 10 * MIB + len(f.pointer_data), 10 * MIB, 1)
        elif kind == "warning":
            changed = r["metrics"]["new_blob"]["status"] != "WARNING"
        else:
            changed = r["metrics"]["new_blob"]["exception"] != "EXPIRED"
        require(changed, "mutant survived " + name)
        killed.append(name)
    return killed


def main():
    with tempfile.TemporaryDirectory(prefix="repository-size-synthetic-") as tmp:
        start = time.perf_counter()
        f = Fixture(Path(tmp))
        prep = time.perf_counter() - start
        start = time.perf_counter()
        names, expired = controls(f)
        killed = mutants(f, expired)
        # Remove only a known synthetic loose blob after all other controls.
        path = (f.repo / ".git/objects" / f.ten[:2] / f.ten[2:]).resolve()
        require(path.is_relative_to(f.repo.resolve()) and path.is_file(), "missing fixture path")
        path.chmod(stat.S_IREAD | stat.S_IWRITE)
        path.unlink()
        rc, r = f.run(f.deleted)
        require(
            rc == 2
            and r["status"] == "UNVERIFIED"
            and r["reason"]
            in {
                "incomplete_or_oversized_history",
                "incomplete_history",
                "missing_or_invalid_object",
            },
            "missing object",
        )
        names.append("missing_reachable_blob")
        print(
            json.dumps(
                {
                    "status": "PASS",
                    "model": model(),
                    "controls": names,
                    "count": len(names),
                    "mutants": killed,
                    "fixture_create_seconds": round(prep, 3),
                    "validation_seconds": round(time.perf_counter() - start, 3),
                    "platform": sys.platform,
                    "python": sys.version.split()[0],
                    "git": f.git("--version").decode().strip(),
                },
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
