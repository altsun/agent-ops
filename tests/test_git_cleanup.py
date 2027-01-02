"""Run the cold isolated Git cleanup controls in the ordinary OS matrix."""

import subprocess
import sys
from pathlib import Path


def test_git_cleanup_controls():
    root = Path(__file__).resolve().parents[1] / "verification/git-cleanup"
    for name in ("check.py", "check_remote.py", "check_remote_bounds.py",
                 "check_guarded.py", "check_durable.py", "check_postmerge_profile.py"):
        result = subprocess.run([sys.executable, "-B", str(root / name)],
                                capture_output=True, text=True, timeout=600, check=False)
        assert result.returncode == 0, result.stdout + result.stderr
