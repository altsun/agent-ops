"""Execute the inert health proof as part of the ordinary verification suite."""
import subprocess
import sys
from pathlib import Path


def test_provider_health_preview():
    root = Path(__file__).resolve().parents[1]
    checker = root / "verification/provider-health/check.py"
    result = subprocess.run([sys.executable, "-I", "-B", str(checker)],
                            capture_output=True, text=True, timeout=180, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
