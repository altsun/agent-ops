"""Ordinary regression wrapper for the disconnected contributor intent proof."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT / "verification/contributors-intent-bridge"


def test_contributors_intent_bridge():
    evidence = json.loads((PROOF / "evidence.json").read_bytes())
    for opts in ([], ["-O"]):
        result = subprocess.run([sys.executable, "-I", "-B", *opts, str(PROOF / "check.py")],
                                cwd=ROOT, capture_output=True, text=True, timeout=30, check=False)
        assert result.returncode == 0, result.stdout + result.stderr
        assert not result.stderr
        got = json.loads(result.stdout)
        assert got.pop("elapsed_seconds") >= 0
        assert got.pop("source_sha256") == evidence["bridge_sha256"]
        assert got.pop("writer_authority") is False
        assert got.pop("actual_provider_calls") is False
        assert got == evidence["result"]
