import json
import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
MAIN = runpy.run_path(str(SCRIPTS / "probe-multi-device.py"))["main"]
CASES = runpy.run_path(str(SCRIPTS / "probe-codex-instructions.py"))["CASES"]
DISTRIBUTION = runpy.run_path(str(SCRIPTS / "probe-config-distribution.py"))
COMMIT = "a" * 40
HASH = "sha256:" + "b" * 64
PROJECT = "54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c"


def git(catalog, *args):
    return subprocess.run(
        ["git", "-C", str(catalog), *args], env=DISTRIBUTION["git_env"](), check=True,
        capture_output=True, text=True
    ).stdout.strip()


def render(catalog, commit, device_id, eol):
    return {
        "schema_version": 1,
        "evidence": "synthetic_distribution_on_local_runtime",
        "project_id": PROJECT,
        "catalog_commit": commit,
        "probe_device_id": device_id,
        "os": "Windows" if eol == "crlf" else "Linux",
        "manifest_hash": HASH,
        "config_revision": HASH,
        "renderer_version": "1",
        "skills": [{"content_hash": HASH}],
        "managed_outputs": [{"content_hash": HASH}],
        "observed": True,
    }


class MultiDeviceProbeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.plan = self.root / "plan.json"
        self.first = self.root / "a.json"
        self.second = self.root / "b.json"
        self.catalog = self.root / "catalog"
        self.catalog.mkdir()
        git(self.catalog, "init", "--quiet")
        git(self.catalog, "-c", "user.name=Probe", "-c", "user.email=probe@example.invalid",
            "-c", "commit.gpgsign=false", "-c", "core.hooksPath=" + str(self.root / "no-hooks"),
            "commit", "--allow-empty", "--message=fixture")
        self.commit = git(self.catalog, "rev-parse", "HEAD")
        distribution = dict(DISTRIBUTION)
        distribution["make_report"] = render
        def load_probe(path):
            if Path(path).name == "probe-config-distribution.py":
                return distribution
            return {"CASES": CASES}

        runner = patch.dict(MAIN.__globals__, {"runpy": Mock(run_path=load_probe)})
        runner.start()
        self.addCleanup(runner.stop)

    def prepare(self, commit):
        return MAIN(["prepare", "--catalog", str(self.catalog), "--commit", commit,
                     "--plan", str(self.plan)])

    def collect(self, slot, output, *flags):
        return MAIN(["collect", "--catalog", str(self.catalog), "--plan", str(self.plan),
                     "--slot", slot, "--output", str(output), *flags])

    def compare(self, first, second):
        return MAIN(["compare", "--plan", str(self.plan), str(first), str(second)])

    def test_local_commit_required_and_plan_preserved(self):
        self.assertEqual(self.prepare(COMMIT), 1)
        self.assertEqual(self.prepare(self.commit[:7]), 1)
        self.assertFalse(self.plan.exists())
        self.assertEqual(self.prepare(self.commit), 0)
        original = self.plan.read_bytes()
        self.assertEqual(self.prepare(self.commit), 1)
        self.assertEqual(self.plan.read_bytes(), original)

    def test_two_slots_without_native_and_tampered_reports(self):
        self.assertEqual(self.prepare(self.commit), 0)
        with patch.dict(MAIN.__globals__, {"collect_native": Mock()}) as namespace:
            self.assertEqual(self.collect("a", self.first), 0)
            self.assertEqual(self.collect("b", self.second), 0)
            namespace["collect_native"].assert_not_called()
        self.assertEqual(self.compare(self.second, self.first), 0)
        self.assertEqual(self.compare(self.first, self.first), 1)
        report = json.loads(self.second.read_bytes())
        first_id = json.loads(self.first.read_bytes())["distribution"]["probe_device_id"]
        self.assertIsNone(report["instructions"])
        for key, value in (
            ("probe_device_id", first_id),
            ("catalog_commit", COMMIT),
            ("config_revision", "sha256:" + "c" * 64),
        ):
            with self.subTest(key=key):
                tampered = {**report, "distribution": {**report["distribution"], key: value}}
                self.second.write_text(json.dumps(tampered), encoding="utf-8")
                self.assertEqual(self.compare(self.first, self.second), 1)

    def test_native_requires_explicit_confirmation_and_checks_cases(self):
        self.assertEqual(self.prepare(self.commit), 0)
        binary = self.root / "codex.exe"
        binary.touch()
        with self.assertRaises(SystemExit) as error:
            self.collect("a", self.first, "--codex", str(binary))
        self.assertEqual(error.exception.code, 2)
        self.assertFalse(self.first.exists())
        self.assertEqual(self.collect("b", self.second), 0)
        other = json.loads(self.second.read_bytes())["distribution"]
        device_id = json.loads(self.plan.read_bytes())["devices"]["a"]
        report = {
            "schema_version": 1,
            "evidence": "native_cli_with_synthetic_provider",
            "probe_device_id": device_id,
            "os": other["os"],
            "version": "codex-cli 1.2.3",
            "external_egress_isolation": "operator_confirmed_not_verified_by_script",
            "observed": True,
            "cases": {
                name: {"expected": case[-1], "observed_orders": [case[-1]], "exit_code": 0,
                       "unexpected_http_count": 0, "observed": True}
                for name, case in CASES.items()
            },
        }
        native = Mock(return_value=report)
        with patch.dict(MAIN.__globals__, {"collect_native": native}):
            self.assertEqual(
                self.collect("a", self.first, "--codex", str(binary), "--offline-confirmed"), 0
            )
        native.assert_called_once_with(binary.resolve(), device_id)
        self.assertEqual(self.compare(self.first, self.second), 0)
        report["cases"]["root_base"]["observed_orders"] = []
        bundle = json.loads(self.first.read_bytes())
        bundle["instructions"] = report
        self.first.write_text(json.dumps(bundle), encoding="utf-8")
        self.assertEqual(self.compare(self.first, self.second), 1)
