import subprocess
import sys
from pathlib import Path


def test_no_force_push_runtime_admission() -> None:
    root = Path(__file__).resolve().parents[1]
    verifier = root / "verification" / "no-force-push" / "check-runtime.py"
    result = subprocess.run(
        [sys.executable, "-B", str(verifier)],
        cwd=root,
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
