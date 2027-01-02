"""Offline actual Draft-07 checks; only local pinned registry resources are available."""

import copy
import itertools
import json
import runpy
from pathlib import Path
from unittest.mock import patch

from jsonschema import Draft7Validator
from referencing import Registry, Resource

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCHEMAS = ROOT / "schemas/prototypes"
CHECK = runpy.run_path(str(HERE / "check.py"))
MODEL = CHECK["MODEL"]

CLASSES = ("LOCAL", "FREE_TIER", "PROMOTIONAL_CREDIT", "PAID", "UNKNOWN")
KNOWN, REMOTE = CLASSES[:4], CLASSES[1:4]
METERED, FREE = CLASSES[2:4], CLASSES[:2]
STATUSES = ("UNKNOWN", "OBSERVED_SUCCESS_RESPONSE", "OBSERVED_NON_SUCCESS_RESPONSE",
            "OBSERVED_TIMEOUT")
PRECLASS = (
    "POLICY_REVISION_MISMATCH", "POLICY_SCOPE_MISMATCH", "CLASSIFICATION_CONTEXT_MISMATCH",
    "POLICY_STALE_OR_FUTURE", "ACCOUNTING_DAY_MISMATCH", "ACCOUNTING_REVISION_MISMATCH",
    "ACCOUNTING_STATUS_UNCERTAIN", "CLASSIFICATION_TIME_FUTURE",
    "CLASSIFICATION_RECEIPT_MISMATCH",
)
UNBOUND = ("MALFORMED_INPUT", "CLASSIFIER_UNAVAILABLE", "EVALUATOR_ERROR")
A, B, C = "a" * 64, "b" * 64, "c" * 64
PROJECTION = {"prior_count": 0, "observed_microunits": 0, "pending_estimate_microunits": 0,
              "request_count": 1, "request_estimate_microunits": 0, "projected_count": 1,
              "projected_microunits": 0}


def need(ok, message):
    if not ok:
        raise AssertionError(message)


def no_retrieval(uri):
    raise RuntimeError("external_schema_resolution_forbidden")


def validators():
    registry = Registry(retrieve=no_retrieval)
    resources = (
        ("urn:agentops:prototype:billing-classification:v1",
         "provider-billing-classification.v1.schema.json",
         "89c71da3c340036d02790b2a0ee2ebb31c22f9fc669acb8c2d72b317a4499e9e"),
        ("urn:agentops:prototype:billing-classification-receipt:v1",
         "provider-billing-classification-receipt.v1.schema.json",
         "c61792aa3415fbe40195e6f8e8aedd8b5c4f1f12e160c4e39ea6a7024b98a5c9"),
    )
    for uri, name, digest in resources:
        raw = MODEL.canonical_source((SCHEMAS / name).read_bytes(), digest)
        registry = registry.with_resource(uri, Resource.from_contents(json.loads(raw)))
    input_schema = json.loads(
        (SCHEMAS / "provider-cost-policy-test-vector.v1.schema.json").read_bytes())
    output_schema = json.loads(
        (SCHEMAS / "provider-cost-policy-receipt.v1.schema.json").read_bytes())
    Draft7Validator.check_schema(input_schema)
    Draft7Validator.check_schema(output_schema)
    return (Draft7Validator(input_schema, registry=registry),
            Draft7Validator(output_schema, registry=registry), output_schema)


def receipt(reason, decision, billing, availability, bound, classified, projected):
    return {
        "schema_version": 1, "mode": "SYNTHETIC_COST_PREVIEW",
        "policy_revision": "provider-cost-v1", "decision": decision, "reason": reason,
        "billing_class": billing, "availability_status": availability,
        "evaluated_at": 1099 if bound else None, "scope_sha256": A if bound else None,
        "input_sha256": B if bound else None,
        "classification_input_sha256": C if classified else None,
        "projection": dict(PROJECTION) if projected else None,
        "classification_not_authorization": True,
    }


def legal_rows():
    # Construct positive families using literal policy constraints, independent
    # of the schema's conditional structure and enum arrays.
    rows = {(reason, "HOLD", "UNKNOWN", "UNKNOWN", False, False, False)
            for reason in UNBOUND}
    rows.update((reason, "HOLD", "UNKNOWN", "UNKNOWN", True, False, False)
                for reason in PRECLASS)
    rows.update(("BILLING_UNKNOWN", "HOLD", "UNKNOWN", status, True, True, False)
                for status in STATUSES)
    pre_observation = (
        ("ORIGINAL_BILLING_UNKNOWN", "HOLD", KNOWN),
        ("FREE_ONLY_CLASS_EXCLUDED", "DENY", METERED),
        ("SIMULATED_ALLOWANCE_MISSING_OR_STALE", "HOLD", METERED),
    )
    for reason, decision, classes in pre_observation:
        rows.update((reason, decision, label, status, True, True, False)
                    for label, status in itertools.product(classes, STATUSES))
    rows.update(("OBSERVATION_NOT_SUCCESS", "HOLD", label, status, True, True, False)
                for label, status in itertools.product(
                    REMOTE, ("UNKNOWN", "OBSERVED_NON_SUCCESS_RESPONSE", "OBSERVED_TIMEOUT")))
    after_observation = (
        ("ESTIMATE_UNKNOWN", "HOLD", KNOWN, False),
        ("NONZERO_FREE_ESTIMATE", "DENY", FREE, False),
        ("DUPLICATE_ACCOUNTING", "HOLD", KNOWN, False),
        ("ACCOUNTING_ROW_UNCERTAIN", "HOLD", KNOWN, False),
        ("ARITHMETIC_BOUND", "HOLD", KNOWN, False),
        ("FREE_ACCOUNTING_CONFLICT", "HOLD", FREE, True),
        ("LIMIT_COUNT", "DENY", KNOWN, True),
        ("LIMIT_COST", "DENY", KNOWN, True),
        ("SIMULATED_ALLOWANCE_LIMIT", "DENY", METERED, True),
        ("IN_LIMIT_PREVIEW", "ELIGIBLE_PREVIEW", KNOWN, True),
    )
    for reason, decision, classes, projected in after_observation:
        rows.update((reason, decision, label, status, True, True, projected)
                    for label, status in itertools.product(classes, STATUSES)
                    if label == "LOCAL" or status == "OBSERVED_SUCCESS_RESPONSE")
    return rows


def worlds(output):
    legal = legal_rows()
    reasons = sorted({row[0] for row in legal})
    n = admitted = fp = fn = 0
    for state in itertools.product(reasons, ("HOLD", "DENY", "ELIGIBLE_PREVIEW"),
                                   CLASSES, STATUSES, (False, True), (False, True), (False, True)):
        actual = output.is_valid(receipt(*state))
        expected = state in legal
        n += 1
        admitted += actual
        fp += actual and not expected
        fn += expected and not actual
    need(fp == fn == 0 and admitted == len(legal), "schema cross-field oracle")
    return n, admitted, fp, fn


def actual_controls(inputs, outputs):
    reasons = set()
    for name, value, tick, _, reason, _, _ in CHECK["controls"]():
        # Draft7 integer semantics permit integer-valued float spelling; the
        # stricter semantic evaluator refuses it. All other actual shape
        # negatives are independently rejected by the structural contract.
        expected = reason != "MALFORMED_INPUT" or name in {
            "malformed-count-1.0", "malformed-estimated_microunits-2.0",
        }
        vector = {"mode": "SYNTHETIC_COST_TEST_VECTOR", "snapshot": value,
                  "evaluation_tick": tick}
        need(inputs.is_valid(vector) == expected, "input schema " + name)
        got = MODEL.evaluate(value, tick=tick)
        need(outputs.is_valid(got), "actual receipt " + name)
        reasons.add(got["reason"])
    for member in ("load_classifier", "projection"):
        with patch.object(MODEL, member, side_effect=RuntimeError("fictional-decoy")):
            got = MODEL.evaluate(CHECK["fixture"](), tick=1099)
        need(outputs.is_valid(got), "fault receipt")
        reasons.add(got["reason"])
    need(reasons == {x[0] for x in legal_rows()}, "all reason reachable")
    return len(CHECK["controls"]()) + 2


def shape_controls(outputs):
    good = receipt("IN_LIMIT_PREVIEW", "ELIGIBLE_PREVIEW", "FREE_TIER",
                   "OBSERVED_SUCCESS_RESPONSE", True, True, True)
    need(outputs.is_valid(good), "positive shape")
    bad = (
        dict(good, scope_sha256=None), dict(good, input_sha256=None),
        dict(good, classification_input_sha256=None), dict(good, evaluated_at=None),
        dict(good, projection=None), dict(good, classification_not_authorization=False),
        dict(good, mode="LIVE"), dict(good, input_sha256="a" * 63),
        dict(good, projection=dict(PROJECTION, request_count=0)),
        dict(good, projection=dict(PROJECTION, projected_microunits=9007199254740992)),
        dict(good, raw_reference="fictional-decoy"),
        {k: v for k, v in good.items() if k != "input_sha256"},
        dict(receipt("MALFORMED_INPUT", "HOLD", "UNKNOWN", "UNKNOWN",
                     False, False, False), input_sha256=A),
    )
    for item in bad:
        need(not outputs.is_valid(item), "malformed receipt")
    return len(bad)


def mutation_controls(schema, outputs):
    success, unknown = "OBSERVED_SUCCESS_RESPONSE", "UNKNOWN"
    failed = "OBSERVED_NON_SUCCESS_RESPONSE"
    # Mutate actual schema clauses; each omitted conditional must admit its
    # named contradictory receipt. No unrelated validator failure counts.
    cases = (
        (0, receipt("IN_LIMIT_PREVIEW", "DENY", "FREE_TIER", success, True, True, True)),
        (1, receipt("LIMIT_COST", "ELIGIBLE_PREVIEW", "PAID", success, True, True, True)),
        (2, receipt("MALFORMED_INPUT", "DENY", unknown, unknown, False, False, False)),
        (3, receipt("MALFORMED_INPUT", "HOLD", unknown, unknown, True, False, False)),
        (4, receipt("POLICY_REVISION_MISMATCH", "HOLD", "FREE_TIER",
                    unknown, True, True, False)),
        (5, receipt("BILLING_UNKNOWN", "HOLD", "FREE_TIER", success, True, True, False)),
        (6, receipt("ORIGINAL_BILLING_UNKNOWN", "HOLD", unknown,
                    unknown, True, True, False)),
        (7, receipt("FREE_ONLY_CLASS_EXCLUDED", "DENY", "LOCAL",
                    unknown, True, True, False)),
        (8, receipt("FREE_ACCOUNTING_CONFLICT", "HOLD", "PAID",
                    success, True, True, True)),
        (9, receipt("OBSERVATION_NOT_SUCCESS", "HOLD", "FREE_TIER",
                    success, True, True, False)),
        (10, receipt("IN_LIMIT_PREVIEW", "ELIGIBLE_PREVIEW", "FREE_TIER",
                     failed, True, True, True)),
        (11, receipt("IN_LIMIT_PREVIEW", "ELIGIBLE_PREVIEW", "FREE_TIER",
                     success, True, True, False)),
    )
    for index, bad in cases:
        need(not outputs.is_valid(bad), "baseline schema negative")
        changed = copy.deepcopy(schema)
        del changed["allOf"][index]
        Draft7Validator.check_schema(changed)
        need(Draft7Validator(changed).is_valid(bad), "schema omission " + str(index))
    return len(cases)


def main():
    inputs, outputs, schema = validators()
    n, admitted, fp, fn = worlds(outputs)
    print(json.dumps({
        "schema_worlds": n, "schema_admitted": admitted, "schema_FP": fp, "schema_FN": fn,
        "actual_receipt_controls": actual_controls(inputs, outputs),
        "structural_negatives": shape_controls(outputs),
        "schema_omission_mutants_killed": mutation_controls(schema, outputs),
        "actual_provider_calls": 0, "classification_not_authorization": True,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
