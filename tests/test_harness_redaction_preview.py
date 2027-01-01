"""Run the synthetic redaction entry point as part of existing local verification."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "verification/harness-redaction/check.py"


def test_harness_redaction_preview():
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(CHECK), "--schema"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == ""
    evidence = json.loads(result.stdout)
    assert evidence["bounded_worlds"] == 384
    assert evidence["FP"] == evidence["FN"] == evidence["known_canary_leaks"] == 0
    assert evidence["reason_mismatches"] == evidence["survivors"] == 0
    assert evidence["mutants_killed"] == 15
    assert evidence["schema_validation"] == "PASS"
    assert evidence["schema_negative"] == 13
    assert evidence["actual_provider_calls"] == 0
    assert evidence["harness_enforcement"] == "UNVERIFIED"
