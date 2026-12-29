"""Bounded independent oracle and actual isolated Git/CLI evidence for P2 preview."""

import hashlib
import itertools
import json
import os
import runpy
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PREVIEW = ROOT / "scripts" / "preview-repository-size-budget.py"
P0 = ROOT / "scripts" / "report-repository-size.py"
ID = 887654
DAY = "2026-12-29"
CONFIG = {
    "schema_version": 1,
    "overrides": [
        {
            "repository_id": ID,
            "reason": "Synthetic limits",
            "approved_by": "Synthetic declaration",
            "expires_on": "2026-12-30",
            "limits": {
                "blob_warning_bytes": 4,
                "blob_proposed_hold_bytes": 8,
                "pr_warning_bytes": 7,
                "pr_proposed_hold_bytes": 12,
            },
        }
    ],
    "exceptions": [],
}
LEVELS = ("WITHIN_THRESHOLD", "WARNING", "PROPOSED_HOLD")
EXCEPTIONS = ("NONE", "EXPIRED", "CEILING_EXCEEDED", "DECLARED_APPLICABLE")


def require(ok, label):
    if not ok:
        raise RuntimeError(label)


def oracle_signal(severities):
    # Independently specified existential contract: at least one known raw
    # hold dominates all warnings; absent a hold, any warning requires review.
    present = set(severities)
    if "PROPOSED_HOLD" in present:
        return "PROPOSED_HOLD"
    if "WARNING" in present:
        return "MANUAL_REVIEW"
    return "NO_THRESHOLD_SIGNAL" if "WITHIN_THRESHOLD" in present else "UNVERIFIED"


def receipt(first, second, repo, ex, scope):
    values = {"WITHIN_THRESHOLD": 0, "WARNING": 4, "PROPOSED_HOLD": 8, "UNVERIFIED": None}
    rows = {
        name: {"value": values[status], "unit": unit, "status": status, "exception": exception}
        for name, status, unit, exception in (
            ("new_blob", first, "bytes", ex),
            ("pr_new_blobs", second, "bytes", "NONE"),
            ("repository_size", repo, "kb", "NONE"),
        )
    }
    rows.update(
        {
            name: {
                "value": None,
                "unit": "kb",
                "status": "UNVERIFIED",
                "reason": "P1_COMPARABLE_HISTORY_NOT_IMPLEMENTED",
            }
            for name in ("growth_7d", "growth_30d")
        }
    )
    return {
        "schema_version": 1,
        "mode": "WARNING_ONLY",
        "blocking_authority": False,
        "status": "LOCAL_BLOBS_REPORTED" if scope else "UNVERIFIED_SCOPE",
        "archive_state": "false" if scope else "unknown",
        "metrics": rows,
        "override": "DECLARED_ACTIVE",
        "reported_repository_size_source": None
        if repo == "UNVERIFIED"
        else "CALLER_DECLARED_GITHUB_KB",
        "limits": {
            "repository_warning_kb": 500000,
            "repository_proposed_hold_kb": 5000000,
            "blob_warning_bytes": 4,
            "blob_proposed_hold_bytes": 8,
            "pr_warning_bytes": 7,
            "pr_proposed_hold_bytes": 12,
            "growth_7d_review_kb": 25000,
            "growth_30d_review_kb": 100000,
        },
    }


def expected(result, a, b, c, exception, scope):
    return (
        result["gate_status"] == "UNVERIFIED"
        and result["manual_review_required"] is True
        and all(
            result[k] is False
            for k in (
                "blocking_authority",
                "merge_authority",
                "exception_authority_verified",
                "live_inventory_verified",
                "growth_verified",
            )
        )
        and result["local_blob_preview"] == (oracle_signal((a, b)) if scope else "UNVERIFIED")
        and result["threshold_signal"] == oracle_signal((a, b, c))
        and result["metrics"]["new_blob"]["status"] == a
        and result["metrics"]["new_blob"]["exception"] == exception
        and result["metrics"]["growth_7d"]["status"] == "UNVERIFIED"
        and result["metrics"]["growth_30d"]["status"] == "UNVERIFIED"
    )


def model(projection):
    outcomes = set()
    count = 0
    for a, b, c, ex, scope in itertools.product(
        LEVELS, LEVELS, (*LEVELS, "UNVERIFIED"), EXCEPTIONS, (False, True)
    ):
        out = projection(receipt(a, b, c, ex, scope), 0 if scope else 2)
        require(expected(out, a, b, c, ex, scope), "bounded oracle")
        count += 1
        outcomes.add((out["local_blob_preview"], out["threshold_signal"]))
    require(
        {pair[0] for pair in outcomes}
        == {"NO_THRESHOLD_SIGNAL", "MANUAL_REVIEW", "PROPOSED_HOLD", "UNVERIFIED"},
        "nonvacuity",
    )
    return count, len(outcomes)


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
                "GIT_ALLOW_PROTOCOL": "file",
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_AUTHOR_NAME": "Synthetic Fixture",
                "GIT_AUTHOR_EMAIL": "test@example.invalid",
                "GIT_COMMITTER_NAME": "Synthetic Fixture",
                "GIT_COMMITTER_EMAIL": "test@example.invalid",
                "GIT_AUTHOR_DATE": "2026-12-01T00:00:00Z",
                "GIT_COMMITTER_DATE": "2026-12-01T00:00:00Z",
            }
        )
        self.git("init", "-b", "main")
        common = self.blob(b"base")
        eight = self.blob(b"12345678")
        five = self.blob(b"abcde")
        four = self.blob(b"wxyz")
        self.base = self.commit({"base": common})
        one = self.commit({"x": eight, "duplicate": eight}, self.base)
        self.head = self.commit({"only-five": five}, one)
        self.warning = self.commit({"only-four": four}, self.base)
        self.total = self.commit({"eight": eight, "four": four}, self.base)
        self.git("update-ref", "refs/heads/main", self.head)

    def git(self, *args, data=None):
        p = subprocess.run(
            ["git", "-C", str(self.repo), *args],
            input=data,
            env=self.env,
            capture_output=True,
            timeout=60,
            check=False,
        )
        require(p.returncode == 0, "synthetic Git " + args[0])
        return p.stdout

    def blob(self, literal):
        oid = hashlib.sha1(
            f"blob {len(literal)}\0".encode() + literal, usedforsecurity=False
        ).hexdigest()
        require(
            self.git("hash-object", "-w", "--stdin", data=literal).decode().strip() == oid,
            "blob identity",
        )
        return oid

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
        return self.git("commit-tree", tree, *args, "-m", "synthetic fixture").decode().strip()

    def run(self, head, config=CONFIG, *, archive="false", size=None, extra=(), program=PREVIEW):
        path = self.root / "config.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        before = path.read_bytes()
        snapshot = {
            p.relative_to(self.repo): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in self.repo.rglob("*")
            if p.is_file()
        }
        cmd = [sys.executable, "-I", "-B"]
        if sys.flags.optimize:
            cmd.append("-O")
        cmd += [
            str(program),
            "--",
            "--repo",
            str(self.repo),
            "--base",
            self.base,
            "--head",
            head,
            "--repository-id",
            str(ID),
            "--archived",
            archive,
            "--as-of",
            DAY,
            "--config",
            str(path),
        ]
        if size is not None:
            cmd += ["--github-reported-size-kb", str(size)]
        p = subprocess.run([*cmd, *extra], capture_output=True, timeout=60, check=False)
        require(not p.stderr, "unexpected stderr")
        out = json.loads(p.stdout)
        require(
            all(
                out[k] is False
                for k in (
                    "blocking_authority",
                    "merge_authority",
                    "exception_authority_verified",
                    "live_inventory_verified",
                    "growth_verified",
                )
            ),
            "no authority",
        )
        require(
            str(self.repo) not in p.stdout.decode()
            and str(ID) not in p.stdout.decode()
            and self.base not in p.stdout.decode()
            and head not in p.stdout.decode()
            and "Synthetic declaration" not in p.stdout.decode(),
            "aggregate-only result",
        )
        require(path.read_bytes() == before, "config unchanged")
        require(
            snapshot
            == {
                q.relative_to(self.repo): hashlib.sha256(q.read_bytes()).hexdigest()
                for q in self.repo.rglob("*")
                if q.is_file()
            },
            "repository unchanged",
        )
        return p.returncode, out


def main():
    started = time.perf_counter()
    namespace = runpy.run_path(str(PREVIEW))
    worlds, witnesses = model(namespace["projection"])
    controls = []
    with tempfile.TemporaryDirectory(prefix="synthetic-p2-preview-") as tmp:
        f = Fixture(Path(tmp))

        def check(label, condition):
            require(condition, label)
            controls.append(label)

        code, out = f.run(f.head)
        check(
            "intermediate deleted, duplicate OID counted once, holds preserved",
            code == 0
            and out["metrics"]["new_blob"]["value"] == 8
            and out["metrics"]["pr_new_blobs"]["value"] == 13
            and out["local_blob_preview"] == "PROPOSED_HOLD"
            and out["override"] == "DECLARED_ACTIVE"
            and out["limits"]["pr_proposed_hold_bytes"] == 12,
        )
        code, out = f.run(f.total)
        check(
            "exact aggregate ceiling",
            code == 0
            and out["metrics"]["pr_new_blobs"]["value"] == 12
            and out["metrics"]["pr_new_blobs"]["status"] == "PROPOSED_HOLD",
        )
        code, out = f.run(f.warning)
        check("exact blob warning", code == 0 and out["local_blob_preview"] == "MANUAL_REVIEW")
        code, out = f.run(f.base)
        check(
            "empty delta local-only; unknown global",
            code == 0
            and out["local_blob_preview"] == "NO_THRESHOLD_SIGNAL"
            and out["gate_status"] == "UNVERIFIED"
            and out["manual_review_required"] is True,
        )
        code, out = f.run(f.base, size=5000000)
        check(
            "decimal KB caller-declared advisory hold independent of local bytes",
            code == 0
            and out["threshold_signal"] == "PROPOSED_HOLD"
            and out["local_blob_preview"] == "NO_THRESHOLD_SIGNAL"
            and out["metrics"]["repository_size"]["evidence"] == "CALLER_DECLARED_GITHUB_KB",
        )
        exception = {
            "repository_id": ID,
            "metric": "new_blob",
            "ceiling": 8,
            "reason": "Synthetic exception",
            "approved_by": "Synthetic declaration",
            "expires_on": "2026-12-30",
            "base": f.base,
            "head": f.head,
        }
        for label, edits, status in (
            ("exact declared exception is not waiver", {}, "DECLARED_APPLICABLE"),
            ("exclusive expiry", {"expires_on": DAY}, "EXPIRED"),
            ("above ceiling", {"ceiling": 7}, "CEILING_EXCEEDED"),
            ("wrong head", {"head": f.warning}, "NONE"),
            ("wrong repository", {"repository_id": ID + 1}, "NONE"),
        ):
            code, out = f.run(f.head, CONFIG | {"exceptions": [exception | edits]})
            check(
                label,
                code == 0
                and out["metrics"]["new_blob"]["exception"] == status
                and out["metrics"]["new_blob"]["status"] == "PROPOSED_HOLD"
                and out["threshold_signal"] == "PROPOSED_HOLD"
                and out["gate_status"] == "UNVERIFIED",
            )
        growth = {k: v for k, v in exception.items() if k not in {"base", "head"}}
        code, out = f.run(f.base, CONFIG | {"exceptions": [growth | {"metric": "growth_7d"}]})
        check(
            "unknown growth cannot be waived",
            code == 0
            and out["metrics"]["growth_7d"]["exception"] == "NONE"
            and out["metrics"]["growth_7d"]["value"] is None,
        )
        code, out = f.run(
            f.head, CONFIG | {"overrides": [CONFIG["overrides"][0] | {"expires_on": DAY}]}
        )
        check(
            "expired override uses actual defaults",
            code == 0
            and out["override"] == "EXPIRED_DEFAULT_USED"
            and out["limits"]["blob_warning_bytes"] == 10485760
            and out["local_blob_preview"] == "NO_THRESHOLD_SIGNAL",
        )
        code, out = f.run(f.head, archive="unknown")
        check(
            "unknown archive means unknown local scope",
            code == 2
            and out["local_blob_preview"] == "UNVERIFIED"
            and out["gate_status"] == "UNVERIFIED",
        )
        code, out = f.run(f.head, archive="true")
        check(
            "declared archive not evaluated",
            code == 0 and out["gate_status"] == "ARCHIVED_NOT_EVALUATED" and out["metrics"] == {},
        )
        code, out = f.run("f" * 40)
        check("missing commit stable unknown", code == 2 and out["reason"] == "P0_UNVERIFIED")
        code, out = f.run(f.head, CONFIG | {"overrides": CONFIG["overrides"] * 2})
        check(
            "ambiguous duplicate override fails closed",
            code == 2 and out["reason"] == "P0_UNVERIFIED",
        )
        code, out = f.run(f.head, extra=("--unknown-flag",))
        check(
            "invalid reporter command sanitizes stderr",
            code == 2 and out["reason"] == "LOCAL_REPORT_UNAVAILABLE",
        )

        # Wrapper argument failures also stay machine-readable and do not
        # disclose caller-supplied paths in argparse diagnostics.
        bad_args = subprocess.run(
            [sys.executable, "-I", "-B", str(PREVIEW), "synthetic/private/path"],
            capture_output=True,
            timeout=20,
            check=False,
        )
        check(
            "missing wrapper delimiter sanitized",
            bad_args.returncode == 2
            and not bad_args.stderr
            and b"synthetic/private/path" not in bad_args.stdout
            and json.loads(bad_args.stdout)["reason"] == "INVALID_PREVIEW_ARGUMENTS",
        )

        # Actual projection rejects protocol drift and malformed receipt, not
        # accepting arbitrary asserted authority or new verified growth.
        bad = receipt("WARNING", "PROPOSED_HOLD", "UNVERIFIED", "NONE", True)
        for label, row in (
            ("malformed authority", bad | {"blocking_authority": True}),
            ("status disagreement", bad | {"archive_state": "unknown"}),
            (
                "growth protocol drift",
                bad
                | {
                    "metrics": bad["metrics"]
                    | {
                        "growth_7d": {
                            "value": 1,
                            "unit": "kb",
                            "status": "WARNING",
                            "reason": "unexpected",
                        }
                    }
                },
            ),
        ):
            try:
                namespace["projection"](row, 0)
            except namespace["InvalidReceipt"]:
                controls.append(label)
            else:
                raise RuntimeError(label)

        # Target actual source, not mock a reimplementation. Mutants must
        # change the designated witness result; crashes are not kills.
        source = PREVIEW.read_text(encoding="utf-8")
        mutations = [
            (
                "severity dominance",
                "rank = max(",
                "rank = min(",
                receipt("PROPOSED_HOLD", "WARNING", "UNVERIFIED", "NONE", True),
                0,
            ),
            (
                "declared exception waiver",
                'LEVELS[projected[name]["status"]]',
                '(0 if projected[name]["exception"] == "DECLARED_APPLICABLE" '
                'else LEVELS[projected[name]["status"]])',
                receipt(
                    "PROPOSED_HOLD", "WITHIN_THRESHOLD", "UNVERIFIED", "DECLARED_APPLICABLE", True
                ),
                0,
            ),
            (
                "scope uncertainty ignored",
                'if status == "UNVERIFIED_SCOPE"',
                "if False",
                receipt("WARNING", "WARNING", "UNVERIFIED", "NONE", False),
                2,
            ),
            (
                "unknown promoted to gate",
                '"gate_status": "UNVERIFIED"',
                '"gate_status": "PASS"',
                receipt("WITHIN_THRESHOLD", "WITHIN_THRESHOLD", "UNVERIFIED", "NONE", True),
                0,
            ),
            (
                "authority escalation",
                '"merge_authority": False',
                '"merge_authority": True',
                receipt("WITHIN_THRESHOLD", "WITHIN_THRESHOLD", "UNVERIFIED", "NONE", True),
                0,
            ),
        ]
        killed = []
        for label, old, new, witness, code in mutations:
            require(source.count(old) == 1, "mutant occurrence " + label)
            mutant = {"__name__": "synthetic_mutant", "__file__": str(PREVIEW)}
            exec(compile(source.replace(old, new, 1), "<synthetic-mutant>", "exec"), mutant)
            rows = witness["metrics"]
            world = (
                rows["new_blob"]["status"],
                rows["pr_new_blobs"]["status"],
                rows["repository_size"]["status"],
                rows["new_blob"]["exception"],
                code == 0,
            )
            require(expected(namespace["projection"](witness, code), *world), "control " + label)
            actual = mutant["projection"](witness, code)
            require(not expected(actual, *world), "surviving mutant " + label)
            killed.append(label)

    print(
        json.dumps(
            {
                "status": "SYNTHETIC_PREVIEW_VERIFIED",
                "scope": "BOUNDED_MODEL_AND_NATIVE_SYNTHETIC_CLI_ONLY",
                "worlds": worlds,
                "distinct_signal_pairs": witnesses,
                "false_positives": 0,
                "false_negatives": 0,
                "controls": controls,
                "mutants_killed": killed,
                "python": sys.version.split()[0],
                "optimized": bool(sys.flags.optimize),
                "elapsed_seconds": round(time.perf_counter() - started, 3),
                "preview_sha256": hashlib.sha256(PREVIEW.read_bytes()).hexdigest(),
                "p0_sha256": hashlib.sha256(P0.read_bytes()).hexdigest(),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
