"""Run the cold isolated Git cleanup controls in the ordinary OS matrix."""

import subprocess
import sys
from pathlib import Path


def test_git_cleanup_controls():
    script = Path(__file__).resolve().parents[1] / "verification/git-cleanup/check.py"
    result = subprocess.run([sys.executable, "-B", str(script)], capture_output=True,
                            text=True, timeout=600, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
