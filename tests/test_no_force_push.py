import subprocess
import sys
from pathlib import Path


def test_no_force_push_policy_and_real_git_hook() -> None:
    root = Path(__file__).resolve().parents[1]
    verifier = root / "verification" / "no-force-push" / "check.py"
    result = subprocess.run(
        [sys.executable, "-B", str(verifier)],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=90,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1024 finite model cases, 3 rejected mutants, 47 real hook vectors" in result.stdout
