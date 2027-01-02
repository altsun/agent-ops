"""Offline executable evidence entry point for the inert fallback prototype."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_provider_fallback_finite_oracle():
    result = subprocess.run(
        [sys.executable, "-B", str(ROOT / "verification/provider-fallback/check.py")],
        cwd=ROOT, capture_output=True, text=True, timeout=180, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "'worlds': 256" in result.stdout
    assert "'admits': 112" in result.stdout
    assert "'FP': 0, 'FN': 0, 'wrong_identity': 0, 'duplicates': 0" in result.stdout
    assert "literal_controls 43 mutants 15" in result.stdout
