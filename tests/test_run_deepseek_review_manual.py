"""All source, PR metadata and provider responses are synthetic."""

import importlib
import json
import sqlite3
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import test_deepseek_review_benchmark as benchmark_tests

ROOT = Path(__file__).resolve().parents[1]
m = importlib.import_module("run_deepseek_review_manual")
PILOT = ROOT / "scripts/run_deepseek_review_manual.py"


def local_response(reason="stop", content='{"findings":[]}'):
    return json.dumps({
        "choices": [{"finish_reason": reason, "message": {"role": "assistant", "content": content}}]
    })


class ManualTests(unittest.TestCase):
    git = benchmark_tests.SyntheticGitTests.git
    commit = benchmark_tests.SyntheticGitTests.commit

    def setUp(self):
        benchmark_tests.SyntheticGitTests.setUp(self)
        self.selection = {
            "repo": self.row["repo"], "pr": self.row["pr"], "head_sha": self.head,
            "base_sha": self.base, "repository_private": False, "pr_state": "open",
            "kind": "behavior", "context": self.row["context"], "input_token_bound": 1000,
            "budget_microusd": 10000,
        }
        self.path = self.root / "selection.json"
        self.path.write_text(json.dumps(self.selection), encoding="utf-8")
        self.fake = self.root / "fake.json"
        self.fake.write_text(json.dumps(local_response()), encoding="utf-8")
        self.ledger = self.root / "once.sqlite3"

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(PILOT), str(self.path), str(self.repo),
             "--expected-head", self.head, *args],
            check=False, capture_output=True, text=True, timeout=15,
        )

    def test_dry_run_does_not_create_state_or_print_raw_inputs(self):
        result = self.cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertEqual(out["mode"], "manual-synthetic-only")
        self.assertEqual(out["max_attempts"], 1)
        self.assertFalse(out["publish"])
        self.assertFalse(self.ledger.exists())
        self.assertNotIn("Return the correct value", result.stdout)
        self.assertNotIn("requests", out)
        # Dirty worktree changes are not provider input.
        (self.repo / "code.py").write_text("value = 999\n", encoding="utf-8")
        self.assertEqual(result.stdout, self.cli().stdout)

    def test_wrong_digest_or_changed_head_does_not_claim(self):
        args = ["--approval", "0" * 64, "--ledger", str(self.ledger),
                "--fake-response", str(self.fake)]
        self.assertEqual(self.cli(*args).returncode, 2)
        self.assertFalse(self.ledger.exists())
        rows = dict(self.selection, head_sha="e" * 40)
        self.path.write_text(json.dumps(rows), encoding="utf-8")
        self.assertEqual(self.cli(*args).returncode, 2)
        self.assertFalse(self.ledger.exists())

    def test_concurrent_simulation_and_replay(self):
        approval = json.loads(self.cli().stdout)["approval_sha256"]
        args = ("--approval", approval, "--ledger", str(self.ledger),
                "--fake-response", str(self.fake))
        with ThreadPoolExecutor(max_workers=2) as executor:
            pair = list(executor.map(lambda _: self.cli(*args), range(2)))
        self.assertEqual(sorted(row.returncode for row in pair), [0, 2])
        receipt = json.loads(next(row.stdout for row in pair if row.returncode == 0))
        self.assertTrue(receipt["synthetic"])
        self.assertEqual(receipt["response_status"], "complete")
        self.assertEqual(receipt["finding_count"], 0)
        self.assertEqual(self.cli(*args).returncode, 2)
        with closing(sqlite3.connect(self.ledger)) as db:
            self.assertEqual(db.execute("SELECT status FROM attempt").fetchall(), [("complete",)])

    def test_non_results_cannot_look_clean_and_consume_attempt(self):
        preview = m.prepare(self.selection, self.repo, self.head)
        for index, (fixture, expected) in enumerate((
            (local_response("length"), "truncated"), (local_response(content=" "), "invalid"),
            (local_response(content='{"findings":{} }'), "invalid"), (None, "failed"),
        )):
            ledger = self.root / f"attempt-{index}.sqlite3"
            receipt = m.run_fake(preview, m.digest(preview), ledger, fixture)
            self.assertEqual(receipt["response_status"], expected)
            self.assertIsNone(receipt["finding_count"])
            with self.assertRaises(m.PilotError):
                m.run_fake(preview, m.digest(preview), ledger, local_response())

    def test_reject_non_admitted_metadata_or_budget(self):
        for amendment in (
            {"repository_private": True}, {"repository_private": 0},
            {"repo": "altsun/unlisted"}, {"pr_state": "unknown"}, {"budget_microusd": 0},
            {"kind": "dependency-only"}, {"known_findings": []},
        ):
            with self.subTest(amendment=amendment), self.assertRaises(m.PilotError):
                m.prepare(self.selection | amendment, self.repo, self.head)

    def test_formal_checker(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "verification/reviewer-manual/check.py")],
            check=False, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "PASS: 648 source combinations, 40 claim transitions, 5 mutants",
        ])
