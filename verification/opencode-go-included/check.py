"""Independent bounded fixture oracle, semantic controls and actual omission mutants."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("fictional_included_preview", ROOT / "preview.py")
subject = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(subject)

NOW = 100000
CLASSES = ("SUBSCRIPTION_INCLUDED", "FREE_TIER", "PROMOTIONAL_CREDIT", "PAID", "UNKNOWN")


def need(value, message):
    if not value:
        raise RuntimeError(message)


def seal(value):
    # Independent implementation of the documented canonical JSON digest.
    encoded = json.dumps(value, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(encoded.encode("ascii")).hexdigest()


def reseal(value, ent=True, quota=True):
    for field, enabled in (("entitlement", ent), ("quota", quota)):
        if enabled:
            value["trusted_" + field + "_sha256"] = (
                seal(value[field]) if value[field] is not None else None
            )


def baseline(plan="GO"):
    scope = {
        "workspace_ref": "syn-workspace", "principal_ref": "syn-principal",
        "credential_ref": "syn-credential", "credential_generation": 1,
        "harness_ref": "syn-harness", "harness_revision": "syn-version",
        "route": "GO", "endpoint_ref": "syn-go-endpoint",
        "requested_model": "syn-model-alias", "canonical_model": "syn-model",
        "alias_revision": "syn-catalog-v1",
    }
    quota_identity = {
        "workspace_ref": "syn-workspace", "principal_ref": "syn-principal",
        "credential_ref": "syn-credential", "credential_generation": 1, "route": "GO",
    }
    result = {
        "schema_version": 1, "mode": "SYNTHETIC_GO_INCLUDED_PREVIEW",
        "policy_revision": "syn-go-included-v1", "as_of": NOW, "scope": scope,
        "entitlement": {
            "scope": copy.deepcopy(scope), "funding_claim": "SUBSCRIPTION_INCLUDED",
            "plan": plan, "principal_kind": "MEMBER", "review_state": "VERIFIED",
            "use_balance": False, "reviewed_at": NOW - 10, "valid_from": NOW - 5,
            "expires_at": NOW + 100, "policy_revision": "syn-go-included-v1",
        },
        "quota": {
            "scope": quota_identity, "observed_at": NOW - 5, "expires_at": NOW + 20,
            "rolling": {"status": "ok", "percent": 12, "resets_at": NOW + 1000},
            "weekly": {"status": "ok", "percent": 34, "resets_at": NOW + 2000},
            "monthly": {"status": "ok", "percent": 56, "resets_at": NOW + 3000},
        },
        "estimate_balance_debit": "0.00", "estimate_allowance": "0.001",
        "observation": None,
    }
    reseal(result)
    return result


def observed(value):
    return {
        "scope": copy.deepcopy(value["scope"]), "observed_at": NOW - 1,
        "billing_source": "go-plus" if value["entitlement"]["plan"] == "GO_PLUS" else "go",
        "balance_debit": "0.00000000", "list_cost": "0.05", "allowance": "0.001",
    }


def authority(out):
    need(out["actual_route"] == "HOLD", "actual route escaped HOLD")
    need(out["enrollment_authority"] == "NONE", "enrollment authority escaped NONE")
    need(out["settlement"] == "UNKNOWN", "settlement inferred")


def finite_oracle():
    # Literal admissible set, constructed from the requirement, not from subject
    # output. Positive axes enumerated independently; no model/endpoint calls.
    axes = (
        CLASSES, ("GO", "CONSOLE"), (False, True, None),
        ("current", "stale", "untrusted", "mismatch"),
        ("current", "exhausted", "missing", "contradictory", "stale"),
        ("zero", "missing", "nonzero", "allowance-zero"),
        ("none", "coherent", "conflict", "unknown-debit"),
        ("GO", "GO_PLUS", "GO_TEAMS"),
    )
    positive = {
        ("SUBSCRIPTION_INCLUDED", "GO", False, "current", "current", "zero", obs, plan)
        for obs in ("none", "coherent") for plan in ("GO", "GO_PLUS")
    }
    worlds = admits = fp = fn = 0
    for case in itertools.product(*axes):
        funding, route, balance, ent, quota, estimate, obs, plan = case
        x = baseline(plan)
        x["scope"]["route"] = route
        x["entitlement"]["scope"] = copy.deepcopy(x["scope"])
        x["entitlement"]["funding_claim"] = funding
        x["entitlement"]["use_balance"] = balance
        x["quota"]["scope"]["route"] = route
        if ent == "stale":
            x["entitlement"]["expires_at"] = NOW
        if ent == "mismatch":
            x["entitlement"]["scope"]["alias_revision"] = "syn-other-catalog"
        if quota == "exhausted":
            x["quota"]["weekly"].update(status="rate-limited", percent=100)
        elif quota == "contradictory":
            x["quota"]["rolling"]["percent"] = 100
        elif quota == "stale":
            x["quota"]["expires_at"] = NOW
        elif quota == "missing":
            x["quota"] = None
        if estimate == "missing":
            x["estimate_balance_debit"] = None
        elif estimate == "nonzero":
            x["estimate_balance_debit"] = "0.00000001"
        elif estimate == "allowance-zero":
            x["estimate_allowance"] = "0"
        if obs != "none":
            x["observation"] = observed(x)
            if obs == "conflict":
                x["observation"]["billing_source"] = "balance"
            elif obs == "unknown-debit":
                x["observation"]["balance_debit"] = None
        reseal(x)
        if ent == "untrusted":
            x["trusted_entitlement_sha256"] = "0" * 64
        answer = subject.preview(x)
        authority(answer)
        actual = answer["decision"] == "INCLUDED_PREVIEW"
        expected = case in positive
        fp += int(actual and not expected)
        fn += int(expected and not actual)
        admits += int(actual)
        worlds += 1
    need((worlds, admits, fp, fn) == (28800, 4, 0, 0), "finite oracle mismatch")
    return worlds, admits, fp, fn


def controls():
    cases = {}

    def add(name, edit, reason, *, ent=True, quota=True, shape=True, plan="GO"):
        x = baseline(plan)
        edit(x)
        reseal(x, ent=ent, quota=quota)
        cases[name] = (x, reason, shape)

    def ent_field(key, value):
        return lambda x: x["entitlement"].__setitem__(key, value)

    def quota_field(key, value):
        return lambda x: x["quota"].__setitem__(key, value)

    def field(key, value):
        return lambda x: x.__setitem__(key, value)

    add("extra", field("prompt", "synthetic-canary"), "MALFORMED_INPUT", shape=False)
    add("bool-version", field("schema_version", True), "MALFORMED_INPUT", shape=False)
    add("integral-float-time", field("as_of", float(NOW)), "MALFORMED_INPUT")
    add("bool-generation", lambda x: x["scope"].__setitem__("credential_generation", True),
        "MALFORMED_INPUT", shape=False)
    add("non-synthetic-ref", lambda x: x["scope"].__setitem__("credential_ref", "fixture"),
        "MALFORMED_INPUT", shape=False)
    for name, value in (
        ("negative", "-0.01"), ("exponent", "1e-8"), ("oversize", "1000000.00000001"),
        ("overprecision", "0.000000001"), ("trailing-newline", "0\n"), ("float", 0.0),
    ):
        add("amount-" + name, field("estimate_balance_debit", value),
            "MALFORMED_INPUT", shape=False)
    add("entitlement-missing", field("entitlement", None), "ENTITLEMENT_MISSING")
    add("entitlement-trust", field("trusted_entitlement_sha256", "0" * 64),
        "ENTITLEMENT_UNTRUSTED", ent=False)
    add("entitlement-absent-digest", field("trusted_entitlement_sha256", None),
        "ENTITLEMENT_UNTRUSTED", ent=False)
    add("alias-scope", lambda x: x["scope"].__setitem__("requested_model", "syn-other-alias"),
        "ENTITLEMENT_SCOPE_MISMATCH")
    add("canonical-scope", lambda x: x["scope"].__setitem__("canonical_model", "syn-other-model"),
        "ENTITLEMENT_SCOPE_MISMATCH")
    add("credential-scope", lambda x: x["scope"].__setitem__("credential_generation", 2),
        "ENTITLEMENT_SCOPE_MISMATCH")
    add("unverified", ent_field("review_state", "UNVERIFIED"), "ENTITLEMENT_UNVERIFIED")
    add("entitlement-expiry", ent_field("expires_at", NOW), "ENTITLEMENT_STALE_OR_FUTURE")
    add("entitlement-future", ent_field("valid_from", NOW + 1), "ENTITLEMENT_STALE_OR_FUTURE")
    add("entitlement-ttl", ent_field("expires_at", NOW + 1000), "ENTITLEMENT_STALE_OR_FUTURE")
    for funding in CLASSES[1:]:
        add("funding-" + funding, ent_field("funding_claim", funding), "FUNDING_OUT_OF_SCOPE")

    def move_route(x):
        x["scope"]["route"] = "CONSOLE"
        x["entitlement"]["scope"]["route"] = "CONSOLE"
        x["quota"]["scope"]["route"] = "CONSOLE"

    add("paygo-route", move_route, "ROUTE_OUT_OF_SCOPE")
    add("teams", ent_field("plan", "GO_TEAMS"), "PLAN_OR_PRINCIPAL_UNSUPPORTED")
    add("unknown-principal", ent_field("principal_kind", "UNKNOWN"),
        "PLAN_OR_PRINCIPAL_UNSUPPORTED")
    add("overage-on", ent_field("use_balance", True), "OVERAGE_NOT_CONFIRMED_OFF")
    add("overage-unknown", ent_field("use_balance", None), "OVERAGE_NOT_CONFIRMED_OFF")
    add("quota-missing", field("quota", None), "QUOTA_MISSING")
    add("quota-principal", lambda x: x["quota"]["scope"].__setitem__(
        "principal_ref", "syn-other-principal"), "QUOTA_SCOPE_MISMATCH")
    add("quota-generation", lambda x: x["quota"]["scope"].__setitem__("credential_generation", 2),
        "QUOTA_SCOPE_MISMATCH")
    add("quota-trust", field("trusted_quota_sha256", "0" * 64), "QUOTA_UNTRUSTED", quota=False)
    add("quota-expiry", quota_field("expires_at", NOW), "QUOTA_STALE_OR_FUTURE")
    add("quota-future", quota_field("observed_at", NOW + 1), "QUOTA_STALE_OR_FUTURE")
    add("quota-ttl", quota_field("expires_at", NOW + 100), "QUOTA_STALE_OR_FUTURE")
    add("reset-boundary", lambda x: x["quota"]["rolling"].__setitem__("resets_at", NOW),
        "QUOTA_RESET_UNKNOWN")
    add("quota-contradict-100", lambda x: x["quota"]["rolling"].__setitem__("percent", 100),
        "QUOTA_CONTRADICTORY")
    add("quota-contradict-status", lambda x: x["quota"]["monthly"].__setitem__(
        "status", "rate-limited"), "QUOTA_CONTRADICTORY")
    for meter in ("rolling", "weekly", "monthly"):
        add("exhausted-" + meter,
            lambda x, m=meter: x["quota"][m].update(status="rate-limited", percent=100),
            "QUOTA_EXHAUSTED")
    add("percent-bool", lambda x: x["quota"]["rolling"].__setitem__("percent", False),
        "MALFORMED_INPUT", shape=False)
    add("missing-debit", field("estimate_balance_debit", None), "ESTIMATE_UNKNOWN")
    add("missing-allowance", field("estimate_allowance", None), "ESTIMATE_UNKNOWN")
    add("nonzero-debit", field("estimate_balance_debit", "0.00000001"), "NONZERO_ESTIMATED_DEBIT")
    add("zero-allowance", field("estimate_allowance", "0.0"), "ALLOWANCE_NOT_POSITIVE")

    def obs_edit(key, value):
        def edit(x):
            x["observation"] = observed(x)
            x["observation"][key] = value
        return edit

    add("observation-scope", lambda x: x.update(observation={
        **observed(x), "scope": {**x["scope"], "requested_model": "syn-other-alias"}}),
        "OBSERVATION_SCOPE_MISMATCH")
    add("observation-future", obs_edit("observed_at", NOW + 1), "OBSERVATION_STALE_OR_FUTURE")
    add("observation-expired", obs_edit("observed_at", NOW - 600), "OBSERVATION_STALE_OR_FUTURE")
    for source in ("balance", "free", "byok", "unknown", "go-plus"):
        add("source-" + source, obs_edit("billing_source", source), "OBSERVED_FUNDING_CONFLICT")
    add("observed-missing-debit", obs_edit("balance_debit", None), "OBSERVED_DEBIT_UNKNOWN")
    add("observed-nonzero-debit", obs_edit("balance_debit", "0.00000001"), "OBSERVED_NONZERO_DEBIT")
    add("observed-missing-allowance", obs_edit("allowance", None), "OBSERVED_ALLOWANCE_UNKNOWN")
    return cases


def explicit_controls(cases):
    for name, (x, reason, _) in cases.items():
        out = subject.preview(x)
        authority(out)
        need(out["decision"] == "HOLD" and out["reason"] == reason, name + ": wrong reason")
    # Exact source-bound, not inferred: standalone other classes are excluded
    # from this lane but preserved only after current synthetic entitlement.
    for funding in CLASSES[1:]:
        out = subject.preview(cases["funding-" + funding][0])
        need(out["funding_claim"] == funding, "class conflation")
    for plan in ("GO", "GO_PLUS"):
        x = baseline(plan)
        for kind in ("MEMBER", "SERVICE"):
            x["entitlement"]["principal_kind"] = kind
            reseal(x)
            absent = subject.preview(x)
            authority(absent)
            need(absent["decision"] == "INCLUDED_PREVIEW"
                 and absent["synthetic_observed_balance_debit"] is None, "missing is zero")
            x["observation"] = observed(x)
            x["observation"]["list_cost"] = None
            report = subject.preview(x)
            authority(report)
            need(report["decision"] == "INCLUDED_PREVIEW"
                 and report["synthetic_observed_balance_debit"] == "0.00000000"
                 and report["synthetic_observed_list_cost"] is None, "zero vs unknown")
            x["observation"]["allowance"] = "0"
            zero_allowance = subject.preview(x)
            authority(zero_allowance)
            need(zero_allowance["decision"] == "INCLUDED_PREVIEW"
                 and zero_allowance["synthetic_observed_allowance"] == "0",
                 "reported allowance zero is not missing")
            x["observation"] = None

    # A separately re-reviewed alias shares the original quota scope; no
    # extra capacity or authority follows. Old evidence cannot authorize it.
    first = baseline()
    second = copy.deepcopy(first)
    second["scope"]["requested_model"] = "syn-alt-alias"
    second["entitlement"]["scope"] = copy.deepcopy(second["scope"])
    reseal(second)
    a, b = subject.preview(first), subject.preview(second)
    need(a["decision"] == b["decision"] == "INCLUDED_PREVIEW", "alias positive")
    need(a["scope_sha256"] != b["scope_sha256"]
         and a["quota_scope_sha256"] == b["quota_scope_sha256"], "split shared allowance")
    need(a["input_sha256"] == seal(first), "input digest")
    return len(cases)


def mutants(cases):
    text = (ROOT / "preview.py").read_text(encoding="utf-8")
    omissions = [
        ('    if not request_shape(value):', "extra"),
        ('    if entitlement["scope"] != scope:', "alias-scope"),
        ('    if digest(entitlement) != value["trusted_entitlement_sha256"]:', "entitlement-trust"),
        ('    if entitlement["review_state"] != "VERIFIED":', "unverified"),
        ('    if not (entitlement["reviewed_at"] <= entitlement["valid_from"] <= now\n'
         '            < entitlement["expires_at"]\n'
         '            <= entitlement["reviewed_at"] + ENTITLEMENT_MAX_AGE):',
         "entitlement-expiry"),
        ('    if out["funding_claim"] != "SUBSCRIPTION_INCLUDED":', "funding-FREE_TIER"),
        ('    if scope["route"] != "GO":', "paygo-route"),
        ('    if entitlement["plan"] not in {"GO", "GO_PLUS"} or '
         'entitlement["principal_kind"] not in {\n'
         '        "MEMBER", "SERVICE"\n'
         '    }:',
         "teams"),
        ('    if entitlement["use_balance"] is not False:', "overage-on"),
        ('    if quota["scope"] != quota_scope(scope):', "quota-principal"),
        ('    if digest(quota) != value["trusted_quota_sha256"]:', "quota-trust"),
        ('    if not quota_tick <= now < quota["expires_at"] <= quota_tick + QUOTA_MAX_AGE:',
         "quota-expiry"),
        ('        if not (now < meter["resets_at"]):', "reset-boundary"),
        ('        if (meter["status"] == "rate-limited") != (meter["percent"] == 100):',
         "quota-contradict-status"),
        ('        if meter["percent"] == 100:', "exhausted-monthly"),
        ('    if Decimal(debit) != 0:', "nonzero-debit"),
        ('    if Decimal(allowance) <= 0:', "zero-allowance"),
        ('        if observation["scope"] != scope:', "observation-scope"),
        ('        if not 0 <= now - observation["observed_at"] < OBSERVATION_MAX_AGE:',
         "observation-expired"),
        ('        if observation["billing_source"] != expected_source:', "source-balance"),
        ('        if Decimal(observation["balance_debit"]) != 0:', "observed-nonzero-debit"),
        ('        if observation["allowance"] is None:', "observed-missing-allowance"),
    ]

    def execute(old, new):
        needle = "\n" + old + "\n"
        need(text.count(needle) == 1, "mutation source identity")
        env = {"__name__": "offline_mutant"}
        exec(compile(text.replace(needle, "\n" + new + "\n", 1), "<mutant>", "exec"), env)
        return env["preview"]

    for old, name in omissions:
        spaces = old[:len(old) - len(old.lstrip())]
        variant = execute(old, spaces + "if False:")
        need(variant(baseline())["decision"] == "INCLUDED_PREVIEW", "mutant positive")
        need(variant(cases[name][0])["decision"] == "INCLUDED_PREVIEW", name + " non-vacuity")
    missing = execute('    debit = value["estimate_balance_debit"]',
                      '    debit = value["estimate_balance_debit"] or "0"')
    need(missing(cases["missing-debit"][0])["decision"] == "INCLUDED_PREVIEW",
         "missing->zero mutant witness")

    # Output authority mutation must violate the mandatory postcondition,
    # not pretend that a real route or activation exists.
    invariant_mutants = (
        ("actual_route", "HOLD", "ALLOW"),
        ("enrollment_authority", "NONE", "GRANT"),
        ("settlement", "UNKNOWN", "SETTLED"),
    )
    for field_name, old_value, new_value in invariant_mutants:
        old = f'"{field_name}": "{old_value}"'
        new = f'"{field_name}": "{new_value}"'
        need(text.count(old) == 1, "authority mutation identity")
        env = {"__name__": "offline_mutant"}
        exec(compile(text.replace(old, new, 1), "<authority>", "exec"), env)
        wrong = env["preview"](baseline())
        need(wrong[field_name] == new_value and wrong["decision"] == "INCLUDED_PREVIEW",
             "authority mutant witness")
        try:
            authority(wrong)
        except RuntimeError:
            pass
        else:
            raise RuntimeError("authority mutant survived")
    return len(omissions) + 1 + len(invariant_mutants)


def schema_controls(cases):
    # Optional installed validator; --schema explicitly requires it.
    from jsonschema import Draft7Validator

    input_schema = json.loads((ROOT / "input.v1.schema.json").read_text(encoding="utf-8"))
    output_schema = json.loads((ROOT / "receipt.v1.schema.json").read_text(encoding="utf-8"))
    Draft7Validator.check_schema(input_schema)
    Draft7Validator.check_schema(output_schema)
    inputs, outputs = Draft7Validator(input_schema), Draft7Validator(output_schema)
    inputs.validate(baseline())
    outputs.validate(subject.preview(baseline()))
    for name, (x, _, expected_shape) in cases.items():
        need(inputs.is_valid(x) is expected_shape, name + " schema shape mismatch")
        outputs.validate(subject.preview(x))
    out = subject.preview(baseline())
    output_negatives = (
        ("actual_route", "ALLOW"), ("enrollment_authority", "GRANT"),
        ("settlement", "SETTLED"), ("reason", "MALFORMED_INPUT"),
        ("synthetic_observed_balance_debit", "0"), ("synthetic_observed_source", "balance"),
        ("input_sha256", None),
    )
    for key, bad in output_negatives:
        altered = {**out, key: bad}
        need(not outputs.is_valid(altered), "schema accepted authority/reason contradiction")
    malformed = subject.preview({"extra": True})
    need(not outputs.is_valid({**malformed, "input_sha256": "0" * 64}),
         "malformed receipt accepted false input identity")
    hold = subject.preview(cases["entitlement-missing"][0])
    need(not outputs.is_valid({**hold, "scope_sha256": None}),
         "well-formed hold accepted absent scope digest")
    x = baseline()
    x["observation"] = observed(x)
    reported = subject.preview(x)
    outputs.validate(reported)
    need(not outputs.is_valid({**reported, "synthetic_observed_balance_debit": "0.01"}),
         "included receipt accepted nonzero observed debit")
    return len(cases) + 1, len(cases) + 2, len(output_negatives) + 3


def main():
    need(sys.argv[1:] in ([], ["--schema"]), "usage: check.py [--schema]")
    need(seal({"a": 1}) == "015abd7f5cc57a2dd94b7590f04ad8084273905ee33ec5cebeae62276a97f862",
         "canonical known answer")
    cases = controls()
    worlds, admits, fp, fn = finite_oracle()
    explicit = explicit_controls(cases)
    killed = mutants(cases)
    result = {"worlds": worlds, "admitted": admits, "fp": fp, "fn": fn,
              "literal_negatives": explicit, "mutants_killed": killed,
              "actual_route": "HOLD", "enrollment_authority": "NONE"}
    if sys.argv[1:] == ["--schema"]:
        in_count, out_count, rejects = schema_controls(cases)
        result.update(input_schema_controls=in_count, receipt_schema_controls=out_count,
                      receipt_schema_negative=rejects)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
