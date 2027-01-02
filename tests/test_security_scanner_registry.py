"""Offline rerunnable scanner capability and companion-schema evidence."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERIFY = ROOT / "verification/security-scanner-registry"


def test_security_scanner_registry():
    result = subprocess.run(
        [sys.executable, "-B", str(VERIFY / "check.py")],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "'worlds': 1872, 'eligible': 36, 'not_applicable': 624" in result.stdout
    assert "'FP': 0, 'FN': 0, 'wrong_decision': 0, 'wrong_reason': 0" in result.stdout
    assert "literal_controls 41 mutants 16" in result.stdout


def test_security_scanner_companion_schema():
    result = subprocess.run(
        [sys.executable, "-B", str(VERIFY / "schema-check.py")],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "9 negative shapes and exact profile drift" in result.stdout
