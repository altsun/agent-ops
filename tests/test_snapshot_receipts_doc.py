"""Run the snapshot-vs-receipt docs checker offline as part of local verification."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "verification/engineering-metrics/check_snapshot_receipts_doc.py"


def test_snapshot_receipts_doc_checker_passes_with_controls():
    result = subprocess.run(
        [sys.executable, "-B", str(CHECK)],
        cwd=ROOT, capture_output=True, text=True, timeout=60, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == ""
    assert result.stdout.strip() == (
        "PASS: 3 links, 4 required sections, 2 accepted variants, 7 mutants rejected"
    )