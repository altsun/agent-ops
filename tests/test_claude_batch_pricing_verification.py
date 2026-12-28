"""Run the synthetic Claude pricing contract in ordinary non-e2e CI."""

import json
import os
import subprocess
import sys
from pathlib import Path


def test_claude_batch_pricing_verification():
    root = Path(__file__).resolve().parents[1]
    script = root / "verification/claude-batch-pricing/check.py"
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
    results = []
    for options in ([], ["-O"]):
        result = subprocess.run(
            [sys.executable, "-I", "-B", *options, str(script)],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        receipt = json.loads(result.stdout)
        assert receipt["status"] == "PASS"
        assert receipt["positive_worlds"] == 8192
        assert receipt["negative_controls"] == 29
        assert receipt["batch_controls"] == 27
        assert receipt["false_accepts"] == receipt["false_rejects_or_value_mismatches"] == 0
        assert len(receipt["modeled_mutant_detections"]) == 10
        assert all(receipt["modeled_mutant_detections"].values())
        results.append(receipt)
    assert results[0] == results[1]
