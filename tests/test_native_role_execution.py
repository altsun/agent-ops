"""Exercise the formal role-path execution guard in ordinary test runs."""

import os
import subprocess
import sys
from pathlib import Path


def child_bootstrap():
    # The subprocess is an absolute Python executable and uses local fixtures.
    return {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR")
            if os.name == "nt" and key in os.environ}


def test_native_role_execution_modes():
    root = Path(__file__).resolve().parents[1]
    runner = root / "verification/codex-plugin-otel/check_native_role_execution.py"
    subprocess.run(
        [sys.executable, "-B", str(runner)], cwd=root, env=child_bootstrap(), check=True, timeout=60
    )
