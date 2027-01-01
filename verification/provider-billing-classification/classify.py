"""Inert synthetic policy classifier. No actual credential, provider, or writer integration."""

import hashlib
import json
import re
import sys

REVISION = "provider-billing-v1"
MODE = "SYNTHETIC_OFFLINE"
MAX_EVIDENCE_AGE = 86400
MAX_UTC = 253402300799
MAX_INPUT_BYTES = 65536
MAX_RECORDS = 8
SOURCES = {
    "LOCAL": "LOCAL_EXECUTION_REVIEW",
    "FREE_TIER": "PROVIDER_FREE_TIER_APPLICABILITY_REVIEW",
    "PROMOTIONAL_CREDIT": "PROVIDER_PROMOTIONAL_CREDIT_APPLICABILITY_REVIEW",
    "PAID": "PROVIDER_METERED_BILLING_APPLICABILITY_REVIEW",
    "UNKNOWN": "INCONCLUSIVE",
}


def exact(value, fields):
    return type(value) is dict and set(value) == set(fields.split())


def matches(value, pattern):
    return type(value) is str and re.fullmatch(pattern, value) is not None


def synthetic_ref(value):
    return matches(value, r"syn-[a-z0-9][a-z0-9._-]{0,47}")


def digest_text(value):
    return matches(value, r"[a-f0-9]{64}")


def integer(value, lower, upper):
    return type(value) is int and lower <= value <= upper


def utc(value):
    return integer(value, 0, MAX_UTC)


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(data.encode("ascii")).hexdigest()


def context(value):
    if not exact(value, "kind provider model credential_ref account_ref "
                 "project_ref endpoint_ref generation"):
        return False
    if not (synthetic_ref(value["provider"]) and synthetic_ref(value["model"])
            and synthetic_ref(value["endpoint_ref"])
            and integer(value["generation"], 1, 9007199254740991)):
        return False
    if value["kind"] == "LOCAL":
        return all(value[key] is None for key in ("credential_ref", "account_ref", "project_ref"))
    return (value["kind"] == "REMOTE" and synthetic_ref(value["credential_ref"])
            and synthetic_ref(value["account_ref"]) and synthetic_ref(value["project_ref"]))


def evidence_shape(value):
    return (
        exact(value, "evidence_ref context claim source review_status policy_revision "
              "reviewed_at valid_from expires_at")
        and synthetic_ref(value["evidence_ref"])
        and context(value["context"])
        and type(value["claim"]) is str and value["claim"] in SOURCES
        and value["source"] in tuple(SOURCES.values())
        and value["review_status"] in ("VERIFIED", "UNVERIFIED")
        and matches(value["policy_revision"], r"provider-billing-v[1-9][0-9]{0,3}")
        and all(utc(value[key]) for key in ("reviewed_at", "valid_from", "expires_at"))
    )


def observation_shape(value):
    if value is None:
        return True
    return (
        exact(value, "context observed_at kind http_status")
        and context(value["context"]) and utc(value["observed_at"])
        and ((value["kind"] == "TIMEOUT" and value["http_status"] is None)
             or (value["kind"] == "HTTP_RESPONSE" and integer(value["http_status"], 100, 599)))
    )


def request_shape(value):
    return (
        exact(value, "schema_version mode policy_revision as_of context evidence "
              "trusted_review_digests availability_observation")
        and type(value["schema_version"]) is int and value["schema_version"] == 1
        and value["mode"] == MODE and value["policy_revision"] == REVISION
        and utc(value["as_of"]) and context(value["context"])
        and type(value["evidence"]) is list and len(value["evidence"]) <= MAX_RECORDS
        and all(evidence_shape(row) for row in value["evidence"])
        and type(value["trusted_review_digests"]) is list
        and len(value["trusted_review_digests"]) <= MAX_RECORDS
        and all(digest_text(item) for item in value["trusted_review_digests"])
        and len(set(value["trusted_review_digests"])) == len(value["trusted_review_digests"])
        and observation_shape(value["availability_observation"])
    )


def availability(value):
    observation = value["availability_observation"]
    if (observation is None or observation["context"] != value["context"]
            or not 0 <= value["as_of"] - observation["observed_at"] < MAX_EVIDENCE_AGE):
        return "UNKNOWN"
    if observation["kind"] == "TIMEOUT":
        return "OBSERVED_TIMEOUT"
    if 200 <= observation["http_status"] < 300:
        return "OBSERVED_SUCCESS_RESPONSE"
    return "OBSERVED_NON_SUCCESS_RESPONSE"


def reason(value):
    rows = value["evidence"]
    trusted = set(value["trusted_review_digests"])
    if not rows:
        return "EVIDENCE_SET_MISMATCH" if trusted else "NO_EVIDENCE"
    if len({row["evidence_ref"] for row in rows}) != len(rows):
        return "DUPLICATE_EVIDENCE"
    if any(row["review_status"] != "VERIFIED" for row in rows):
        return "UNTRUSTED_EVIDENCE"
    if {digest(row) for row in rows} != trusted:
        return "EVIDENCE_SET_MISMATCH"
    if any(row["context"] != value["context"] for row in rows):
        return "CONTEXT_MISMATCH"
    if any(row["policy_revision"] != REVISION for row in rows):
        return "POLICY_MISMATCH"
    if any(not (
        row["reviewed_at"] <= row["valid_from"] <= value["as_of"] < row["expires_at"]
        <= row["reviewed_at"] + MAX_EVIDENCE_AGE
    ) for row in rows):
        return "STALE_OR_FUTURE"
    if any(row["claim"] == "UNKNOWN" for row in rows):
        return "INCONCLUSIVE_EVIDENCE"
    if any(row["source"] != SOURCES[row["claim"]] for row in rows):
        return "SOURCE_CLASS_MISMATCH"
    if any((row["claim"] == "LOCAL") != (value["context"]["kind"] == "LOCAL") for row in rows):
        return "CLASS_CONTEXT_MISMATCH"
    if len({row["claim"] for row in rows}) != 1:
        return "CONFLICTING_EVIDENCE"
    return "EVIDENCED_CLASS"


def classify(value):
    # The synthetic trust digest set is NOT a signature, identity, or permission.
    # Nothing here has a live entry point or accesses provider/account data.
    outcome = {
        "schema_version": 1, "mode": MODE, "policy_revision": REVISION,
        "billing_class": "UNKNOWN", "reason": "MALFORMED_INPUT",
        "availability_status": "UNKNOWN", "context_sha256": None, "input_sha256": None,
        "classification_not_authorization": True,
    }
    if not request_shape(value):
        return outcome
    outcome.update(context_sha256=digest(value["context"]), input_sha256=digest(value),
                   availability_status=availability(value), reason=reason(value))
    if outcome["reason"] == "EVIDENCED_CLASS":
        outcome["billing_class"] = value["evidence"][0]["claim"]
    return outcome


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_key")
        result[key] = value
    return result


def invalid_constant(_):
    raise ValueError("invalid_constant")


def parse(raw):
    if len(raw) > MAX_INPUT_BYTES:
        return None
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                          parse_constant=invalid_constant)
    except (ValueError, RecursionError):
        return None


def main():
    # Standard input only; no provider adapters, files of real identifiers,
    # environment, clock, network, database, or request authority.
    value = parse(sys.stdin.buffer.read(MAX_INPUT_BYTES + 1))
    print(json.dumps(classify(value), sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
