"""Registered REL-only full-terminal synthetic regression."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "verification/contributors-relationships-terminal-page/check.py"


def test_relationships_full_terminal_page():
    expected = {
        "terminal_worlds": 160,
        "page_boundary_controls": 2,
        "admitted": 3,
        "FP": 0,
        "FN": 0,
        "full_census": 150,
        "merged_fixture": 129,
        "probe_per_census": 1,
        "positive_plans": 2,
        "plan_negatives": 13,
        "actual_mutants_killed": 3,
        "old_actual_HOLD": 1,
        "actual_worker_terminal_hold": 1,
        "actual_worker_full_positive": 1,
        "actual_parent_terminal_hold": 1,
        "actual_provider_calls": 0,
        "writer_authority": False,
        "permission_verified": False,
    }
    for opts in ([], ["-O"]):
        result = subprocess.run(
            [sys.executable, "-I", "-B", *opts, str(CHECK)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert not result.stderr
        assert json.loads(result.stdout) == expected
