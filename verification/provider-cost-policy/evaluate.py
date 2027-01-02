"""Inert cost-policy recommendation over fabricated inputs. No live authority."""

import hashlib
import json
import re
import types
from functools import lru_cache
from pathlib import Path

MODE = "SYNTHETIC_COST_PREVIEW"
REVISION = "provider-cost-v1"
MAX_UTC = 253402300799
DAY_SECONDS = 86400
MAX_COUNT = 1_000_000
MAX_AMOUNT = 9007199254740991
MAX_ROWS = 8
CLASSIFIER_SRC = Path(__file__).resolve().parents[1] / "provider-billing-classification/classify.py"
CLASSIFIER_SHA = "0110e20647e5c80b56862c94e335307698faeedfdddac3e87546345916ed3742"
CLASSES = ("LOCAL", "FREE_TIER", "PROMOTIONAL_CREDIT", "PAID", "UNKNOWN")
STATUSES = ("UNKNOWN", "OBSERVED_SUCCESS_RESPONSE", "OBSERVED_NON_SUCCESS_RESPONSE",
            "OBSERVED_TIMEOUT")
CLASS_REASONS = (
    "EVIDENCED_CLASS", "MALFORMED_INPUT", "NO_EVIDENCE", "UNTRUSTED_EVIDENCE",
    "EVIDENCE_SET_MISMATCH", "DUPLICATE_EVIDENCE", "CONTEXT_MISMATCH", "POLICY_MISMATCH",
    "STALE_OR_FUTURE", "INCONCLUSIVE_EVIDENCE", "SOURCE_CLASS_MISMATCH",
    "CLASS_CONTEXT_MISMATCH", "CONFLICTING_EVIDENCE",
)


def canonical_source(raw, expected):
    # Admit canonical LF bytes or ordinary complete uniform CRLF conversion.
    if b"\r\n" in raw:
        if raw.count(b"\r\n") != raw.count(b"\n"):
            raise ValueError("mixed_source")
        raw = raw.replace(b"\r\n", b"\n")
    if b"\r" in raw or hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("source_drift")
    return raw


@lru_cache(maxsize=1)
def load_classifier():
    raw = canonical_source(CLASSIFIER_SRC.read_bytes(), CLASSIFIER_SHA)
    module = types.ModuleType("pinned_synthetic_classifier")
    exec(compile(raw, "<pinned synthetic classifier>", "exec"), module.__dict__)
    return module


def exact(value, fields):
    return type(value) is dict and set(value) == set(fields.split())


def integer(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def utc(value):
    return integer(value, 0, MAX_UTC)


def count(value, lo=0):
    return integer(value, lo, MAX_COUNT)


def amount(value):
    return integer(value, 0, MAX_AMOUNT)


def optional_amount(value):
    return value is None or amount(value)


def synthetic_ref(value):
    return type(value) is str and re.fullmatch(r"syn-[a-z0-9][a-z0-9._-]{0,47}", value) is not None


def digest_text(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest(value):
    return hashlib.sha256(canonical(value).encode("ascii")).hexdigest()


def scope(value, model):
    return (
        exact(value, "task_ref context policy_revision")
        and synthetic_ref(value["task_ref"])
        and model.context(value["context"])
        and type(value["policy_revision"]) is str
        and re.fullmatch(r"provider-cost-v[1-9][0-9]{0,3}", value["policy_revision"]) is not None
    )


def day(value):
    return integer(value, 0, MAX_UTC // DAY_SECONDS)


def request_shape(value, model):
    return (
        exact(value, "scope request_ref expected_ledger_revision count estimated_microunits")
        and scope(value["scope"], model)
        and synthetic_ref(value["request_ref"])
        and synthetic_ref(value["expected_ledger_revision"])
        and count(value["count"], 1)
        and optional_amount(value["estimated_microunits"])
    )


def allowance_shape(value, model):
    return value is None or (
        exact(value, "scope billing_class day valid_from expires_at max_count max_microunits")
        and scope(value["scope"], model)
        and value["billing_class"] in ("PAID", "PROMOTIONAL_CREDIT")
        and day(value["day"]) and utc(value["valid_from"]) and utc(value["expires_at"])
        and count(value["max_count"]) and amount(value["max_microunits"])
    )


def policy_shape(value, model):
    return (
        exact(value, "scope mode valid_from expires_at max_count max_microunits "
              "simulated_allowance")
        and scope(value["scope"], model)
        and value["mode"] in ("FREE_ONLY", "METERED_PREVIEW")
        and utc(value["valid_from"]) and utc(value["expires_at"])
        and count(value["max_count"]) and amount(value["max_microunits"])
        and allowance_shape(value["simulated_allowance"], model)
    )


def row_shape(value):
    return (
        exact(value, "request_ref count state estimated_microunits observed_microunits")
        and synthetic_ref(value["request_ref"]) and count(value["count"], 1)
        and value["state"] in ("OBSERVED", "PENDING_ESTIMATE", "AMBIGUOUS")
        and optional_amount(value["estimated_microunits"])
        and optional_amount(value["observed_microunits"])
    )


def ledger_shape(value, model):
    return (
        exact(value, "scope revision day status entries")
        and scope(value["scope"], model)
        and synthetic_ref(value["revision"]) and day(value["day"])
        and value["status"] in ("COMPLETE", "UNAVAILABLE", "AMBIGUOUS")
        and type(value["entries"]) is list and len(value["entries"]) <= MAX_ROWS
        and all(row_shape(row) for row in value["entries"])
    )


def receipt_shape(value):
    # Exact canonical equality below additionally authenticates the original
    # receipt against the pinned synthetic classifier, not a provider.
    return (
        exact(value, "schema_version mode policy_revision billing_class reason availability_status "
              "context_sha256 input_sha256 classification_not_authorization")
        and type(value["schema_version"]) is int and value["schema_version"] == 1
        and value["mode"] == "SYNTHETIC_OFFLINE"
        and value["policy_revision"] == "provider-billing-v1"
        and value["billing_class"] in CLASSES
        and value["reason"] in CLASS_REASONS
        and value["availability_status"] in STATUSES
        and all(value[key] is None or digest_text(value[key])
                for key in ("context_sha256", "input_sha256"))
        and value["classification_not_authorization"] is True
    )


def snapshot_shape(value, model):
    return (
        exact(value, "schema_version mode request policy ledger classification_snapshot "
              "original_receipt latest_observation")
        and type(value["schema_version"]) is int and value["schema_version"] == 1
        and value["mode"] == MODE
        and request_shape(value["request"], model) and policy_shape(value["policy"], model)
        and ledger_shape(value["ledger"], model)
        and model.request_shape(value["classification_snapshot"])
        and receipt_shape(value["original_receipt"])
        and model.observation_shape(value["latest_observation"])
    )


def interval(value, tick):
    return value["valid_from"] <= tick < value["expires_at"] <= value["valid_from"] + DAY_SECONDS


def blank(reason="MALFORMED_INPUT"):
    return {
        "schema_version": 1, "mode": MODE, "policy_revision": REVISION,
        "decision": "HOLD", "reason": reason, "billing_class": "UNKNOWN",
        "availability_status": "UNKNOWN", "evaluated_at": None, "scope_sha256": None,
        "input_sha256": None, "classification_input_sha256": None, "projection": None,
        "classification_not_authorization": True,
    }


def verdict(out, reason, decision="HOLD"):
    return dict(out, reason=reason, decision=decision)


def projection(request, entries):
    # Pure observation of a supplied fictional accounting snapshot; never
    # reserve, write, settle, retry, execute, or mutate any row.
    observed = pending = before_count = 0
    seen = set()
    for row in entries:
        ref = row["request_ref"]
        if ref in seen or ref == request["request_ref"]:
            return None, "DUPLICATE_ACCOUNTING"
        seen.add(ref)
        before_count += row["count"]
        if row["state"] == "OBSERVED" and row["observed_microunits"] is not None:
            # Historical forecast and observed amount are alternatives, not sums.
            observed += row["observed_microunits"]
        elif (row["state"] == "PENDING_ESTIMATE" and row["observed_microunits"] is None
              and row["estimated_microunits"] is not None):
            pending += row["estimated_microunits"]
        else:
            return None, "ACCOUNTING_ROW_UNCERTAIN"
    total_count = before_count + request["count"]
    total_amount = observed + pending + request["estimated_microunits"]
    if not count(total_count) or not amount(total_amount):
        return None, "ARITHMETIC_BOUND"
    return {
        "prior_count": before_count, "observed_microunits": observed,
        "pending_estimate_microunits": pending, "request_count": request["count"],
        "request_estimate_microunits": request["estimated_microunits"],
        "projected_count": total_count, "projected_microunits": total_amount,
    }, None


def json_primitives(value):
    # Only inert exact JSON-native fixture primitives, bounded before any
    # nested equality, hashing or formatting. No caller-defined object hooks.
    stack = [(value, 0)]
    nodes = 0
    while stack:
        item, depth = stack.pop()
        nodes += 1
        if depth > 8 or nodes > 1024:
            return False
        kind = type(item)
        if kind is dict:
            if len(item) > 32 or any(type(key) is not str or len(key) > 128 for key in item):
                return False
            stack.extend((child, depth + 1) for child in item.values())
        elif kind is list:
            if len(item) > 32:
                return False
            stack.extend((child, depth + 1) for child in item)
        elif kind is str:
            if len(item) > 128:
                return False
        elif kind is int:
            if item.bit_length() > 54:
                return False
        elif item is not None and kind is not bool:
            return False
    return True


def evaluate(value, *, tick):
    """Return an inert recommendation at the separately injected fixture tick."""
    if not utc(tick) or not json_primitives(value):
        return blank()
    try:
        model = load_classifier()
    except Exception:
        return blank("CLASSIFIER_UNAVAILABLE")
    try:
        return evaluate_with_pinned_model(value, tick, model)
    except Exception:
        # No error string, requested identity, free fallback or partial receipt.
        return blank("EVALUATOR_ERROR")


def evaluate_with_pinned_model(value, tick, model):
    if not snapshot_shape(value, model):
        return blank()
    request, policy, ledger = (value[key] for key in ("request", "policy", "ledger"))
    scope_value = request["scope"]
    out = dict(blank(), evaluated_at=tick, scope_sha256=digest(scope_value),
               input_sha256=digest({"snapshot": value, "tick": tick}))
    original = value["classification_snapshot"]
    if scope_value["policy_revision"] != REVISION:
        return verdict(out, "POLICY_REVISION_MISMATCH")
    if policy["scope"] != scope_value or ledger["scope"] != scope_value:
        return verdict(out, "POLICY_SCOPE_MISMATCH")
    if original["context"] != scope_value["context"]:
        return verdict(out, "CLASSIFICATION_CONTEXT_MISMATCH")
    if not interval(policy, tick):
        return verdict(out, "POLICY_STALE_OR_FUTURE")
    if ledger["day"] != tick // DAY_SECONDS:
        return verdict(out, "ACCOUNTING_DAY_MISMATCH")
    if ledger["revision"] != request["expected_ledger_revision"]:
        return verdict(out, "ACCOUNTING_REVISION_MISMATCH")
    if ledger["status"] != "COMPLETE":
        return verdict(out, "ACCOUNTING_STATUS_UNCERTAIN")
    if original["as_of"] > tick:
        return verdict(out, "CLASSIFICATION_TIME_FUTURE")
    prior = model.classify(original)
    if canonical(prior) != canonical(value["original_receipt"]):
        return verdict(out, "CLASSIFICATION_RECEIPT_MISMATCH")
    # Even a genuine old synthetic receipt is not current eligibility.
    refreshed = dict(original, as_of=tick, availability_observation=value["latest_observation"])
    current = model.classify(refreshed)
    out.update(billing_class=current["billing_class"],
               availability_status=current["availability_status"],
               classification_input_sha256=current["input_sha256"])
    if current["billing_class"] == "UNKNOWN":
        return verdict(out, "BILLING_UNKNOWN")
    if prior["billing_class"] == "UNKNOWN":
        return verdict(out, "ORIGINAL_BILLING_UNKNOWN")
    billing = current["billing_class"]
    metered = billing in ("PAID", "PROMOTIONAL_CREDIT")
    allowance = policy["simulated_allowance"]
    if metered and policy["mode"] != "METERED_PREVIEW":
        return verdict(out, "FREE_ONLY_CLASS_EXCLUDED", "DENY")
    if metered and (
        allowance is None or allowance["scope"] != scope_value
        or allowance["billing_class"] != billing or allowance["day"] != ledger["day"]
        or not interval(allowance, tick)
    ):
        return verdict(out, "SIMULATED_ALLOWANCE_MISSING_OR_STALE")
    if (scope_value["context"]["kind"] == "REMOTE"
            and current["availability_status"] != "OBSERVED_SUCCESS_RESPONSE"):
        return verdict(out, "OBSERVATION_NOT_SUCCESS")
    if request["estimated_microunits"] is None:
        return verdict(out, "ESTIMATE_UNKNOWN")
    if not metered and request["estimated_microunits"] != 0:
        return verdict(out, "NONZERO_FREE_ESTIMATE", "DENY")
    totals, reason = projection(request, ledger["entries"])
    if reason is not None:
        return verdict(out, reason)
    out["projection"] = totals
    if not metered and totals["observed_microunits"] + totals["pending_estimate_microunits"] > 0:
        return verdict(out, "FREE_ACCOUNTING_CONFLICT")
    if totals["projected_count"] > policy["max_count"]:
        return verdict(out, "LIMIT_COUNT", "DENY")
    if totals["projected_microunits"] > policy["max_microunits"]:
        return verdict(out, "LIMIT_COST", "DENY")
    if metered and (
        totals["projected_count"] > allowance["max_count"]
        or totals["projected_microunits"] > allowance["max_microunits"]
    ):
        return verdict(out, "SIMULATED_ALLOWANCE_LIMIT", "DENY")
    return verdict(out, "IN_LIMIT_PREVIEW", "ELIGIBLE_PREVIEW")
