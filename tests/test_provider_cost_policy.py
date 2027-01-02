"""Keep the inert cost-policy reference and actual offline schema proof replayable."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT / "verification/provider-cost-policy"


def run_checker(name, expected):
    for mode in ([], ["-O"]):
        result = subprocess.run(
            [sys.executable, "-I", "-B", *mode, str(PROOF / name)],
            cwd=ROOT, capture_output=True, text=True, timeout=90, check=False,
        )
        assert result.returncode == 0 and not result.stderr, result.stdout + result.stderr
        assert json.loads(result.stdout) == expected


def test_bounded_synthetic_cost_policy():
    run_checker("check.py", {
        "worlds": 1280, "admitted": 14, "FP": 0, "FN": 0, "wrong_decision": 0,
        "wrong_reason": 0, "arithmetic_worlds": 810, "arithmetic_admitted": 324,
        "arithmetic_FP": 0, "arithmetic_FN": 0, "arithmetic_wrong_reason": 0,
        "accounting_violations": 0, "sequential_worlds": 72, "sequential_admitted": 27,
        "simultaneous_over_limit_witnesses": 37, "transition_violations": 0,
        "reason_controls": 77, "fault_controls": 10, "source_mutants_killed": 25,
        "actual_provider_calls": 0, "classification_not_authorization": True,
    })


def test_synthetic_cost_policy_draft7_contract():
    run_checker("schema-check.py", {
        "schema_worlds": 12960, "schema_admitted": 118, "schema_FP": 0, "schema_FN": 0,
        "actual_receipt_controls": 79, "structural_negatives": 13,
        "schema_omission_mutants_killed": 12, "actual_provider_calls": 0,
        "classification_not_authorization": True,
    })
