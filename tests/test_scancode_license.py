"""Run the ScanCode license runner's offline synthetic proof in ordinary CI."""

import subprocess
import sys
from pathlib import Path


def test_scancode_manual_only_offline_verifier():
    root = Path(__file__).resolve().parents[1]
    verifier = root / "verification" / "scancode-license" / "verify.py"
    subprocess.run([sys.executable, "-I", "-B", str(verifier)], check=True, timeout=180)
