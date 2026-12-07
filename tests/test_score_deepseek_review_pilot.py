import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCORE = ROOT / "scripts/score_deepseek_review_pilot.py"
SHA = "a" * 40


def synthetic_case(pr, findings=()):
    baseline = {"status": "complete", "head_sha": SHA, "paths": ["code.py"]}
    return {
        "repo": "altsun/agent-ops",
        "pr": pr,
        "head_sha": SHA,
        "codex": dict(baseline),
        "coderabbit": dict(baseline),
        "deepseek": {"status": "complete", "head_sha": SHA, "findings": list(findings)},
    }


def finding(verdict, path="code.py", key="synthetic"):
    return {
        "key": key, "path": path, "verdict": verdict,
        "evidence": None if verdict == "unjudged" else "Synthetic test evidence",
    }


class ReviewScoreCLI(unittest.TestCase):
    def score(self, rows, *, valid=True):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "synthetic-ledger.json"
            ledger.write_text(json.dumps({"version": 1, "cases": rows}), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCORE), str(ledger)], cwd=tmp,
                text=True, capture_output=True, timeout=10,
            )
        self.assertEqual(result.returncode, 0 if valid else 2, result.stderr)
        if valid:
            self.assertEqual(result.stderr, "")
            self.assertNotIn("Synthetic test evidence", result.stdout)
            return json.loads(result.stdout)
        self.assertEqual(result.stdout, "")
        return result.stderr

    def test_keep_manual_only_when_impact_occurs_on_distinct_prs(self):
        rows = [synthetic_case(i) for i in range(1, 6)]
        rows[0]["deepseek"]["findings"] = [finding("new"), finding("new", key="other")]
        self.assertEqual(self.score(rows)["recommendation"], "keep-two")
        rows[1]["deepseek"]["findings"] = [finding("new")]
        self.assertEqual(self.score(rows)["recommendation"], "keep-manual")

    def test_stale_baseline_and_unjudged_findings_do_not_count(self):
        rows = [synthetic_case(1, [finding("new")]), synthetic_case(2, [finding("unjudged")])]
        rows[0]["codex"]["head_sha"] = "b" * 40
        result = self.score(rows)
        self.assertEqual(result["recommendation"], "inconclusive")
        self.assertEqual(result["incremental_prs"], 0)
        self.assertEqual(result["excluded_prs_by_reason"],
                         {"baseline-not-at-head": 1, "unjudged-findings": 1})

    def test_outside_common_coverage_not_counted_as_miss(self):
        row = synthetic_case(1, [finding("new", "lockfile.json")])
        row["codex"]["paths"] = ["code.py", "lockfile.json"]
        result = self.score([row])
        self.assertEqual(result["scored_prs"], 1)
        self.assertEqual(result["incremental_findings"], 0)
        self.assertEqual(result["new_outside_baseline_coverage"], 1)

    def test_incomplete_provider_result_is_distinct_from_valid_empty(self):
        for status in ("failed", "invalid", "truncated"):
            with self.subTest(status=status):
                row = synthetic_case(2)
                row["deepseek"].update(status=status, findings=None)
                result = self.score([synthetic_case(1), row])
                self.assertEqual(result["scored_prs"], 1)
                self.assertEqual(result["excluded_prs_by_reason"], {"deepseek-inconclusive": 1})
                row["deepseek"]["findings"] = []
                self.score([row], valid=False)

    def test_complete_requires_explicit_findings_and_valid_evidence(self):
        row = synthetic_case(1)
        row["deepseek"]["findings"] = None
        self.score([row], valid=False)
        row["deepseek"]["findings"] = [{**finding("new"), "evidence": " "}]
        self.score([row], valid=False)

    def test_duplicate_prs_and_finding_keys_refused(self):
        self.score([synthetic_case(1), synthetic_case(1)], valid=False)
        self.score([synthetic_case(1, [finding("new"), finding("known")])], valid=False)
