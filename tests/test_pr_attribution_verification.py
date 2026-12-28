"""Run the offline attribution contract as part of ordinary pytest CI."""
import runpy
from pathlib import Path


def test_pr_attribution_verification():
    script = Path(__file__).resolve().parents[1] / "verification/pr-attribution/check.py"
    runpy.run_path(str(script), run_name="__main__")
