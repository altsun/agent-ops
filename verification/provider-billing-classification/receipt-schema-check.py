"""Independent literal cross-field receipt schema oracle, synthetic only."""

import copy
import itertools
import json
import runpy
from pathlib import Path

from jsonschema import Draft7Validator

HERE = Path(__file__).resolve().parent
SCHEMA = (HERE.parents[1] / "schemas/prototypes"
          / "provider-billing-classification-receipt.v1.schema.json")

# Independent documented categories; never derive labels from schema enums.
CLASSES = ("LOCAL", "FREE_TIER", "PROMOTIONAL_CREDIT", "PAID", "UNKNOWN")
REFUSALS = (
    "NO_EVIDENCE", "UNTRUSTED_EVIDENCE", "EVIDENCE_SET_MISMATCH", "DUPLICATE_EVIDENCE",
    "CONTEXT_MISMATCH", "POLICY_MISMATCH", "STALE_OR_FUTURE", "INCONCLUSIVE_EVIDENCE",
    "SOURCE_CLASS_MISMATCH", "CLASS_CONTEXT_MISMATCH", "CONFLICTING_EVIDENCE",
)
REASONS = ("EVIDENCED_CLASS", "MALFORMED_INPUT", *REFUSALS)
STATUSES = (
    "UNKNOWN", "OBSERVED_SUCCESS_RESPONSE", "OBSERVED_NON_SUCCESS_RESPONSE", "OBSERVED_TIMEOUT",
)
A, B = "a" * 64, "b" * 64


def need(ok, message):
    if not ok:
        raise AssertionError(message)


def receipt(claim, reason, status, context_hash, input_hash):
    return {
        "schema_version": 1, "mode": "SYNTHETIC_OFFLINE",
        "policy_revision": "provider-billing-v1", "billing_class": claim,
        "reason": reason, "availability_status": status, "context_sha256": context_hash,
        "input_sha256": input_hash, "classification_not_authorization": True,
    }


def literal_legal_rows():
    # Enumerate only the three documented lawful families: one malformed,
    # four known classes with evidenced reason, and unknown with a semantic
    # refusal reason. A well-formed input always binds both non-null hashes.
    return {
        ("UNKNOWN", "MALFORMED_INPUT", "UNKNOWN", None, None),
        *((claim, "EVIDENCED_CLASS", status, A, B)
          for claim, status in itertools.product(CLASSES[:4], STATUSES)),
        *(("UNKNOWN", reason, status, A, B)
          for reason, status in itertools.product(REFUSALS, STATUSES)),
    }


def worlds(validator):
    legal = literal_legal_rows()
    count = allowed = fp = fn = 0
    for state in itertools.product(CLASSES, REASONS, STATUSES, (None, A), (None, B)):
        expected = state in legal
        observed = validator.is_valid(receipt(*state))
        count += 1
        allowed += observed
        fp += observed and not expected
        fn += expected and not observed
    return count, allowed, fp, fn


def actual_receipts(validator):
    checker = runpy.run_path(str(HERE / "check.py"))
    rows = checker["controls"]()
    reasons = set()
    classes = set()
    for name, value, _, _, _ in rows:
        actual = checker["MODEL"].classify(value)
        need(validator.is_valid(actual), "actual receipt " + name)
        reasons.add(actual["reason"])
        classes.add(actual["billing_class"])
    need(reasons == set(REASONS) and classes == set(CLASSES), "actual reachability")
    return len(rows)


def negatives(validator):
    good = receipt("UNKNOWN", "NO_EVIDENCE", "UNKNOWN", A, B)
    need(validator.is_valid(good), "structural positive")
    cases = (
        dict(good, context_sha256="a" * 63), dict(good, input_sha256="B" * 64),
        dict(good, context_sha256="a" * 64 + "\n"),
        dict(good, input_sha256=False), dict(good, classification_not_authorization=False),
        dict(good, mode="LIVE"), dict(good, reason="GUESSED"),
        dict(good, availability_status="RETIRED"), dict(good, extra="synthetic-decoy"),
        {key: value for key, value in good.items() if key != "context_sha256"},
    )
    for case in cases:
        need(not validator.is_valid(case), "structural negative")
    return len(cases)


def omission_mutants(schema, validator):
    unknown = "UNKNOWN"
    malformed = "MALFORMED_INPUT"
    absent = "NO_EVIDENCE"
    # Each actual schema mutation removes exactly one clause from the current
    # schema, then must admit a specific formerly invalid fabricated receipt.
    cases = (
        (0, "then", "reason", receipt(unknown, "EVIDENCED_CLASS", unknown, A, B)),
        (0, "else", "reason", receipt("PAID", absent, unknown, A, B)),
        (1, "then", "availability_status",
         receipt(unknown, malformed, "OBSERVED_SUCCESS_RESPONSE", None, None)),
        (1, "then", "context_sha256", receipt(unknown, malformed, unknown, A, None)),
        (1, "then", "input_sha256", receipt(unknown, malformed, unknown, None, B)),
        (1, "else", "context_sha256", receipt(unknown, absent, unknown, None, B)),
        (1, "else", "input_sha256", receipt(unknown, absent, unknown, A, None)),
    )
    for index, branch, key, bad in cases:
        need(not validator.is_valid(bad), "baseline negative " + key)
        changed = copy.deepcopy(schema)
        need(key in changed["allOf"][index][branch]["properties"], "mutation anchor " + key)
        del changed["allOf"][index][branch]["properties"][key]
        Draft7Validator.check_schema(changed)
        need(Draft7Validator(changed).is_valid(bad), "surviving omission " + key)
    # Exact earlier shape: the new allOf conditional is absent and the original
    # class/reason relationship remains. Count its false acceptances separately.
    old = copy.deepcopy(schema)
    need(len(old["allOf"]) == 2, "old schema shape")
    old["allOf"].pop()
    Draft7Validator.check_schema(old)
    total, accepted, fp, fn = worlds(Draft7Validator(old))
    need(total == 1040 and fp > 0 and fn == 0 and accepted > 61, "old-schema witness")
    return len(cases), fp


def main():
    schema = json.loads(SCHEMA.read_bytes())
    Draft7Validator.check_schema(schema)
    validator = Draft7Validator(schema)
    count, accepted, fp, fn = worlds(validator)
    need((count, accepted, fp, fn) == (1040, 61, 0, 0), "cross-field literal oracle")
    killed, old_fp = omission_mutants(schema, validator)
    print(json.dumps({
        "receipt_worlds": count, "receipt_admitted": accepted, "schema_FP": fp, "schema_FN": fn,
        "actual_receipts": actual_receipts(validator), "structural_negatives": negatives(validator),
        "schema_omission_mutants_killed": killed, "prior_schema_false_accepts": old_fp,
        "actual_provider_calls": 0, "classification_not_authorization": True,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
