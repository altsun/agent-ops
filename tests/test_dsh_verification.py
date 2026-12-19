import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_dsh_bounded_formal_verification_models_and_mutants():
    result = subprocess.run(
        [sys.executable, str(ROOT / "verification/dsh-import/check.py")],
        cwd=ROOT, capture_output=True, text=True, timeout=120, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS token model: 123532 exhaustive bounded inputs" in result.stdout
    assert "PASS idempotency model: 25 reachable states" in result.stdout
    assert "PASS scheduler model: exhaustive 15 state/operation pairs" in result.stdout
    assert "surviving mutation:" not in result.stderr
    assert result.stderr == ""
