"""Check reusable ScanCode scope and receipt wiring without hosted runs or Docker."""
import subprocess
import sys
from pathlib import Path


def test_scancode_hosted_offline_verifier():
    root = Path(__file__).resolve().parents[1]
    verifier = root / "verification" / "scancode-hosted" / "verify.py"
    subprocess.run([sys.executable, "-I", "-B", str(verifier)], check=True, timeout=120)
