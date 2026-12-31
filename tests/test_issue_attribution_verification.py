"""Run issue attribution contract in the ordinary pytest lane."""
import runpy
from pathlib import Path


def test_issue_attribution_verification():
    script = Path(__file__).resolve().parents[1] / "verification/issue-attribution/check.py"
    runpy.run_path(str(script), run_name="__main__")
