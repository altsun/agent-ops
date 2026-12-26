import os
import subprocess
import sys
from pathlib import Path


def child_bootstrap():
    # The subprocess is an absolute Python executable and uses local fixtures.
    return {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR")
            if os.name == "nt" and key in os.environ}


def test_no_force_push_runtime_admission() -> None:
    root = Path(__file__).resolve().parents[1]
    verifier = root / "verification" / "no-force-push" / "check-runtime.py"
    result = subprocess.run(
        [sys.executable, "-B", str(verifier)],
        cwd=root, env=child_bootstrap(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=90,
        check=False,
    )
    expected = (
        "PASS: 6 admission states, 3 rejected model mutants, "
        "12 entrypoint controls (4 accepted, 8 rejected)"
    )
    if result.returncode != 0 or result.stdout.strip() != expected or result.stderr.strip():
        raise AssertionError(result.stdout + result.stderr)
