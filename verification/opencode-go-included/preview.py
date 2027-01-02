"""Fictional subscription/allowance evidence preview. No runtime or request authority."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal

MODE = "SYNTHETIC_GO_INCLUDED_PREVIEW"
POLICY = "syn-go-included-v1"
MAX_UTC = 253402300799
MAX_GENERATION = 9007199254740991
# Arbitrary conservative fixture bounds, NOT provider limit or TTL claims.
ENTITLEMENT_MAX_AGE = 600
QUOTA_MAX_AGE = 60
OBSERVATION_MAX_AGE = 600
MAX_AMOUNT = Decimal("1000000")
SCOPE_FIELDS = frozenset(
    "workspace_ref principal_ref credential_ref credential_generation harness_ref "
    "harness_revision route endpoint_ref requested_model canonical_model alias_revision".split()
)
QUOTA_SCOPE_FIELDS = frozenset(
    "workspace_ref principal_ref credential_ref credential_generation route".split()
)
CLAIMS = frozenset(
    {"SUBSCRIPTION_INCLUDED", "FREE_TIER", "PROMOTIONAL_CREDIT", "PAID", "UNKNOWN"}
)
BILLING_SOURCES = frozenset({"go", "go-plus", "free", "balance", "byok", "unknown"})


def exact(value, fields):
    return type(value) is dict and set(value) == set(fields)


def enum(value, values):
    return type(value) is str and value in values


def integer(value, lower, upper):
    return type(value) is int and lower <= value <= upper


def utc(value):
    return integer(value, 0, MAX_UTC)


def ref(value):
    return type(value) is str and re.fullmatch(r"syn-[a-z0-9][a-z0-9._-]{0,47}", value) is not None


def digest_text(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    ).hexdigest()


def amount(value):
    """Strict bounded nonnegative decimal USD literal or unknown; no float coercion."""
    if value is None:
        return True
    return (
        type(value) is str
        and re.fullmatch(r"(?:0|[1-9][0-9]{0,6})(?:\.[0-9]{1,8})?", value) is not None
        and Decimal(value) <= MAX_AMOUNT
    )


def scope_shape(value):
    return (
        exact(value, SCOPE_FIELDS)
        and integer(value["credential_generation"], 1, MAX_GENERATION)
        and enum(value["route"], {"GO", "CONSOLE", "OTHER"})
        and all(ref(value[key]) for key in SCOPE_FIELDS - {"credential_generation", "route"})
    )


def quota_scope(scope):
    # One shared allowance principal; never invent independent capacity by alias.
    return {key: scope[key] for key in sorted(QUOTA_SCOPE_FIELDS)}


def quota_scope_shape(value):
    return (
        exact(value, QUOTA_SCOPE_FIELDS)
        and integer(value["credential_generation"], 1, MAX_GENERATION)
        and enum(value["route"], {"GO", "CONSOLE", "OTHER"})
        and all(ref(value[key]) for key in QUOTA_SCOPE_FIELDS - {"credential_generation", "route"})
    )


def entitlement_shape(value):
    return (
        exact(value, "scope funding_claim plan principal_kind review_state use_balance "
              "reviewed_at valid_from expires_at policy_revision".split())
        and scope_shape(value["scope"])
        and enum(value["funding_claim"], CLAIMS)
        and enum(value["plan"], {"GO", "GO_PLUS", "GO_TEAMS", "NONE", "UNKNOWN"})
        and enum(value["principal_kind"], {"MEMBER", "SERVICE", "UNKNOWN"})
        and enum(value["review_state"], {"VERIFIED", "UNVERIFIED"})
        and (type(value["use_balance"]) is bool or value["use_balance"] is None)
        and all(utc(value[key]) for key in ("reviewed_at", "valid_from", "expires_at"))
        and enum(value["policy_revision"], {POLICY})
    )


def meter_shape(value):
    return (
        exact(value, {"status", "percent", "resets_at"})
        and enum(value["status"], {"ok", "rate-limited"})
        and integer(value["percent"], 0, 100)
        and utc(value["resets_at"])
    )


def quota_shape(value):
    return (
        exact(value, {"scope", "observed_at", "expires_at", "rolling", "weekly", "monthly"})
        and quota_scope_shape(value["scope"])
        and utc(value["observed_at"])
        and utc(value["expires_at"])
        and all(meter_shape(value[name]) for name in ("rolling", "weekly", "monthly"))
    )


def observation_shape(value):
    return (
        exact(value, {"scope", "observed_at", "billing_source", "balance_debit", "list_cost",
                      "allowance"})
        and scope_shape(value["scope"])
        and utc(value["observed_at"])
        and enum(value["billing_source"], BILLING_SOURCES)
        and all(amount(value[key]) for key in ("balance_debit", "list_cost", "allowance"))
    )


def request_shape(value):
    return (
        exact(value, {"schema_version", "mode", "policy_revision", "as_of", "scope",
                      "entitlement", "trusted_entitlement_sha256", "quota",
                      "trusted_quota_sha256", "estimate_balance_debit", "estimate_allowance",
                      "observation"})
        and type(value["schema_version"]) is int and value["schema_version"] == 1
        and enum(value["mode"], {MODE})
        and enum(value["policy_revision"], {POLICY})
        and utc(value["as_of"])
        and scope_shape(value["scope"])
        and (value["entitlement"] is None or entitlement_shape(value["entitlement"]))
        and (value["trusted_entitlement_sha256"] is None
             or digest_text(value["trusted_entitlement_sha256"]))
        and (value["quota"] is None or quota_shape(value["quota"]))
        and (value["trusted_quota_sha256"] is None
             or digest_text(value["trusted_quota_sha256"]))
        and amount(value["estimate_balance_debit"])
        and amount(value["estimate_allowance"])
        and (value["observation"] is None or observation_shape(value["observation"]))
    )


def preview(value):
    """Only mathematical fixture admission. No provider, budget, config, or actuation."""
    out = {
        "schema_version": 1, "mode": MODE, "policy_revision": POLICY,
        "decision": "HOLD", "reason": "MALFORMED_INPUT",
        "funding_claim": "UNKNOWN", "scope_sha256": None, "input_sha256": None,
        "quota_scope_sha256": None, "synthetic_observed_source": "unknown",
        "synthetic_observed_balance_debit": None, "synthetic_observed_list_cost": None,
        "synthetic_observed_allowance": None,
        "settlement": "UNKNOWN", "actual_route": "HOLD", "enrollment_authority": "NONE",
    }

    def hold(reason):
        out["reason"] = reason
        return out

    if not request_shape(value):
        return out
    scope = value["scope"]
    now = value["as_of"]
    out.update(scope_sha256=digest(scope), input_sha256=digest(value),
               quota_scope_sha256=digest(quota_scope(scope)))
    entitlement = value["entitlement"]
    if entitlement is None:
        return hold("ENTITLEMENT_MISSING")
    if entitlement["scope"] != scope:
        return hold("ENTITLEMENT_SCOPE_MISMATCH")
    if digest(entitlement) != value["trusted_entitlement_sha256"]:
        return hold("ENTITLEMENT_UNTRUSTED")
    if entitlement["review_state"] != "VERIFIED":
        return hold("ENTITLEMENT_UNVERIFIED")
    if not (entitlement["reviewed_at"] <= entitlement["valid_from"] <= now
            < entitlement["expires_at"]
            <= entitlement["reviewed_at"] + ENTITLEMENT_MAX_AGE):
        return hold("ENTITLEMENT_STALE_OR_FUTURE")
    out["funding_claim"] = entitlement["funding_claim"]
    if out["funding_claim"] != "SUBSCRIPTION_INCLUDED":
        return hold("FUNDING_OUT_OF_SCOPE")
    if scope["route"] != "GO":
        return hold("ROUTE_OUT_OF_SCOPE")
    # Teams is conservatively unmodeled, and unknown principal never admits.
    if entitlement["plan"] not in {"GO", "GO_PLUS"} or entitlement["principal_kind"] not in {
        "MEMBER", "SERVICE"
    }:
        return hold("PLAN_OR_PRINCIPAL_UNSUPPORTED")
    if entitlement["use_balance"] is not False:
        return hold("OVERAGE_NOT_CONFIRMED_OFF")
    quota = value["quota"]
    if quota is None:
        return hold("QUOTA_MISSING")
    if quota["scope"] != quota_scope(scope):
        return hold("QUOTA_SCOPE_MISMATCH")
    if digest(quota) != value["trusted_quota_sha256"]:
        return hold("QUOTA_UNTRUSTED")
    quota_tick = quota["observed_at"]
    if not quota_tick <= now < quota["expires_at"] <= quota_tick + QUOTA_MAX_AGE:
        return hold("QUOTA_STALE_OR_FUTURE")
    for name in ("rolling", "weekly", "monthly"):
        meter = quota[name]
        if not (now < meter["resets_at"]):
            return hold("QUOTA_RESET_UNKNOWN")
        if (meter["status"] == "rate-limited") != (meter["percent"] == 100):
            return hold("QUOTA_CONTRADICTORY")
        if meter["percent"] == 100:
            return hold("QUOTA_EXHAUSTED")
    # These are fictional estimates, not an allowance reservation or proof of
    # sufficient marginal capacity. Missing and observed zero remain distinct.
    debit = value["estimate_balance_debit"]
    allowance = value["estimate_allowance"]
    if debit is None or allowance is None:
        return hold("ESTIMATE_UNKNOWN")
    if Decimal(debit) != 0:
        return hold("NONZERO_ESTIMATED_DEBIT")
    if Decimal(allowance) <= 0:
        return hold("ALLOWANCE_NOT_POSITIVE")

    observation = value["observation"]
    if observation is not None:
        if observation["scope"] != scope:
            return hold("OBSERVATION_SCOPE_MISMATCH")
        if not 0 <= now - observation["observed_at"] < OBSERVATION_MAX_AGE:
            return hold("OBSERVATION_STALE_OR_FUTURE")
        out.update(
            synthetic_observed_source=observation["billing_source"],
            synthetic_observed_balance_debit=observation["balance_debit"],
            synthetic_observed_list_cost=observation["list_cost"],
            synthetic_observed_allowance=observation["allowance"],
        )
        expected_source = "go" if entitlement["plan"] == "GO" else "go-plus"
        if observation["billing_source"] != expected_source:
            return hold("OBSERVED_FUNDING_CONFLICT")
        if observation["balance_debit"] is None:
            return hold("OBSERVED_DEBIT_UNKNOWN")
        if Decimal(observation["balance_debit"]) != 0:
            return hold("OBSERVED_NONZERO_DEBIT")
        if observation["allowance"] is None:
            return hold("OBSERVED_ALLOWANCE_UNKNOWN")
    out.update(decision="INCLUDED_PREVIEW", reason="FICTIONAL_INCLUDED_ONLY")
    return out
