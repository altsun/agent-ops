import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/deepseek_review_pilot.py"
FIXTURES = ROOT / "tests/fixtures/reviewer-pilot"
FIXTURE_FILES = ("manifest.json", "fake-responses.json")


class PilotCLI(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.manifest = json.loads((FIXTURES / "manifest.json").read_text())
        self.fixtures = json.loads((FIXTURES / "fake-responses.json").read_text())

    def command(self, *args, ok=True, fixture=None):
        work = Path(self.scratch.name)
        manifest_path = work / "manifest.json"
        responses_path = work / "responses.json"
        manifest_path.write_text(json.dumps(self.manifest) if fixture is None else fixture)
        responses_path.write_text(json.dumps(self.fixtures))
        result = subprocess.run([sys.executable, str(SCRIPT), str(manifest_path), *(
            str(responses_path) if arg == "FAKE" else arg for arg in args
        )], cwd=work, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0 if ok else 2, result.stderr)
        if not ok:
            self.assertEqual(result.stdout, "")
            return result.stderr
        return json.loads(result.stdout)

    def run_fake(self, digest, *, ok=True):
        return self.command("--simulate", "--approval", digest, "--fake-responses", "FAKE", ok=ok)

    def test_fixtures_are_marked_synthetic_outside_payloads(self):
        metadata = json.loads((FIXTURES / "metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(set(metadata["fixtures"]), set(FIXTURE_FILES))
        for name in FIXTURE_FILES:
            with self.subTest(fixture=name):
                self.assertIs(metadata["fixtures"][name]["synthetic"], True)
                payload = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
                self.assertNotIn("synthetic", payload)
        self.assertNotIn("synthetic", self.command()["envelope"])

    def test_preview_is_default_and_deterministic(self):
        plan = self.command()
        self.assertEqual(plan, self.command())
        self.assertEqual(plan["envelope"]["skipped_dependency_only"], 1)
        self.assertEqual(len(plan["envelope"]["requests"]), 2)
        self.assertNotIn("results", plan)

    def test_explicit_fake_run_and_inert_fixture_pair(self):
        result = self.run_fake(self.command()["approval_sha256"])
        self.assertEqual(result["network_calls"], 0)
        self.assertEqual(result["estimated_charge_microusd"], 0)
        self.assertEqual(result["remaining_reservation_microusd"], 85600)
        self.assertEqual([len(r["findings"]) for r in result["results"]], [1, 0])

    def test_live_and_implicit_simulation_are_unavailable(self):
        for flags in [("--live",), ("--sim",), ("--simulate",), ("--approval", "abcd"),
                      ("--fake-responses", "FAKE")]:
            with self.subTest(flags=flags):
                self.command(*flags, ok=False)

    def test_stale_approval_for_each_changed_input(self):
        original = copy.deepcopy(self.manifest)
        digest = self.command()["approval_sha256"]
        for field, value in [("head_sha", "d" * 40), ("repo", "altsun/cv-studio"), ("pr", 900004),
                             ("requirement", "Different expected behavior"),
                             ("verification", "Changed evidence")]:
            with self.subTest(field=field):
                self.manifest = copy.deepcopy(original)
                self.manifest["cases"][0][field] = value
                self.assertIn("approval digest", self.run_fake(digest, ok=False))
        self.manifest = copy.deepcopy(original)
        self.manifest["cases"][0]["changes"][0]["diff"] += "\n"
        self.assertIn("approval digest", self.run_fake(digest, ok=False))
        self.manifest = copy.deepcopy(original)
        self.manifest["budget_microusd"] -= 1
        self.assertIn("approval digest", self.run_fake(digest, ok=False))

    def test_reject_private_open_unlisted_or_invalid_sha(self):
        original = copy.deepcopy(self.manifest)
        for field, value in [("public", False), ("closed", False), ("repo", "other/code"),
                             ("head_sha", "abc"), ("kind", "unknown")]:
            with self.subTest(field=field):
                self.manifest = copy.deepcopy(original)
                self.manifest["cases"][0][field] = value
                self.command(ok=False)

    def test_batch_reservation_blocks_before_any_result(self):
        self.manifest["budget_microusd"] = 14399
        plan = self.command()
        self.assertFalse(plan["envelope"]["fits_budget"])
        self.assertIn("reservation budget", self.run_fake(plan["approval_sha256"], ok=False))
        self.manifest["budget_microusd"] = 14400
        result = self.run_fake(self.command()["approval_sha256"])
        self.assertEqual(result["remaining_reservation_microusd"], 0)

    def test_oversized_duplicate_path_duplicate_pr_and_invalid_fields(self):
        original = copy.deepcopy(self.manifest)
        self.manifest["cases"][0]["changes"][0]["diff"] = "à" * 4000
        self.command(ok=False)
        self.manifest = copy.deepcopy(original)
        self.manifest["cases"][0]["changes"][0]["path"] = "../bad.py"
        self.command(ok=False)
        self.manifest = copy.deepcopy(original)
        self.manifest["cases"][1] = copy.deepcopy(self.manifest["cases"][0])
        self.command(ok=False)
        self.manifest = copy.deepcopy(original)
        self.manifest["cases"][0]["reviews"] = "should never be sent"
        self.command(ok=False)
        self.command(ok=False, fixture='{"version":1,"version":1}')

    def test_fake_output_must_match_identity_and_line_anchor(self):
        digest = self.command()["approval_sha256"]
        self.fixtures["responses"][0]["findings"][0]["line"] = 2
        self.assertIn("changed lines", self.run_fake(digest, ok=False))
        self.fixtures["responses"][0]["findings"][0]["line"] = 1
        self.fixtures["responses"][0]["head_sha"] = "d" * 40
        self.assertIn("response identity", self.run_fake(digest, ok=False))

    def test_skip_all_dependency_only(self):
        self.manifest["cases"] = [self.manifest["cases"][2]]
        self.fixtures = {"responses": []}
        self.manifest["budget_microusd"] = 0
        preview = self.command()
        self.assertEqual(preview["envelope"]["requests"], [])
        self.assertEqual(self.run_fake(preview["approval_sha256"])["simulated_cases"], 0)
