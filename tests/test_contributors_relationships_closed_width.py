"""Ordinary regression wrapper for the fixed synthetic capacity proof."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT / "verification/contributors-relationships-closed-width"


def test_relationships_closed_width():
    evidence = json.loads((PROOF / "evidence.json").read_bytes())
    for opts in ([], ["-O"]):
        result = subprocess.run(
            [sys.executable, "-I", "-B", *opts, str(PROOF / "check.py")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert not result.stderr
        got = json.loads(result.stdout)
        assert got.pop("elapsed_seconds") >= 0
        # Historical 50-row receipt is preserved. The new REL-only terminal
        # witness changes the exact source hash, not the old bounded outcomes.
        assert got.pop("source_sha256") == (
            "373c8089edccf328f0a00bb0037635fcfca59d629c1b5f4da92007c95b2a80c9"
        )
        assert got == evidence["result"]
