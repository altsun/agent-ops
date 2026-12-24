"""Exercise the formal role-path execution guard in ordinary test runs."""

import subprocess
import sys
from pathlib import Path


def test_native_role_execution_modes():
    root = Path(__file__).resolve().parents[1]
    runner = root / "verification/codex-plugin-otel/check_native_role_execution.py"
    subprocess.run(
        [sys.executable, "-B", str(runner)], cwd=root, check=True, timeout=60
    )
