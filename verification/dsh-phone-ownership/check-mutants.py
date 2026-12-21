"""Reject the two ownership faults using disposable copies of the source."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

folder = Path(__file__).resolve().parent
src = folder.parents[1] / "src"
module = src / "agentops" / "dsh_connect.py"
original = module.read_text(encoding="utf-8")

faults = {
    "allow second claimant": (
        "marker.mkdir()  # Exclusive", "marker.mkdir(exist_ok=True)  # Exclusive"
    ),
    "drop uncertain claim": ("if not claim.retain:", "if True:"),
}
for label, (before, after) in faults.items():
    assert original.count(before) == 1, label
    with TemporaryDirectory() as temp:
        dest = Path(temp) / "src"
        shutil.copytree(src, dest)
        (dest / "agentops" / module.name).write_text(
            original.replace(before, after), encoding="utf-8"
        )
        env = {**os.environ, "PYTHONPATH": str(dest)}
        result = subprocess.run(
            [sys.executable, "-B", str(folder / "check.py")],
            env=env, capture_output=True, text=True, timeout=30,
        )
        assert result.returncode == 1, (label, result.stderr)
        assert "assert observe(root / str(index), schedule) == expected" in result.stderr, (
            label, result.stderr
        )
        print(f"PASS rejected: {label}")
