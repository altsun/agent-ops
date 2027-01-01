"""Offline synthetic classification proof; no runtime registry or provider integration."""

import json
import runpy
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "verification/provider-billing-classification/check.py"
SCHEMAS = ROOT / "schemas/prototypes"


def test_bounded_provider_billing_classification():
    for mode in ([], ["-O"]):
        result = subprocess.run(
            [sys.executable, "-I", "-B", *mode, str(CHECK)], cwd=ROOT,
            capture_output=True, text=True, timeout=60, check=False,
        )
        assert result.returncode == 0 and not result.stderr, result.stdout + result.stderr
        assert json.loads(result.stdout) == {
            "worlds": 1024, "admitted": 4, "FP": 0, "FN": 0, "wrong_class": 0,
            "reason_specific_controls": 105, "source_mutants_killed": 15,
            "actual_cli_controls": 12, "actual_provider_calls": 0,
            "classification_not_authorization": True,
        }


def test_prototype_draft7_schema_and_semantic_validation_agree_on_controls():
    from jsonschema import Draft7Validator

    ns = runpy.run_path(str(CHECK))
    input_schema = json.loads(
        (SCHEMAS / "provider-billing-classification.v1.schema.json").read_bytes()
    )
    receipt_schema = json.loads(
        (SCHEMAS / "provider-billing-classification-receipt.v1.schema.json").read_bytes()
    )
    Draft7Validator.check_schema(input_schema)
    Draft7Validator.check_schema(receipt_schema)
    inputs = Draft7Validator(input_schema)
    receipts = Draft7Validator(receipt_schema)
    for name, value, _, reason, _ in ns["controls"]():
        # JSON Schema treats integral-valued JSON numbers as integers.
        # This semantic validator intentionally rejects float syntax too.
        expected_shape = reason != "MALFORMED_INPUT" or name in {
            "invalid-schema_version-1.0", "invalid-as_of-300.0",
        }
        assert inputs.is_valid(value) == expected_shape, name
        assert receipts.is_valid(ns["MODEL"].classify(value)), name


def test_prototype_receipt_cross_field_literal_oracle():
    runpy.run_path(str(CHECK.with_name("receipt-schema-check.py")), run_name="__main__")
