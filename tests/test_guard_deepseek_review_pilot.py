import importlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/guard_deepseek_review_pilot.py"
FIXTURE = ROOT / "tests/fixtures/reviewer-pilot/manifest.json"
sys.path.insert(0, str(ROOT / "scripts"))
guard = importlib.import_module("guard_deepseek_review_pilot")


def wire(content, reason="stop", **fields):
    message = {"role": "assistant", "content": content, **fields}
    return json.dumps({"choices": [{"finish_reason": reason, "message": message}]})


class GuardTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.ledger = self.root / "synthetic-ledger.db"
        self.bounds = self.root / "synthetic-token-bounds.json"
        self.fake = self.root / "synthetic-api-response.json"
        self.bounds.write_text("[12000, 12000]", encoding="utf-8")
        self.fake.write_text(json.dumps(wire('{"findings":[]}')), encoding="utf-8")
        self.manifest = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.preview = guard.prepare(self.manifest, [12000, 12000])
        self.approval = guard.digest(self.preview)

    def cmd(self, *args):
        return [sys.executable, "-B", str(SCRIPT), str(FIXTURE), str(self.bounds), *args]

    def attempt_args(self):
        return (
            "--approval", self.approval, "--ledger", str(self.ledger),
            "--index", "0", "--fake-response", str(self.fake),
        )

    def test_preview_is_default_and_live_flags_refused(self):
        run = subprocess.run(self.cmd(), capture_output=True, text=True, timeout=10, check=True)
        self.assertEqual(json.loads(run.stdout)["preview_sha256"], self.approval)
        self.assertFalse(self.ledger.exists())
        wrong = subprocess.run(
            self.cmd("--live"), capture_output=True, text=True, timeout=10, check=False,
        )
        self.assertEqual(wrong.returncode, 2)
        self.assertFalse(self.ledger.exists())

    def test_pending_claim_remains_after_restart(self):
        guard.claim(self.ledger, self.preview, self.approval, 0)
        run = subprocess.run(
            self.cmd(*self.attempt_args()), capture_output=True, text=True, timeout=10, check=False,
        )
        self.assertEqual(run.returncode, 2)
        with closing(sqlite3.connect(self.ledger)) as db:
            self.assertEqual(db.execute("SELECT status, escrow FROM attempt").fetchall(),
                             [("held", 7200)])

    def test_concurrent_processes_only_one_claims_request(self):
        args = self.cmd(*self.attempt_args())
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as first:
            with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as second:
                first.communicate(timeout=10)
                second.communicate(timeout=10)
        self.assertEqual(sorted([first.returncode, second.returncode]), [0, 2])
        with closing(sqlite3.connect(self.ledger)) as db:
            self.assertEqual(db.execute("SELECT status, escrow FROM attempt").fetchall(),
                             [("complete", 7200)])

    def test_approval_binds_request_settings_and_budget(self):
        for bound in (12001, 12002):
            other = guard.prepare(self.manifest, [bound, 12000])
            with self.assertRaisesRegex(guard.PilotError, "digest mismatch"):
                guard.claim(self.ledger, other, self.approval, 0)
        guard.claim(self.ledger, self.preview, self.approval, 0)
        other = guard.prepare({**self.manifest, "budget_microusd": 14400}, [12000, 12000])
        with self.assertRaisesRegex(guard.PilotError, "claim refused"):
            guard.claim(self.ledger, other, guard.digest(other), 1)

    def test_failed_attempt_consumes_reservation_and_blocks_budget(self):
        preview = guard.prepare({**self.manifest, "budget_microusd": 14399}, [12000, 12000])
        approval = guard.digest(preview)
        result = guard.run_fake(self.ledger, preview, approval, 0, None)
        self.assertEqual(result["response"]["status"], "failed")
        with self.assertRaisesRegex(guard.PilotError, "claim refused"):
            guard.claim(self.ledger, preview, approval, 0)
        with self.assertRaisesRegex(guard.PilotError, "claim refused"):
            guard.claim(self.ledger, preview, approval, 1)

    def test_parser_never_confuses_empty_text_with_empty_findings(self):
        case = self.preview["requests"][0]["case"]
        data = [
            (wire('{"findings":[]}'), "complete", []),
            (wire("   "), "invalid", None),
            (wire("[]"), "invalid", None),
            (wire('{"findings":[]}', "length"), "truncated", None),
            (wire('{"findings":[],"findings":[]}'), "invalid", None),
            (wire('{"findings":[]}', refusal="can't answer"), "invalid", None),
            (wire('{"findings":[]}', tool_calls=[{"id": "fake"}]), "invalid", None),
            (wire('{"findings":[{"path":"policy.py","line":2,"trigger":"a","impact":"b"}]}'),
             "invalid", None),
            (None, "failed", None),
        ]
        for raw, status, findings in data:
            with self.subTest(status=status, raw=raw):
                self.assertEqual(guard.classify(raw, case), {
                    "status": status, "head_sha": case["head_sha"], "findings": findings,
                })
