"""Ordinary offline gate for the fixed Relationships read-only candidate."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT / "verification/contributors-relationships-reader-combined"


def test_relationships_combined_portable():
    evidence = json.loads((PROOF / "closed-width-evidence.json").read_bytes())
    assert hashlib.sha256((PROOF / "v2-evidence.json").read_bytes()).hexdigest() == evidence[
        "historical_v2_evidence_sha256"
    ]
    for opts in ([], ["-O"]):
        result = subprocess.run(
            [sys.executable, "-I", "-B", *opts, str(PROOF / "check.py"), "--ci"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert not result.stderr
        observed = json.loads(result.stdout)
        assert observed == evidence["portable_result"]
        assert observed["FP"] == observed["FN"] == 0
        assert observed["actual_provider_calls"] == 0
        assert observed["writer_authority"] is False
