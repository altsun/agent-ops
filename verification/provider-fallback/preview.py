"""Synthetic alias/fallback recommendation only. No dispatch, authority or live identity."""
import hashlib
import json
import sys
import types
from pathlib import Path

MODE = "SYNTHETIC_FALLBACK_PREVIEW"
REVISION = "provider-alias-registry-v1"
MAX_ALIASES = 8
MAX_AGE = 86400
FRESH_HEALTH = 60
ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "provider-health/health.py": "7924b53b66ae35330bb185a090c74ac7f7430661068c7fe29b5cce5150ae9c56",
    "provider-cost-policy/evaluate.py":
        "dd4e0d032261aa617d060464c0a4034a3cb299380843acd680d8265ab3af04a2",
    "provider-billing-classification/classify.py":
        "0110e20647e5c80b56862c94e335307698faeedfdddac3e87546345916ed3742",
}


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode("ascii")).hexdigest()


def pinned_models():
    # Check every exact dependency before interpreting the synthetic fixture.
    sources = {}
    for name, expected in PINS.items():
        raw = (ROOT / name).read_bytes()
        if b"\r\n" in raw:
            if raw.count(b"\r\n") != raw.count(b"\n"):
                raise ValueError("mixed_source")
            raw = raw.replace(b"\r\n", b"\n")
        if b"\r" in raw or hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("source_drift")
        sources[name] = raw
    name = "provider-health/health.py"
    module = types.ModuleType("pinned_fallback_health")
    module.__file__ = str(ROOT / name)
    sys.modules[module.__name__] = module
    exec(compile(sources[name], module.__file__, "exec"), module.__dict__)
    cost = module.cost_model()
    return cost, cost.load_classifier(), module


def primitive(value):
    stack = [(value, 0)]
    nodes = 0
    while stack:
        v, depth = stack.pop()
        nodes += 1
        if depth > 16 or nodes > 32768:
            return False
        if type(v) is dict:
            if len(v) > 32 or any(type(k) is not str or len(k) > 128 for k in v):
                return False
            stack.extend((item, depth + 1) for item in v.values())
        elif type(v) is list:
            if len(v) > 32:
                return False
            stack.extend((item, depth + 1) for item in v)
        elif type(v) is str:
            if len(v) > 128:
                return False
        elif type(v) is int:
            if v.bit_length() > 54:
                return False
        elif v is not None and type(v) is not bool:
            return False
    return True


def exact(value, fields):
    return type(value) is dict and set(value) == set(fields.split())


def blank(reason="MALFORMED_INPUT"):
    return {
        "schema_version": 1, "mode": MODE, "decision": "HOLD", "reason": reason,
        "configured_default": None, "recommendation": None, "eligible": [],
        "authority": False, "default_changed": False,
        "evaluated_at": None, "input_sha256": None,
    }


def fresh(row, tick, model):
    return (model.utc(row["reviewed_at"]) and model.utc(row["expires_at"])
            and row["reviewed_at"] <= tick < row["expires_at"]
            <= row["reviewed_at"] + MAX_AGE)


def context_of(registry, alias):
    return dict(registry["scope_context"], model=alias)


def registry_rows(registry, tick, model):
    if not exact(registry, "schema_version revision scope_context aliases"):
        return None
    if (type(registry["schema_version"]) is not int or registry["schema_version"] != 1
            or registry["revision"] != REVISION
            or not exact(registry["scope_context"],
                         "kind provider credential_ref account_ref project_ref "
                         "endpoint_ref generation")
            or not model.context(context_of(registry, "syn-scope-test"))
            or type(registry["aliases"]) is not list
            or not 1 <= len(registry["aliases"]) <= MAX_ALIASES):
        return None
    rows = {}
    for row in registry["aliases"]:
        if (not exact(row, "alias canonical_model context reviewed_at expires_at review_status")
                or not model.synthetic_ref(row["alias"])
                or not model.synthetic_ref(row["canonical_model"])
                or not model.context(row["context"])
                or row["context"] != context_of(registry, row["alias"])
                or row["review_status"] != "VERIFIED"
                or not fresh(row, tick, model) or row["alias"] in rows):
            return None
        rows[row["alias"]] = row
    # An alias may be the canonical self-name, but not an ambiguous chain.
    for row in rows.values():
        other = rows.get(row["canonical_model"])
        if other is not None and other["canonical_model"] != row["canonical_model"]:
            return None
    return rows


def approvals(policy, registry, rows, tick, model):
    if (not exact(policy, "registry_sha256 task_ref configured_default reviewed_at expires_at "
                  "allowed_aliases cause")
            or policy["registry_sha256"] != digest(registry)
            or not model.synthetic_ref(policy["task_ref"])
            or policy["configured_default"] not in rows
            or policy["cause"] != "SYNTHETIC_PLAN_ONLY"
            or not fresh(policy, tick, model)
            or type(policy["allowed_aliases"]) is not list
            or len(policy["allowed_aliases"]) > MAX_ALIASES):
        return None
    allowed = set()
    for approval in policy["allowed_aliases"]:
        if (not exact(approval, "alias mapping_sha256")
                or not model.synthetic_ref(approval["alias"])
                or approval["alias"] not in rows or approval["alias"] in allowed
                or approval["mapping_sha256"] != digest(rows[approval["alias"]])):
            return None
        allowed.add(approval["alias"])
    return allowed


def health_ok(trace, snapshot, scope, tick, cost, model, health):
    if scope["context"]["kind"] == "LOCAL":
        # #272 models remote outcomes only. Local readiness is an independently
        # supplied fictional typed observation, not a remote status or probe.
        return (exact(trace, "kind scope observed_at status")
                and trace["kind"] == "SYNTHETIC_LOCAL"
                and cost.scope(trace["scope"], model)
                and trace["scope"] == scope and trace["status"] == "READY"
                and model.utc(trace["observed_at"])
                and 0 <= tick - trace["observed_at"] < FRESH_HEALTH)
    if (not exact(trace, "schema_version mode scope start deadline events")
            or trace["scope"] != scope or not model.utc(trace["deadline"])
            or trace["deadline"] <= tick or type(trace["events"]) is not list
            or not trace["events"]):
        return False
    outcome = health.replay(trace)
    if ((outcome["phase"], outcome["reason"]) not in (
            ("SUCCEEDED", "SUCCESS_OBSERVED"), ("READY", "RECOVERY_OBSERVED"))
            or len(outcome["steps"]) != len(trace["events"])
            or outcome["attempts"] >= health.MAX_ATTEMPTS):
        return False
    last = trace["events"][-1]
    if (not model.utc(last["tick"]) or not 0 <= tick - last["tick"] < FRESH_HEALTH
            or snapshot["latest_observation"] is None
            or snapshot["latest_observation"]["observed_at"] != last["tick"]
            or snapshot["latest_observation"]["http_status"] != last["status"]):
        return False
    # No prior hypothetical attempt may vanish from the current cost snapshot.
    ledger = {r["request_ref"]: r for r in snapshot["ledger"]["entries"]}
    for event in trace["events"]:
        if event["kind"] == "ATTEMPT":
            prior = cost.evaluate(event["cost"], tick=event["tick"])
            if (prior["decision"] != "ELIGIBLE_PREVIEW"
                    or prior["billing_class"] != "FREE_TIER"
                    or event["cost"]["policy"]["mode"] != "FREE_ONLY"):
                return False
            row = ledger.get(event["attempt_ref"])
            if row is None:
                return False
            if row != {"request_ref": event["attempt_ref"], "count": 1,
                       "state": "PENDING_ESTIMATE", "observed_microunits": None,
                       "estimated_microunits": event["cost"]["request"]["estimated_microunits"]}:
                return False
            if any(ledger.get(r["request_ref"]) != r
                   for r in event["cost"]["ledger"]["entries"]):
                return False
    return True


def eligible_candidate(candidate, scope, tick, cost, model, health):
    if candidate["blocked"] is not False:
        return False
    snapshot = candidate["cost"]
    result = cost.evaluate(snapshot, tick=tick)
    if (result["decision"] != "ELIGIBLE_PREVIEW"
            or result["billing_class"] not in ("LOCAL", "FREE_TIER")):
        return False
    if (snapshot["request"]["scope"] != scope or snapshot["request"]["count"] != 1
            or snapshot["policy"]["mode"] != "FREE_ONLY"
            or snapshot["policy"]["simulated_allowance"] is not None):
        return False
    return health_ok(candidate["health"], snapshot, scope, tick, cost, model, health)


def preview(value, *, tick, trusted):
    """Trust is an injected synthetic review tuple, not authentication or permission."""
    try:
        if not primitive(value) or not primitive(trusted):
            return blank()
        cost, model, health = pinned_models()
        if (not model.utc(tick)
                or not exact(value, "schema_version mode registry policy candidates")
                or type(value["schema_version"]) is not int or value["schema_version"] != 1
                or value["mode"] != MODE
                or not exact(trusted, "registry_sha256 policy_sha256 candidates_sha256")):
            return blank()
        registry, policy, candidates = (value[k] for k in ("registry", "policy", "candidates"))
        if any(trusted[key] != digest(item) for key, item in (
            ("registry_sha256", registry), ("policy_sha256", policy),
            ("candidates_sha256", candidates)
        )):
            return blank("REVIEW_BINDING_MISMATCH")
        rows = registry_rows(registry, tick, model)
        if rows is None:
            return blank("REGISTRY_UNVERIFIED")
        allowed = approvals(policy, registry, rows, tick, model)
        if allowed is None:
            return blank("POLICY_UNVERIFIED")
        out = dict(blank("NO_ELIGIBLE_IDENTITY"), configured_default=policy["configured_default"],
                   evaluated_at=tick, input_sha256=digest({"value": value, "tick": tick}))
        if type(candidates) is not list or len(candidates) != len(rows):
            return dict(out, reason="CENSUS_UNVERIFIED")
        seen, groups = set(), {}
        for candidate in candidates:
            if (not exact(candidate, "alias blocked cost health")
                    or not model.synthetic_ref(candidate["alias"])
                    or candidate["alias"] not in rows or candidate["alias"] in seen
                    or type(candidate["blocked"]) is not bool):
                return dict(out, reason="CENSUS_UNVERIFIED")
            alias = candidate["alias"]
            seen.add(alias)
            # Evidence is for the actual resolved model, not an alias that
            # may later be mapped to another canonical identity.
            scope = {"context": dict(rows[alias]["context"],
                                     model=rows[alias]["canonical_model"]),
                     "task_ref": policy["task_ref"], "policy_revision": cost.REVISION}
            valid = alias in allowed and eligible_candidate(
                candidate, scope, tick, cost, model, health)
            groups.setdefault(rows[alias]["canonical_model"], []).append((alias, valid))
        if seen != set(rows):
            return dict(out, reason="CENSUS_UNVERIFIED")
        # One representative per canonical identity. A blocked or ineligible
        # alias poisons the whole class rather than suggesting quota rotation.
        default = policy["configured_default"]
        eligible = []
        for canonical_model, members in sorted(groups.items()):
            if not all(valid for _, valid in members):
                continue
            names = sorted(alias for alias, _ in members)
            representative = default if default in names else names[0]
            eligible.append({"canonical_model": canonical_model, "alias": representative})
        if not eligible:
            return out
        recommendation = next((item for item in eligible if item["alias"] == default), eligible[0])
        return dict(out, decision="ELIGIBLE_PREVIEW", reason="SYNTHETIC_ADVICE_ONLY",
                    eligible=eligible, recommendation=recommendation)
    except Exception:
        return blank("MODEL_OR_INPUT_UNVERIFIED")
