"""Independent literal oracle for the synthetic cost-policy preview and projection."""

import copy
import hashlib
import importlib.util
import itertools
import json
import types
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "evaluate.py"
SPEC = importlib.util.spec_from_file_location("cost_preview", SOURCE)
MODEL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODEL)
CLASSIFIER = MODEL.load_classifier()
LABELS = (
    ("LOCAL", "LOCAL", "LOCAL_EXECUTION_REVIEW"),
    ("FREE_TIER", "REMOTE", "PROVIDER_FREE_TIER_APPLICABILITY_REVIEW"),
    ("PROMOTIONAL_CREDIT", "REMOTE", "PROVIDER_PROMOTIONAL_CREDIT_APPLICABILITY_REVIEW"),
    ("PAID", "REMOTE", "PROVIDER_METERED_BILLING_APPLICABILITY_REVIEW"),
    ("UNKNOWN", "REMOTE", "INCONCLUSIVE"),
)
ELIGIBLE = "ELIGIBLE_PREVIEW"
HOLD = "HOLD"
DENY = "DENY"


def need(ok, message):
    if not ok:
        raise AssertionError(message)


def literal_digest(value):
    data = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode("ascii")).hexdigest()


def observe(ctx, at, status=200):
    if status is None:
        return None
    return {"context": copy.deepcopy(ctx), "observed_at": at,
            "kind": "TIMEOUT" if status == "timeout" else "HTTP_RESPONSE",
            "http_status": None if status == "timeout" else status}


def rebind(value):
    snapshot = value["classification_snapshot"]
    snapshot["trusted_review_digests"] = [literal_digest(row) for row in snapshot["evidence"]]
    value["original_receipt"] = CLASSIFIER.classify(snapshot)
    return value


def fixture(label=LABELS[1], *, at=1099, expiry=1100, shift=0):
    claim, kind, source = label
    ctx = {
        "kind": kind, "provider": "syn-provider-a", "model": "syn-model-a",
        "credential_ref": None if kind == "LOCAL" else "syn-credential-a",
        "account_ref": None if kind == "LOCAL" else "syn-account-a",
        "project_ref": None if kind == "LOCAL" else "syn-project-a",
        "endpoint_ref": "syn-endpoint-a", "generation": 1,
    }
    scope = {"task_ref": "syn-task-a", "context": ctx, "policy_revision": "provider-cost-v1"}
    row = {
        "evidence_ref": "syn-evidence-a", "context": copy.deepcopy(ctx), "claim": claim,
        "source": source, "review_status": "VERIFIED", "policy_revision": "provider-billing-v1",
        "reviewed_at": 1000 + shift, "valid_from": 1000 + shift, "expires_at": expiry + shift,
    }
    metered = claim in ("PAID", "PROMOTIONAL_CREDIT")
    ledger_day = (at + shift) // 86400
    allowance = {
        "scope": copy.deepcopy(scope), "billing_class": claim, "day": ledger_day,
        "valid_from": 1000 + shift, "expires_at": 2000 + shift,
        "max_count": 10, "max_microunits": 10,
    } if metered else None
    value = {
        "schema_version": 1, "mode": "SYNTHETIC_COST_PREVIEW",
        "request": {"scope": copy.deepcopy(scope), "request_ref": "syn-request-a",
                    "expected_ledger_revision": "syn-ledger-a", "count": 1,
                    "estimated_microunits": 2 if metered else 0},
        "policy": {"scope": copy.deepcopy(scope),
                   "mode": "METERED_PREVIEW" if metered else "FREE_ONLY",
                   "valid_from": 1000 + shift, "expires_at": 2000 + shift,
                   "max_count": 10, "max_microunits": 10, "simulated_allowance": allowance},
        "ledger": {"scope": copy.deepcopy(scope), "revision": "syn-ledger-a",
                   "day": ledger_day, "status": "COMPLETE", "entries": []},
        "classification_snapshot": {
            "schema_version": 1, "mode": "SYNTHETIC_OFFLINE",
            "policy_revision": "provider-billing-v1", "as_of": at + shift,
            "context": copy.deepcopy(ctx), "evidence": [] if claim == "UNKNOWN" else [row],
            "trusted_review_digests": [], "availability_observation": observe(
                ctx, at + shift, None if kind == "LOCAL" else 200),
        },
        "original_receipt": None,
        "latest_observation": observe(ctx, at + shift, None if kind == "LOCAL" else 200),
    }
    return rebind(value)


def expected_world(label, flags):
    # Literal ordered contract: first invalid fact's fixed reason. The
    # implementation cannot influence these independently declared outcomes.
    fresh, policy_ok, scope_ok, mode_ok, allowance_ok, response_ok, count_ok, estimate_ok = flags
    claim, kind, _ = label
    metered = claim in ("PROMOTIONAL_CREDIT", "PAID")
    table = (
        (not scope_ok, HOLD, "POLICY_SCOPE_MISMATCH"),
        (not policy_ok, HOLD, "POLICY_STALE_OR_FUTURE"),
        (not fresh or claim == "UNKNOWN", HOLD, "BILLING_UNKNOWN"),
        (metered and not mode_ok, DENY, "FREE_ONLY_CLASS_EXCLUDED"),
        (metered and not allowance_ok, HOLD, "SIMULATED_ALLOWANCE_MISSING_OR_STALE"),
        (kind == "REMOTE" and not response_ok, HOLD, "OBSERVATION_NOT_SUCCESS"),
        (not estimate_ok, HOLD, "ESTIMATE_UNKNOWN"),
        (not count_ok, DENY, "LIMIT_COUNT"),
    )
    return next(((d, r) for bad, d, r in table if bad), (ELIGIBLE, "IN_LIMIT_PREVIEW"))


def outcome(result):
    return result["decision"], result["reason"]


def worlds():
    metrics = dict(worlds=0, admitted=0, FP=0, FN=0, wrong_decision=0, wrong_reason=0)
    for label, flags in itertools.product(LABELS, itertools.product((False, True), repeat=8)):
        (fresh, policy_ok, scope_ok, mode_ok, allowance_ok,
         response_ok, count_ok, estimate_ok) = flags
        value = fixture(label)
        tick = 1099 if fresh else 1100
        if not policy_ok:
            value["policy"]["expires_at"] = tick
        if not scope_ok:
            value["ledger"]["scope"]["task_ref"] = "syn-task-b"
        value["policy"]["mode"] = "METERED_PREVIEW" if mode_ok else "FREE_ONLY"
        if not allowance_ok:
            value["policy"]["simulated_allowance"] = None
        value["latest_observation"] = observe(value["request"]["scope"]["context"], tick,
                                              200 if response_ok else 429)
        if not count_ok:
            value["policy"]["max_count"] = 0
        if not estimate_ok:
            value["request"]["estimated_microunits"] = None
        result = MODEL.evaluate(value, tick=tick)
        expected, reason = expected_world(label, flags)
        actual, actual_reason = outcome(result)
        metrics["worlds"] += 1
        metrics["admitted"] += actual == ELIGIBLE
        metrics["FP"] += actual == ELIGIBLE and expected != ELIGIBLE
        metrics["FN"] += expected == ELIGIBLE and actual != ELIGIBLE
        metrics["wrong_decision"] += actual != expected
        metrics["wrong_reason"] += actual_reason != reason
        need(result["classification_not_authorization"] is True, "authority")
    return metrics


def row(ref="syn-request-old", state="OBSERVED", estimate=2, observed=1, count=1):
    return {"request_ref": ref, "state": state, "count": count,
            "estimated_microunits": estimate, "observed_microunits": observed}


def arithmetic_worlds():
    # Independent small integer enumeration. A completed row contributes
    # observed units and a pending row contributes forecast units, exactly once.
    result = dict(arithmetic_worlds=0, arithmetic_admitted=0, accounting_violations=0,
                  arithmetic_FP=0, arithmetic_FN=0, arithmetic_wrong_reason=0)
    for state, estimate, observed, requested, cap, count_cap in itertools.product(
        ("OBSERVED", "PENDING_ESTIMATE"), range(3), range(3), range(3), range(5), range(1, 4)
    ):
        value = fixture(LABELS[3])
        value["ledger"]["entries"] = [
            row(state=state, estimate=estimate, observed=observed if state == "OBSERVED" else None)
        ]
        value["request"]["estimated_microunits"] = requested
        value["policy"].update(max_count=count_cap, max_microunits=cap)
        before = copy.deepcopy(value)
        got = MODEL.evaluate(value, tick=1099)
        spent = observed if state == "OBSERVED" else 0
        pending = estimate if state == "PENDING_ESTIMATE" else 0
        expected_amount = (observed if state == "OBSERVED" else estimate) + requested
        expected = ((DENY, "LIMIT_COUNT") if count_cap < 2 else
                    (DENY, "LIMIT_COST") if expected_amount > cap else
                    (ELIGIBLE, "IN_LIMIT_PREVIEW"))
        projection = {"prior_count": 1, "observed_microunits": spent,
                      "pending_estimate_microunits": pending, "request_count": 1,
                      "request_estimate_microunits": requested, "projected_count": 2,
                      "projected_microunits": expected_amount}
        result["arithmetic_worlds"] += 1
        result["arithmetic_admitted"] += got["decision"] == ELIGIBLE
        result["accounting_violations"] += got["projection"] != projection or value != before
        result["arithmetic_FP"] += got["decision"] == ELIGIBLE and expected[0] != ELIGIBLE
        result["arithmetic_FN"] += expected[0] == ELIGIBLE and got["decision"] != ELIGIBLE
        result["arithmetic_wrong_reason"] += outcome(got) != expected
    return result


def transitions():
    # This is a checker-only hypothetical sequence of supplied snapshots,
    # not a reservation or ledger implementation. Independently evaluated
    # concurrent previews are not a joint admission or a spend authority.
    total = admitted = simultaneous_over_limit = 0
    for a, b, cap, count_cap in itertools.product(range(3), range(3), range(5), (1, 2)):
        first = fixture(LABELS[3])
        first["policy"].update(max_count=count_cap, max_microunits=cap)
        first["request"]["estimated_microunits"] = a
        second = copy.deepcopy(first)
        second["request"].update(request_ref="syn-request-b", estimated_microunits=b)
        ga = MODEL.evaluate(first, tick=1099)
        gb = MODEL.evaluate(second, tick=1099)
        need((ga["decision"] == ELIGIBLE) == (a <= cap), "first arithmetic")
        need((gb["decision"] == ELIGIBLE) == (b <= cap), "independent second")
        simultaneous_over_limit += (a <= cap and b <= cap and (a + b > cap or count_cap == 1))
        if a > cap:
            continue
        # A new fictional ledger observation reflects exactly one pending estimate.
        second["ledger"].update(revision="syn-ledger-b", entries=[
            row(ref="syn-request-a", state="PENDING_ESTIMATE", estimate=a, observed=None)
        ])
        need(outcome(MODEL.evaluate(second, tick=1099)) == (
            HOLD, "ACCOUNTING_REVISION_MISMATCH"), "stale snapshot")
        second["request"]["expected_ledger_revision"] = "syn-ledger-b"
        got = MODEL.evaluate(second, tick=1099)
        expected = ((DENY, "LIMIT_COUNT") if count_cap == 1 else
                    (DENY, "LIMIT_COST") if a + b > cap else (ELIGIBLE, "IN_LIMIT_PREVIEW"))
        need(outcome(got) == expected and got["projection"]["projected_count"] == 2
             and got["projection"]["projected_microunits"] == a + b, "sequential projection")
        admitted += got["decision"] == ELIGIBLE
        duplicate = copy.deepcopy(second)
        duplicate["request"]["request_ref"] = "syn-request-a"
        need(outcome(MODEL.evaluate(duplicate, tick=1099)) == (
            HOLD, "DUPLICATE_ACCOUNTING"), "duplicate request")
        # Observed cost replaces the pending estimate on the same row; no
        # actual settlement is performed. Independent literal total.
        second["ledger"]["entries"][0].update(state="OBSERVED", observed_microunits=1)
        settled = MODEL.evaluate(second, tick=1099)
        need(settled["projection"]["projected_count"] == 2
             and settled["projection"]["projected_microunits"] == 1 + b
             and settled["projection"]["pending_estimate_microunits"] == 0, "replacement")
        second["ledger"]["entries"][0]["state"] = "AMBIGUOUS"
        need(outcome(MODEL.evaluate(second, tick=1099)) == (
            HOLD, "ACCOUNTING_ROW_UNCERTAIN"), "ambiguity")
        total += 1
    need(simultaneous_over_limit > 0 and admitted > 0, "transition nonvacuity")
    return {"sequential_worlds": total, "sequential_admitted": admitted,
            "simultaneous_over_limit_witnesses": simultaneous_over_limit,
            "transition_violations": 0}


def controls():
    cases = []

    def add(name, value, reason, decision=HOLD, tick=1099, billing=None, status=None):
        cases.append((name, value, tick, decision, reason, billing, status))

    for label in LABELS[:4]:
        add("known-" + label[0], fixture(label), "IN_LIMIT_PREVIEW", ELIGIBLE,
            billing=label[0])
    value = fixture()
    add("last-valid-second", value, "IN_LIMIT_PREVIEW", ELIGIBLE, billing="FREE_TIER")
    expired = copy.deepcopy(value)
    expired["latest_observation"]["observed_at"] = 1100
    add("expiry-fresh-http200", expired, "BILLING_UNKNOWN", tick=1100,
        billing="UNKNOWN", status="OBSERVED_SUCCESS_RESPONSE")
    add("expiry-old-receipt-replay", value, "BILLING_UNKNOWN", tick=1100,
        billing="UNKNOWN", status="OBSERVED_SUCCESS_RESPONSE")
    for key, wrong in (
        ("provider", "syn-provider-b"), ("model", "syn-model-b"),
        ("credential_ref", "syn-credential-b"), ("account_ref", "syn-account-b"),
        ("project_ref", "syn-project-b"), ("endpoint_ref", "syn-endpoint-b"), ("generation", 2),
    ):
        value = fixture()
        for part in ("request", "policy", "ledger"):
            value[part]["scope"]["context"][key] = wrong
        add("context-" + key, value, "CLASSIFICATION_CONTEXT_MISMATCH")
    value = fixture()
    for part in ("request", "policy", "ledger"):
        value[part]["scope"]["policy_revision"] = "provider-cost-v2"
    add("policy-revision", value, "POLICY_REVISION_MISMATCH")
    value = fixture()
    value["policy"]["scope"]["task_ref"] = "syn-task-b"
    add("policy-scope", value, "POLICY_SCOPE_MISMATCH")
    value = fixture()
    value["policy"]["expires_at"] = 1099
    add("policy-expiry", value, "POLICY_STALE_OR_FUTURE")
    value = fixture()
    value["policy"]["expires_at"] = 87401
    add("policy-overlong", value, "POLICY_STALE_OR_FUTURE")
    value = fixture(at=1099, shift=85301, expiry=1200)
    value["ledger"]["day"] = 0
    add("utc-day-boundary", value, "ACCOUNTING_DAY_MISMATCH", tick=86400)
    value = fixture()
    value["ledger"]["revision"] = "syn-ledger-b"
    add("ledger-revision", value, "ACCOUNTING_REVISION_MISMATCH")
    value = fixture()
    value["ledger"]["status"] = "UNAVAILABLE"
    add("ledger-unavailable", value, "ACCOUNTING_STATUS_UNCERTAIN")
    value = fixture()
    value["classification_snapshot"]["as_of"] = 1100
    add("future-original", rebind(value), "CLASSIFICATION_TIME_FUTURE")
    value = fixture()
    value["original_receipt"]["input_sha256"] = "a" * 64
    add("forged-prior", value, "CLASSIFICATION_RECEIPT_MISMATCH")
    add("missing-evidence", fixture(LABELS[4]), "BILLING_UNKNOWN", billing="UNKNOWN")
    value = fixture()
    value["classification_snapshot"]["evidence"][0]["review_status"] = "UNVERIFIED"
    add("unverified-evidence", rebind(value), "BILLING_UNKNOWN")
    value = fixture()
    row2 = copy.deepcopy(value["classification_snapshot"]["evidence"][0])
    row2.update(evidence_ref="syn-evidence-b", claim="PAID",
                source="PROVIDER_METERED_BILLING_APPLICABILITY_REVIEW")
    value["classification_snapshot"]["evidence"].append(row2)
    add("conflicting-evidence", rebind(value), "BILLING_UNKNOWN")
    value = fixture()
    value["classification_snapshot"]["evidence"][0]["policy_revision"] = "provider-billing-v2"
    add("classification-policy-drift", rebind(value), "BILLING_UNKNOWN")
    value = fixture(at=1098)
    value["classification_snapshot"]["evidence"][0]["valid_from"] = 1099
    add("unknown-original", rebind(value), "ORIGINAL_BILLING_UNKNOWN", billing="FREE_TIER")
    for label in LABELS[2:4]:
        value = fixture(label)
        value["policy"]["mode"] = "FREE_ONLY"
        value["request"]["estimated_microunits"] = 0
        add("free-only-" + label[0], value, "FREE_ONLY_CLASS_EXCLUDED", DENY, billing=label[0])
        value = fixture(label)
        value["policy"]["simulated_allowance"] = None
        add("missing-allowance-" + label[0], value, "SIMULATED_ALLOWANCE_MISSING_OR_STALE")
    for name, wrong in (("scope", "syn-task-b"), ("class", "PROMOTIONAL_CREDIT"),
                        ("day", 1), ("expires_at", 1099)):
        value = fixture(LABELS[3])
        allowance = value["policy"]["simulated_allowance"]
        if name == "scope":
            allowance["scope"]["task_ref"] = wrong
        else:
            allowance["billing_class" if name == "class" else name] = wrong
        add("allowance-" + name, value, "SIMULATED_ALLOWANCE_MISSING_OR_STALE")
    for code in (402, 403, 404, 429, 503, "timeout", None):
        value = fixture()
        value["latest_observation"] = observe(value["request"]["scope"]["context"], 1099, code)
        state = "UNKNOWN" if code is None else ("OBSERVED_TIMEOUT" if code == "timeout"
                                                else "OBSERVED_NON_SUCCESS_RESPONSE")
        add("observation-" + str(code), value, "OBSERVATION_NOT_SUCCESS",
            billing="FREE_TIER", status=state)
    value = fixture()
    value["latest_observation"]["observed_at"] = 1100
    add("future-observation", value, "OBSERVATION_NOT_SUCCESS",
        billing="FREE_TIER", status="UNKNOWN")
    value = fixture()
    value["latest_observation"]["context"]["generation"] = 2
    add("mismatched-observation", value, "OBSERVATION_NOT_SUCCESS",
        billing="FREE_TIER", status="UNKNOWN")
    value = fixture(at=1099, shift=86400)
    value["latest_observation"]["observed_at"] = 1099
    add("stale-observation", value, "OBSERVATION_NOT_SUCCESS", tick=87499,
        billing="FREE_TIER", status="UNKNOWN")
    value = fixture()
    value["request"]["estimated_microunits"] = None
    add("unknown-estimate", value, "ESTIMATE_UNKNOWN")
    value = fixture()
    value["request"]["estimated_microunits"] = 1
    add("nonzero-free", value, "NONZERO_FREE_ESTIMATE", DENY)
    value = fixture()
    value["ledger"]["entries"] = [row(observed=1)]
    add("unexpected-free-ledger-cost", value, "FREE_ACCOUNTING_CONFLICT")
    value = fixture(LABELS[3])
    value["ledger"]["entries"] = [row()]
    value["policy"]["max_count"] = 1
    add("count-plus-one", value, "LIMIT_COUNT", DENY)
    value = fixture(LABELS[3])
    value["ledger"]["entries"] = [row()]
    value["policy"]["max_microunits"] = 2
    add("cost-plus-one", value, "LIMIT_COST", DENY)
    value = fixture(LABELS[3])
    value["ledger"]["entries"] = [row()]
    value["policy"].update(max_count=2, max_microunits=3)
    add("exact-budget-count-and-cost", value, "IN_LIMIT_PREVIEW", ELIGIBLE)
    value = fixture(LABELS[3])
    value["policy"]["simulated_allowance"]["max_microunits"] = 1
    add("allowance-limit", value, "SIMULATED_ALLOWANCE_LIMIT", DENY)
    value = fixture(LABELS[3])
    value["policy"]["simulated_allowance"]["max_count"] = 0
    add("allowance-count-limit", value, "SIMULATED_ALLOWANCE_LIMIT", DENY)
    value = fixture(LABELS[3])
    value["ledger"]["entries"] = [row(), row()]
    add("duplicate-row", value, "DUPLICATE_ACCOUNTING")
    value = fixture(LABELS[3])
    value["ledger"]["entries"] = [row(ref="syn-request-a")]
    add("duplicate-request", value, "DUPLICATE_ACCOUNTING")
    for state, estimate, observed in (
        ("AMBIGUOUS", 2, None), ("OBSERVED", 2, None),
        ("PENDING_ESTIMATE", None, None), ("PENDING_ESTIMATE", 2, 1),
    ):
        value = fixture(LABELS[3])
        value["ledger"]["entries"] = [row(state=state, estimate=estimate, observed=observed)]
        add("uncertain-row-" + str((state, estimate, observed)), value, "ACCOUNTING_ROW_UNCERTAIN")
    value = fixture(LABELS[3])
    value["request"]["estimated_microunits"] = 9007199254740991
    value["policy"]["max_microunits"] = 9007199254740991
    value["policy"]["simulated_allowance"]["max_microunits"] = 9007199254740991
    add("exact-integer-maximum", value, "IN_LIMIT_PREVIEW", ELIGIBLE)
    value = copy.deepcopy(value)
    value["ledger"]["entries"] = [row(observed=1)]
    add("aggregate-overflow", value, "ARITHMETIC_BOUND")
    value = fixture(LABELS[3])
    value["request"]["count"] = 1000000
    value["policy"]["max_count"] = 1000000
    value["policy"]["simulated_allowance"]["max_count"] = 1000000
    add("exact-count-maximum", value, "IN_LIMIT_PREVIEW", ELIGIBLE)
    value = copy.deepcopy(value)
    value["ledger"]["entries"] = [row()]
    add("aggregate-count-overflow", value, "ARITHMETIC_BOUND")
    value = fixture()
    value["ledger"]["entries"] = [
        row(ref="syn-request-" + str(index), estimate=0, observed=0) for index in range(8)
    ]
    add("exact-row-cap", value, "IN_LIMIT_PREVIEW", ELIGIBLE)
    dense = copy.deepcopy(value)
    first = dense["classification_snapshot"]["evidence"][0]
    dense["classification_snapshot"]["evidence"] = [
        dict(first, evidence_ref="syn-evidence-" + str(index)) for index in range(8)
    ]
    add("both-eight-row-caps", rebind(dense), "IN_LIMIT_PREVIEW", ELIGIBLE)
    value = copy.deepcopy(value)
    value["ledger"]["entries"].append(row(ref="syn-request-9", estimate=0, observed=0))
    add("row-cap-plus-one", value, "MALFORMED_INPUT")
    for key, wrong in (("count", True), ("count", 0), ("count", 1.0),
                       ("estimated_microunits", -1), ("estimated_microunits", 2.0),
                       ("request_ref", "fictional-nonsynthetic-reference")):
        value = fixture()
        value["request"][key] = wrong
        add("malformed-" + key + "-" + str(wrong), value, "MALFORMED_INPUT")
    value = fixture()
    del value["policy"]["max_count"]
    add("missing-limit", value, "MALFORMED_INPUT")
    value = fixture()
    value["mode"] = "LIVE"
    add("live-mode-refused", value, "MALFORMED_INPUT")
    value = fixture()
    value["unrecognized_raw_field"] = "fictional-secret-like-decoy"
    add("unexpected-raw-field", value, "MALFORMED_INPUT")
    add("malformed-tick", fixture(), "MALFORMED_INPUT", tick=True)
    return cases


def verify_controls():
    for name, value, tick, decision, reason, billing, status in controls():
        before = copy.deepcopy(value)
        result = MODEL.evaluate(value, tick=tick)
        need(outcome(result) == (decision, reason), name + " " + str(outcome(result)))
        if billing is not None:
            need(result["billing_class"] == billing, name + " class")
        if status is not None:
            need(result["availability_status"] == status, name + " status")
        if reason == "MALFORMED_INPUT":
            need(result["input_sha256"] is None and result["scope_sha256"] is None, "unbound")
        else:
            need(result["evaluated_at"] == tick and
                 result["input_sha256"] == literal_digest({"snapshot": value, "tick": tick}),
                 name + " receipt binding")
        need(result["classification_not_authorization"] is True and before == value, name)
    return len(controls())


def fault_controls():
    # Actual errors fail closed without exposing the supplied fictional raw canary.
    canary = "synthetic-do-not-render-failure"
    value = fixture()
    with patch.object(MODEL, "load_classifier", side_effect=RuntimeError(canary)):
        result = MODEL.evaluate(value, tick=1099)
        need(outcome(result) == (HOLD, "CLASSIFIER_UNAVAILABLE"), "classifier exception")
        need(canary not in json.dumps(result) and result["input_sha256"] is None, "error receipt")
    with patch.object(MODEL, "projection", side_effect=RuntimeError(canary)):
        result = MODEL.evaluate(value, tick=1099)
        need(outcome(result) == (HOLD, "EVALUATOR_ERROR"), "evaluator exception")
        need(canary not in json.dumps(result) and result["projection"] is None, "partial receipt")
    raw = MODEL.CLASSIFIER_SRC.read_bytes().replace(b"\r\n", b"\n")
    need(MODEL.canonical_source(raw, MODEL.CLASSIFIER_SHA) == raw, "LF pin")
    need(MODEL.canonical_source(raw.replace(b"\n", b"\r\n"), MODEL.CLASSIFIER_SHA) == raw,
         "CRLF pin")
    for bad in (raw + b"\n", raw.replace(b"\n", b"\r\n", 1), raw + b"\r"):
        try:
            MODEL.canonical_source(bad, MODEL.CLASSIFIER_SHA)
        except ValueError:
            pass
        else:
            raise AssertionError("source drift")
    # Unsupported Python objects cannot run arbitrary comparison hooks;
    # cyclic/oversized containers have no accepted digest or partial receipt.
    class Poison:
        touched = False
        def __eq__(self, _):
            self.touched = True
            raise AssertionError("unexpected comparison")

    poison = Poison()
    malformed = fixture()
    malformed["mode"] = poison
    need(outcome(MODEL.evaluate(malformed, tick=1099)) == (HOLD, "MALFORMED_INPUT")
         and not poison.touched, "object primitive fence")
    cycle = []
    cycle.append(cycle)
    malformed = fixture()
    malformed["extra"] = cycle
    need(outcome(MODEL.evaluate(malformed, tick=1099)) == (HOLD, "MALFORMED_INPUT"),
         "cyclic fixture")
    malformed = fixture()
    malformed["extra"] = ["fictional-decoy"] * 33
    need(outcome(MODEL.evaluate(malformed, tick=1099)) == (HOLD, "MALFORMED_INPUT"),
         "container cap")
    return 10


def mutations():
    src = SOURCE.read_text(encoding="utf-8")
    cases = {item[0]: item for item in controls()}
    changes = (
        ("stale-as-of", "dict(original, as_of=tick,",
         'dict(original, as_of=original["as_of"],', "expiry-old-receipt-replay", ELIGIBLE),
        ("policy-revision", 'if scope_value["policy_revision"] != REVISION:', "if False:",
         "policy-revision", ELIGIBLE),
        ("scope", 'if policy["scope"] != scope_value or ledger["scope"] != scope_value:',
         "if False:", "policy-scope", ELIGIBLE),
        ("context", 'if original["context"] != scope_value["context"]:', "if False:",
         "context-generation", ELIGIBLE),
        ("policy-expiry", 'value["valid_from"] <= tick < value["expires_at"]',
         'value["valid_from"] <= tick <= value["expires_at"]', "policy-expiry", ELIGIBLE),
        ("ledger-day", 'if ledger["day"] != tick // DAY_SECONDS:', "if False:",
         "utc-day-boundary", ELIGIBLE),
        ("ledger-revision", 'if ledger["revision"] != request["expected_ledger_revision"]:',
         "if False:", "ledger-revision", ELIGIBLE),
        ("ledger-status", 'if ledger["status"] != "COMPLETE":', "if False:",
         "ledger-unavailable", ELIGIBLE),
        ("prior-receipt", 'if canonical(prior) != canonical(value["original_receipt"]):',
         "if False:", "forged-prior", ELIGIBLE),
        ("original-unknown", 'if prior["billing_class"] == "UNKNOWN":',
         "if False:", "unknown-original", ELIGIBLE),
        ("free-only", 'if metered and policy["mode"] != "METERED_PREVIEW":',
         "if False:", "free-only-PROMOTIONAL_CREDIT", ELIGIBLE),
        ("allowance-class", 'or allowance["billing_class"] != billing or ',
         "or ", "allowance-class", ELIGIBLE),
        ("allowance-expiry", 'or not interval(allowance, tick)', "or False",
         "allowance-expires_at", ELIGIBLE),
        ("non-success", 'and current["availability_status"] != "OBSERVED_SUCCESS_RESPONSE"):',
         "and False):", "observation-429", ELIGIBLE),
        ("unknown-estimate", 'return verdict(out, "ESTIMATE_UNKNOWN")',
         'request = dict(request, estimated_microunits=0)', "unknown-estimate", ELIGIBLE),
        ("free-estimate", 'if not metered and request["estimated_microunits"] != 0:',
         "if False:", "nonzero-free", ELIGIBLE),
        ("free-ledger", 'if not metered and totals["observed_microunits"] + '
         'totals["pending_estimate_microunits"] > 0:',
         "if False:", "unexpected-free-ledger-cost", ELIGIBLE),
        ("count-off-by-one", 'if totals["projected_count"] > policy["max_count"]:',
         'if totals["projected_count"] > policy["max_count"] + 1:',
         "count-plus-one", ELIGIBLE),
        ("cost-off-by-one", 'if totals["projected_microunits"] > policy["max_microunits"]:',
         'if totals["projected_microunits"] > policy["max_microunits"] + 1:',
         "cost-plus-one", ELIGIBLE),
        ("allowance-cap", 'or totals["projected_microunits"] > allowance["max_microunits"]',
         "or False", "allowance-limit", ELIGIBLE),
        ("allowance-count", 'totals["projected_count"] > allowance["max_count"]',
         "False", "allowance-count-limit", ELIGIBLE),
        ("row-cap", 'len(value["entries"]) <= MAX_ROWS',
         "True", "row-cap-plus-one", ELIGIBLE),
        ("duplicate", 'if ref in seen or ref == request["request_ref"]:',
         "if False:", "duplicate-request", ELIGIBLE),
        ("double-count", 'observed += row["observed_microunits"]',
         'observed += row["observed_microunits"] + (row["estimated_microunits"] or 0)',
         "exact-budget-count-and-cost", DENY),
    )
    for name, old, new, case, wrong in changes:
        need(src.count(old) == 1, "mutation anchor " + name)
        module = types.ModuleType("cost_mutant")
        # The source pin has already been verified in the actual model.
        module.__file__ = str(SOURCE)
        exec(compile(src.replace(old, new, 1), "<synthetic cost mutant>", "exec"), module.__dict__)
        _, value, tick, decision, _, _, _ = cases[case]
        actual = module.evaluate(copy.deepcopy(value), tick=tick)
        need(wrong != decision and actual["decision"] == wrong, "mutation " + name)
    # Direct dependency mutation on an in-memory copy, never altering the
    # accepted classifier file. Exact t=1100 + HTTP 200 must remain HOLD.
    raw = MODEL.canonical_source(MODEL.CLASSIFIER_SRC.read_bytes(), MODEL.CLASSIFIER_SHA)
    old = b'value["as_of"] < row["expires_at"]'
    need(raw.count(old) == 1, "dependency mutation anchor")
    mutant = types.ModuleType("inclusive_classifier")
    exec(compile(raw.replace(old, b'value["as_of"] <= row["expires_at"]', 1),
                 "<synthetic classifier mutant>", "exec"), mutant.__dict__)
    _, value, tick, _, _, _, _ = cases["expiry-fresh-http200"]
    with patch.object(MODEL, "load_classifier", return_value=mutant):
        need(MODEL.evaluate(value, tick=tick)["decision"] == ELIGIBLE, "inclusive expiry mutant")
    return len(changes) + 1


def main():
    results = worlds() | arithmetic_worlds() | transitions()
    need(results["worlds"] == 1280 and results["admitted"] > 0, "nonvacuity")
    need(all(results[k] == 0 for k in (
        "FP", "FN", "wrong_decision", "wrong_reason", "accounting_violations",
        "arithmetic_FP", "arithmetic_FN", "arithmetic_wrong_reason", "transition_violations",
    )), "oracle " + str(results))
    results.update(reason_controls=verify_controls(), fault_controls=fault_controls(),
                   source_mutants_killed=mutations(), actual_provider_calls=0,
                   classification_not_authorization=True)
    print(json.dumps(results, sort_keys=True))


if __name__ == "__main__":
    main()
