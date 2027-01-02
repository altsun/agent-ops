"""Inert bounded health observation model; no operational entry point."""
import hashlib
import types
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

MODE = "SYNTHETIC_HEALTH_PREVIEW"
COST = Path(__file__).resolve().parents[1] / "provider-cost-policy/evaluate.py"
COST_SHA = "dd4e0d032261aa617d060464c0a4034a3cb299380843acd680d8265ab3af04a2"
MAX_ATTEMPTS = 3
MAX_EVENTS = 12
MAX_SECONDS = 900
MIN_COOLDOWN = 30
TERMINAL = ("SUCCEEDED", "HOLD", "DENIED", "EXHAUSTED")


@lru_cache(maxsize=1)
def cost_model():
    raw = COST.read_bytes()
    if b"\r\n" in raw:
        if raw.count(b"\r\n") != raw.count(b"\n"):
            raise ValueError("mixed_source")
        raw = raw.replace(b"\r\n", b"\n")
    if b"\r" in raw or hashlib.sha256(raw).hexdigest() != COST_SHA:
        raise ValueError("source_drift")
    mod = types.ModuleType("pinned_health_cost")
    mod.__file__ = str(COST)
    exec(compile(raw, str(COST), "exec"), mod.__dict__)
    return mod


def primitive(value):
    stack = [(value, 0)]
    nodes = 0
    while stack:
        v, depth = stack.pop()
        nodes += 1
        if depth > 16 or nodes > 8192:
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


def int_range(value, lo, hi):
    return type(value) is int and lo <= value <= hi


@dataclass(frozen=True)
class State:
    phase: str = "READY"
    reason: str = "INITIAL"
    attempts: int = 0
    until: int | None = None


def transition(s, kind, tick, deadline, *, admitted=False, effect="UNKNOWN",
               status=None, wait=None):
    """Pure finite transition abstraction, called only after typed admission.

    admitted is an already-evaluated fictional cost decision, not a provider
    permission. effect is a closed synthetic outcome observation.
    """
    if s.phase in TERMINAL:
        return s
    if tick >= deadline:
        return replace(s, phase="EXHAUSTED", reason="DEADLINE", until=None)
    if kind == "RESTART":
        return replace(s, phase="HOLD", reason="RESTART_UNVERIFIED", until=None)
    if kind == "ATTEMPT":
        if s.phase != "READY":
            return replace(s, phase="HOLD", reason="ATTEMPT_NOT_READY", until=None)
        if s.attempts >= MAX_ATTEMPTS:
            return replace(s, phase="EXHAUSTED", reason="ATTEMPT_LIMIT", until=None)
        if not admitted:
            return replace(s, phase="DENIED", reason="COST_NOT_ELIGIBLE", until=None)
        return State("IN_FLIGHT", "INERT_ADMISSION", s.attempts + 1)
    if kind == "RECOVERY":
        if (s.phase != "COOLDOWN" or s.until is None or tick < s.until
                or not int_range(status, 200, 299)):
            return replace(s, phase="HOLD", reason="RECOVERY_NOT_ESTABLISHED", until=None)
        return State("READY", "RECOVERY_OBSERVED", s.attempts)
    if kind != "RESULT" or s.phase != "IN_FLIGHT":
        return replace(s, phase="HOLD", reason="RESULT_NOT_PENDING", until=None)
    if status == "TIMEOUT" or effect == "UNKNOWN":
        return replace(s, phase="HOLD", reason="OUTCOME_UNCERTAIN", until=None)
    if int_range(status, 200, 299):
        if effect != "COMPLETED":
            return State("HOLD", "OUTCOME_UNCERTAIN", s.attempts)
        return State("SUCCEEDED", "SUCCESS_OBSERVED", s.attempts)
    if effect != "NO_EFFECT":
        return State("HOLD", "OUTCOME_UNCERTAIN", s.attempts)
    if status not in (429, 503):
        return State("HOLD", "NONRETRYABLE_OBSERVATION", s.attempts)
    if s.attempts >= MAX_ATTEMPTS:
        return State("EXHAUSTED", "ATTEMPT_LIMIT", s.attempts)
    if status == 429 and not int_range(wait, 1, MAX_SECONDS):
        return State("HOLD", "RATE_WAIT_UNVERIFIED", s.attempts)
    if wait is not None and not int_range(wait, 1, MAX_SECONDS):
        return State("HOLD", "RATE_WAIT_UNVERIFIED", s.attempts)
    until = tick + max(MIN_COOLDOWN, wait or MIN_COOLDOWN)
    if until >= deadline:
        return State("EXHAUSTED", "COOLDOWN_OUTSIDE_DEADLINE", s.attempts)
    return State("COOLDOWN", "RATE_LIMIT_OBSERVED" if status == 429
                 else "CAPACITY_ERROR_OBSERVED", s.attempts, until)


def receipt(s, steps=()):
    return {
        "schema_version": 1, "mode": MODE, "phase": s.phase, "reason": s.reason,
        "attempts": s.attempts, "steps": list(steps), "cooldown_until": s.until,
        "authority": False,
        "billing_reclassified": False,
    }


def replay(value):
    """Validate synthetic trace and replay hypothetical decisions; no side effects."""
    bad = State("HOLD", "MALFORMED_INPUT")
    if not primitive(value):
        return receipt(bad)
    try:
        return replay_checked(value, cost_model())
    except Exception:
        # No raw errors, names, provider material, or partial action.
        return receipt(State("HOLD", "MODEL_UNAVAILABLE"))


def replay_checked(value, cost):
    bad = State("HOLD", "MALFORMED_INPUT")
    if not exact(value, "schema_version mode scope start deadline events"):
        return receipt(bad)
    if (type(value["schema_version"]) is not int or value["schema_version"] != 1
            or value["mode"] != MODE or not cost.scope(value["scope"], cost.load_classifier())
            or value["scope"]["policy_revision"] != cost.REVISION
            or value["scope"]["context"]["kind"] != "REMOTE"
            or not cost.utc(value["start"]) or not cost.utc(value["deadline"])
            or not 0 < value["deadline"] - value["start"] <= MAX_SECONDS
            or type(value["events"]) is not list or len(value["events"]) > MAX_EVENTS):
        return receipt(bad)
    scope, deadline = value["scope"], value["deadline"]
    s, steps, last, history, pending, seen = State(), [], value["start"] - 1, {}, None, set()
    billing = None
    admitted_policy = None
    prior_entries = {}
    for e in value["events"]:
        if s.phase in TERMINAL:
            break
        prior = s
        if (not exact(e, "kind scope tick event_ref attempt_ref status effect wait cost")
                or not cost.scope(e["scope"], cost.load_classifier())
                or e["scope"] != scope or not cost.utc(e["tick"])
                or e["tick"] < value["start"] or e["tick"] <= last
                or not cost.synthetic_ref(e["event_ref"]) or e["event_ref"] in seen):
            s = replace(s, phase="HOLD", reason="IDENTITY_OR_ORDER_UNVERIFIED", until=None)
        else:
            tick, kind = e["tick"], e["kind"]
            seen.add(e["event_ref"])
            last = tick
            if tick >= deadline:
                s = transition(s, "RESTART", tick, deadline)
            elif kind == "ATTEMPT":
                if (not cost.synthetic_ref(e["attempt_ref"])
                        or e["attempt_ref"] in history or e["status"] is not None
                        or e["effect"] is not None or e["wait"] is not None):
                    s = replace(s, phase="HOLD", reason="ATTEMPT_SHAPE", until=None)
                elif s.phase != "READY" or s.attempts >= MAX_ATTEMPTS:
                    s = transition(s, kind, tick, deadline)
                else:
                    admitted, decision, new_billing, estimate = admission(
                        cost, e["cost"], scope, tick, e["attempt_ref"], history, prior_entries)
                    if billing is not None and new_billing != billing:
                        admitted = False
                    if admitted and admitted_policy is not None:
                        if e["cost"]["policy"] != admitted_policy:
                            admitted = False
                    if decision != "ELIGIBLE_PREVIEW":
                        admitted = False
                    s = transition(s, kind, tick, deadline, admitted=admitted)
                    if s.phase == "IN_FLIGHT":
                        billing = new_billing
                        admitted_policy = e["cost"]["policy"]
                        prior_entries = {row["request_ref"]: dict(row)
                                         for row in e["cost"]["ledger"]["entries"]}
                        pending = e["attempt_ref"]
                        history[pending] = estimate
            elif kind == "RESULT":
                if (pending is None or e["attempt_ref"] != pending or e["cost"] is not None
                        or (e["status"] != "TIMEOUT" and not int_range(e["status"], 100, 599))
                        or e["effect"] not in ("NO_EFFECT", "UNKNOWN", "COMPLETED")
                        or (e["wait"] is not None and not int_range(e["wait"], 1, MAX_SECONDS))):
                    s = replace(s, phase="HOLD", reason="RESULT_SHAPE", until=None)
                else:
                    s = transition(s, kind, tick, deadline, effect=e["effect"],
                                   status=e["status"], wait=e["wait"])
                    pending = None
            elif kind == "RECOVERY":
                if any(e[k] is not None for k in ("attempt_ref", "effect", "wait", "cost")):
                    s = replace(s, phase="HOLD", reason="RECOVERY_SHAPE", until=None)
                else:
                    s = transition(s, kind, tick, deadline, status=e["status"])
            elif kind == "RESTART":
                if any(e[k] is not None
                       for k in ("attempt_ref", "status", "effect", "wait", "cost")):
                    s = replace(s, phase="HOLD", reason="RESTART_SHAPE", until=None)
                else:
                    s = transition(s, kind, tick, deadline)
            else:
                s = replace(s, phase="HOLD", reason="EVENT_UNSUPPORTED", until=None)
        steps.append({"from": prior.phase, "to": s.phase,
                      "reason": s.reason, "attempts": s.attempts})
    # An unfinished hypothetical request cannot be represented as completed.
    if s.phase == "IN_FLIGHT":
        s = replace(s, phase="HOLD", reason="OUTCOME_MISSING", until=None)
    return receipt(s, steps)


def admission(cost, snapshot, scope, tick, ref, history, prior_entries):
    """Use exact pinned #271 and independently require all earlier accounting."""
    try:
        result = cost.evaluate(snapshot, tick=tick)
        if result["decision"] != "ELIGIBLE_PREVIEW":
            return False, result["decision"], None, None
        request, observation = snapshot["request"], snapshot["latest_observation"]
        if (request["scope"] != scope or request["request_ref"] != ref
                or request["count"] != 1 or observation["observed_at"] != tick
                or observation["context"] != scope["context"]
                or observation["kind"] != "HTTP_RESPONSE"
                or not int_range(observation["http_status"], 200, 299)):
            return False, "HOLD", None, None
        # Conservative: reserve the fictitious prior estimated count/amount
        # in every fresh ledger; never assert actual settlement/no charge.
        entries = {r["request_ref"]: r for r in snapshot["ledger"]["entries"]}
        # No settlement/reconciliation authority exists in this model. Every
        # previously observed accounting row must remain exact, including
        # obligations unrelated to this trace. New rows may be added.
        if any(entries.get(key) != row for key, row in prior_entries.items()):
            return False, "HOLD", None, None
        for prior_ref, est in history.items():
            if entries.get(prior_ref) != {
                "request_ref": prior_ref, "count": 1, "state": "PENDING_ESTIMATE",
                "estimated_microunits": est, "observed_microunits": None,
            }:
                return False, "HOLD", None, None
        return True, result["decision"], result["billing_class"], request["estimated_microunits"]
    except Exception:
        return False, "HOLD", None, None
