"""Exercise the bounded authoritative-source verifier in ordinary test runs."""

import os
import subprocess
import sys
from pathlib import Path


def test_authoritative_source_verifier():
    root = Path(__file__).resolve().parents[1]
    runner = root / "verification/codex-plugin-otel/check_authoritative_source.py"
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR")
           if os.name == "nt" and key in os.environ}
    env["PYTHONPATH"] = str(root / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run(
        [sys.executable, "-B", str(runner)], cwd=root, env=env,
        capture_output=True, text=True, timeout=120, check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "AUTHORITATIVE_SOURCE_PASS 648 bounded states" in result.stdout
