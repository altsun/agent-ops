"""Independent finite transition oracle and literal synthetic interface controls."""
import copy
import hashlib
import itertools
import json
import sys
import types
from dataclasses import astuple
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "health.py"


def load(source, name):
    module = types.ModuleType(name)
    module.__file__ = str(SOURCE)
    sys.modules[name] = module
    exec(compile(source, str(SOURCE), "exec"), module.__dict__)
    return module


def need(condition, message):
    if not condition:
        raise AssertionError(message)


SRC = SOURCE.read_text(encoding="utf-8")
M = load(SRC, "health_preview")
C = M.cost_model()
CTX = {"kind": "REMOTE", "provider": "syn-p", "model": "syn-m",
       "credential_ref": "syn-c", "account_ref": "syn-a", "project_ref": "syn-pj",
       "endpoint_ref": "syn-ep", "generation": 1}
SCOPE = {"task_ref": "syn-task", "context": CTX, "policy_revision": "provider-cost-v1"}


def digest(value):
    return hashlib.sha256(json.dumps(value, separators=(",", ":"), sort_keys=True,
                                     ensure_ascii=True).encode("ascii")).hexdigest()


def observation(tick, status=200):
    return {"context": copy.deepcopy(CTX), "observed_at": tick,
            "kind": "HTTP_RESPONSE", "http_status": status}


def cost(tick, ref, past=(), *, billing="FREE_TIER", cap=3, observed=200):
    evidence = []
    if billing != "UNKNOWN":
        evidence.append({
            "evidence_ref": "syn-proof", "context": copy.deepcopy(CTX), "claim": billing,
            "source": "PROVIDER_FREE_TIER_APPLICABILITY_REVIEW" if billing == "FREE_TIER"
            else "PROVIDER_METERED_BILLING_APPLICABILITY_REVIEW",
            "review_status": "VERIFIED", "policy_revision": "provider-billing-v1",
            "reviewed_at": 1, "valid_from": 1, "expires_at": 1000,
        })
    snapshot = {
        "schema_version": 1, "mode": "SYNTHETIC_OFFLINE",
        "policy_revision": "provider-billing-v1", "as_of": tick,
        "context": copy.deepcopy(CTX), "evidence": evidence,
        "trusted_review_digests": [digest(row) for row in evidence],
        "availability_observation": observation(tick, observed),
    }
    rows = [{"request_ref": x, "count": 1, "state": "PENDING_ESTIMATE",
             "estimated_microunits": 0, "observed_microunits": None} for x in past]
    return {
        "schema_version": 1, "mode": "SYNTHETIC_COST_PREVIEW",
        "request": {"scope": copy.deepcopy(SCOPE), "request_ref": ref,
                    "expected_ledger_revision": "syn-r", "count": 1,
                    "estimated_microunits": 0},
        "policy": {"scope": copy.deepcopy(SCOPE), "mode": "FREE_ONLY",
                   "valid_from": 1, "expires_at": 1000, "max_count": cap,
                   "max_microunits": 0, "simulated_allowance": None},
        "ledger": {"scope": copy.deepcopy(SCOPE), "revision": "syn-r", "day": 0,
                   "status": "COMPLETE", "entries": rows},
        "classification_snapshot": snapshot,
        "original_receipt": C.load_classifier().classify(snapshot),
        "latest_observation": observation(tick, observed),
    }


def event(kind, tick, ref, attempt=None, status=None, effect=None, wait=None, budget=None):
    return {"kind": kind, "scope": copy.deepcopy(SCOPE), "tick": tick,
            "event_ref": ref, "attempt_ref": attempt, "status": status,
            "effect": effect, "wait": wait, "cost": budget}


def attempt(tick, n, past=(), **options):
    ref = f"syn-attempt-{n}"
    return event("ATTEMPT", tick, f"syn-start-{n}", ref,
                 budget=cost(tick, ref, past, **options))


def result(tick, n, status, effect="NO_EFFECT", wait=None):
    return event("RESULT", tick, f"syn-result-{n}", f"syn-attempt-{n}", status, effect, wait)


def recovery(tick, n, status=200):
    return event("RECOVERY", tick, f"syn-recovery-{n}", status=status)


def trace(events, *, deadline=200):
    return {"schema_version": 1, "mode": "SYNTHETIC_HEALTH_PREVIEW",
            "scope": copy.deepcopy(SCOPE), "start": 1, "deadline": deadline,
            "events": events}


# Independently derived rectangular decision table. The enumerator supplies
# semantic input classes (not implementation output), literal expected phase,
# reason and count delta. Every row is an explicit specification case.
def oracle(state, symbol, tick, deadline):
    phase, previous, count, until = state
    kind, admitted, status, effect, wait = symbol
    if phase in {"SUCCEEDED", "HOLD", "DENIED", "EXHAUSTED"}:
        return state
    if tick >= deadline:
        return "EXHAUSTED", "DEADLINE", count, None
    if kind == "RESTART":
        return "HOLD", "RESTART_UNVERIFIED", count, None
    table = {
        ("READY", "ATTEMPT"): (
            ("EXHAUSTED", "ATTEMPT_LIMIT", count, None) if count == 3 else
            ("IN_FLIGHT", "INERT_ADMISSION", count + 1, None) if admitted else
            ("DENIED", "COST_NOT_ELIGIBLE", count, None)
        ),
        ("COOLDOWN", "RECOVERY"): (
            ("READY", "RECOVERY_OBSERVED", count, None)
            if tick >= until and status == 200 else
            ("HOLD", "RECOVERY_NOT_ESTABLISHED", count, None)
        ) if until is not None else ("HOLD", "RECOVERY_NOT_ESTABLISHED", count, None),
    }
    if (phase, kind) in table:
        return table[(phase, kind)]
    if kind == "ATTEMPT":
        return "HOLD", "ATTEMPT_NOT_READY", count, None
    if kind == "RECOVERY":
        return "HOLD", "RECOVERY_NOT_ESTABLISHED", count, None
    if (phase, kind) != ("IN_FLIGHT", "RESULT"):
        return "HOLD", "RESULT_NOT_PENDING", count, None
    result_table = {
        (200, "COMPLETED"): ("SUCCEEDED", "SUCCESS_OBSERVED", count, None),
        (400, "NO_EFFECT"): ("HOLD", "NONRETRYABLE_OBSERVATION", count, None),
    }
    if (status, effect) in result_table:
        return result_table[(status, effect)]
    if (status, effect) not in {(429, "NO_EFFECT"), (503, "NO_EFFECT")}:
        return "HOLD", "OUTCOME_UNCERTAIN", count, None
    if count == 3:
        return "EXHAUSTED", "ATTEMPT_LIMIT", count, None
    if status == 429 and wait is None or wait == 901:
        return "HOLD", "RATE_WAIT_UNVERIFIED", count, None
    # All selected valid waits = 1 or 45; independently known delays 30/45.
    delay = 45 if wait == 45 else 30
    if tick + delay >= deadline:
        return "EXHAUSTED", "COOLDOWN_OUTSIDE_DEADLINE", count, None
    return "COOLDOWN", ("RATE_LIMIT_OBSERVED" if status == 429 else
                        "CAPACITY_ERROR_OBSERVED"), count, tick + delay


SYMBOLS = [
    ("ATTEMPT", True, None, "UNKNOWN", None),
    ("ATTEMPT", False, None, "UNKNOWN", None),
    ("RECOVERY", False, 200, "UNKNOWN", None),
    ("RECOVERY", False, 400, "UNKNOWN", None),
    ("RESTART", False, None, "UNKNOWN", None),
] + [("RESULT", False, status, effect, wait)
     for status, effect, wait in itertools.product(
         (200, 400, 429, 503, "TIMEOUT"),
         ("COMPLETED", "NO_EFFECT", "UNKNOWN"), (None, 1, 45, 901))]


def finite(m):
    states = {("READY", "INITIAL", 0, None)}
    # Discrete times are known deadline/cooldown equivalence representatives.
    # Reachability is generated from the independent oracle, not implementation.
    ticks = (1, 2, 30, 31, 32, 45, 46, 47, 60, 61, 90, 91, 120)
    comparisons = fp = fn = wrong = admitted = 0
    phases = set()
    for tick in ticks:
        reachable = set(states)
        for state, symbol in itertools.product(states, SYMBOLS):
            kind, ok, status, effect, wait = symbol
            expected = oracle(state, symbol, tick, 120)
            actual = astuple(m.transition(m.State(*state), kind, tick, 120,
                                         admitted=ok, status=status, effect=effect, wait=wait))
            accept = actual[1] == "INERT_ADMISSION" and actual[2] == state[2] + 1
            expect = expected[1] == "INERT_ADMISSION" and expected[2] == state[2] + 1
            comparisons += 1
            admitted += expect
            fp += accept and not expect
            fn += expect and not accept
            wrong += actual != expected
            if actual != expected:
                raise AssertionError(("finite divergence", state, symbol, tick, actual, expected))
            need(0 <= actual[2] <= 3, "attempt invariant")
            if state[0] in {"SUCCEEDED", "HOLD", "DENIED", "EXHAUSTED"}:
                need(actual == state, "terminal invariant")
            phases.add(actual[0])
            reachable.add(expected)
        states = reachable
    need(admitted > 0 and phases == {"READY", "IN_FLIGHT", "COOLDOWN", "SUCCEEDED",
                                    "HOLD", "DENIED", "EXHAUSTED"}, "nonvacuity")
    return comparisons, len(states), admitted, fp, fn, wrong


def controls(m):
    a = attempt(1, 1)
    first = "syn-attempt-1"
    a2 = attempt(33, 2, [first])
    a3 = attempt(65, 3, [first, "syn-attempt-2"])
    p = [a, result(2, 1, 429, wait=1), recovery(32, 1), a2,
         result(34, 2, 503), recovery(64, 2), a3]
    cases = [
        ("success", trace([a, result(2, 1, 200, "COMPLETED")]), "SUCCEEDED", "SUCCESS_OBSERVED", 1),
        ("limit", trace(p + [result(66, 3, 503)]), "EXHAUSTED", "ATTEMPT_LIMIT", 3),
        ("cooldown", trace(p[:2]), "COOLDOWN", "RATE_LIMIT_OBSERVED", 1),
        ("recover", trace(p[:3]), "READY", "RECOVERY_OBSERVED", 1),
        ("premature", trace(p[:2] + [recovery(31, 1)]), "HOLD", "RECOVERY_NOT_ESTABLISHED", 1),
        ("wait-missing", trace([a, result(2, 1, 429)]), "HOLD", "RATE_WAIT_UNVERIFIED", 1),
        ("wait-over", trace([a, result(2, 1, 429, wait=901)]), "HOLD", "RESULT_SHAPE", 1),
        ("wait-long", trace([a, result(2, 1, 429, wait=199)]),
         "EXHAUSTED", "COOLDOWN_OUTSIDE_DEADLINE", 1),
        ("timeout", trace([a, result(2, 1, "TIMEOUT")]), "HOLD", "OUTCOME_UNCERTAIN", 1),
        ("ambiguous", trace([a, result(2, 1, 503, "UNKNOWN")]), "HOLD", "OUTCOME_UNCERTAIN", 1),
        ("nonretryable", trace([a, result(2, 1, 400)]), "HOLD", "NONRETRYABLE_OBSERVATION", 1),
        ("wrong-effect-success", trace([a, result(2, 1, 200)]), "HOLD", "OUTCOME_UNCERTAIN", 1),
        ("denied-cost", trace([attempt(1, 1, cap=0)]), "DENIED", "COST_NOT_ELIGIBLE", 0),
        ("unknown-cost", trace([attempt(1, 1, billing="UNKNOWN")]),
         "DENIED", "COST_NOT_ELIGIBLE", 0),
        ("paid-cost", trace([attempt(1, 1, billing="PAID")]), "DENIED", "COST_NOT_ELIGIBLE", 0),
        ("429-is-not-health-admission", trace([attempt(1, 1, observed=429)]),
         "DENIED", "COST_NOT_ELIGIBLE", 0),
        ("ledger-missing", trace(p[:3] + [attempt(33, 2)]), "DENIED", "COST_NOT_ELIGIBLE", 1),
        ("retry-denied", trace(p[:3] + [attempt(33, 2, [first], cap=1)]),
         "DENIED", "COST_NOT_ELIGIBLE", 1),
        ("policy-expansion", trace(p[:3] + [attempt(33, 2, [first], cap=4)]),
         "DENIED", "COST_NOT_ELIGIBLE", 1),
        ("attempt-before-recovery", trace(p[:2] + [attempt(3, 2, [first])]),
         "HOLD", "ATTEMPT_NOT_READY", 1),
        ("missing-result", trace([a]), "HOLD", "OUTCOME_MISSING", 1),
        ("wrong-result-ref", trace([a, result(2, 2, 503)]), "HOLD", "RESULT_SHAPE", 1),
        ("restart", trace([a, event("RESTART", 2, "syn-reset")]), "HOLD", "RESTART_UNVERIFIED", 1),
        ("terminal-sticky", trace([a, result(2, 1, 200, "COMPLETED"), a2]),
         "SUCCEEDED", "SUCCESS_OBSERVED", 1),
        ("deadline", trace([attempt(200, 1)]), "EXHAUSTED", "DEADLINE", 0),
        ("rollback", trace([a, result(1, 1, 503)]), "HOLD", "IDENTITY_OR_ORDER_UNVERIFIED", 1),
    ]
    # Independent reviewer witness: initial preexisting pending obligation
    # uses one of two slots. Retry must not erase it to manufacture capacity.
    preexisting = {"request_ref": "syn-preexisting", "count": 1,
                   "state": "PENDING_ESTIMATE", "estimated_microunits": 0,
                   "observed_microunits": None}
    for cap in (2, 3):
        initial = attempt(1, 1, cap=cap)
        initial["cost"]["ledger"]["entries"].append(copy.deepcopy(preexisting))
        prefix = [initial, result(2, 1, 429, wait=1), recovery(32, 1)]
        retry = attempt(33, 2, [first], cap=cap)
        retained = copy.deepcopy(retry)
        retained["cost"]["ledger"]["entries"].append(copy.deepcopy(preexisting))
        ended = result(34, 2, 200, "COMPLETED")
        cases.append((f"prior-row-dropped-{cap}", trace(prefix + [retry, ended]),
                      "DENIED", "COST_NOT_ELIGIBLE", 1))
        cases.append((f"prior-row-retained-{cap}", trace(prefix + [retained, ended]),
                      "DENIED" if cap == 2 else "SUCCEEDED",
                      "COST_NOT_ELIGIBLE" if cap == 2 else "SUCCESS_OBSERVED",
                      1 if cap == 2 else 2))
        changed = copy.deepcopy(retained)
        changed_row = changed["cost"]["ledger"]["entries"][-1]
        changed_row.update(state="OBSERVED", observed_microunits=0)
        cases.append((f"prior-row-mutated-{cap}", trace(prefix + [changed, ended]),
                      "DENIED", "COST_NOT_ELIGIBLE", 1))

    # A newly observed concurrent obligation becomes sticky on the next
    # admitted snapshot, even when it was absent from the initial ledger.
    for cap in (3, 4):
        second = attempt(33, 2, [first], cap=cap)
        second["cost"]["ledger"]["entries"].append(copy.deepcopy(preexisting))
        prefix = [attempt(1, 1, cap=cap), result(2, 1, 429, wait=1),
                  recovery(32, 1), second, result(34, 2, 503), recovery(64, 2)]
        third = attempt(65, 3, [first, "syn-attempt-2"], cap=cap)
        retained = copy.deepcopy(third)
        retained["cost"]["ledger"]["entries"].insert(0, copy.deepcopy(preexisting))
        ended = result(66, 3, 200, "COMPLETED")
        cases.append((f"new-obligation-dropped-{cap}", trace(prefix + [third, ended]),
                      "DENIED", "COST_NOT_ELIGIBLE", 2))
        cases.append((f"new-obligation-retained-{cap}", trace(prefix + [retained, ended]),
                      "DENIED" if cap == 3 else "SUCCEEDED",
                      "COST_NOT_ELIGIBLE" if cap == 3 else "SUCCESS_OBSERVED",
                      2 if cap == 3 else 3))

    def mutate_case(name, path, value, phase, why, n=0):
        t = trace([copy.deepcopy(a)])
        obj = t
        for key in path[:-1]:
            obj = obj[key]
        obj[path[-1]] = value
        cases.append((name, t, phase, why, n))
    mutate_case("wrong-context", ["events", 0, "scope", "context", "generation"], 2,
                "HOLD", "IDENTITY_OR_ORDER_UNVERIFIED")
    mutate_case("bool-context", ["events", 0, "scope", "context", "generation"], True,
                "HOLD", "IDENTITY_OR_ORDER_UNVERIFIED")
    mutate_case("bool-clock", ["events", 0, "tick"], True,
                "HOLD", "IDENTITY_OR_ORDER_UNVERIFIED")
    mutate_case("float-clock", ["events", 0, "tick"], 1.0, "HOLD", "MALFORMED_INPUT")
    mutate_case("missing-clock", ["events", 0, "tick"], None,
                "HOLD", "IDENTITY_OR_ORDER_UNVERIFIED")
    mutate_case("stale-success", ["events", 0, "cost", "latest_observation", "observed_at"], 0,
                "DENIED", "COST_NOT_ELIGIBLE")
    mutate_case("scope-cost", ["events", 0, "cost", "request", "scope", "task_ref"], "syn-other",
                "DENIED", "COST_NOT_ELIGIBLE")
    malformed = copy.deepcopy(a2)
    malformed["cost"] = None
    cases.append(("malformed-later-cost", trace(p[:3] + [malformed]),
                  "DENIED", "COST_NOT_ELIGIBLE", 1))
    dup = result(2, 1, 503)
    dup["event_ref"] = a["event_ref"]
    cases.append(("duplicate", trace([a, dup]), "HOLD", "IDENTITY_OR_ORDER_UNVERIFIED", 1))
    limit = trace([a] * 13)
    cases.append(("trace-limit", limit, "HOLD", "MALFORMED_INPUT", 0))
    for name, value, phase, why, n in cases:
        r = m.replay(value)
        need((r["phase"], r["reason"], r["attempts"]) == (phase, why, n), (name, r))
        if name == "cooldown":
            need(r["cooldown_until"] == 32, "exact synthetic cooldown deadline")
        else:
            need(r["cooldown_until"] is None, (name, "noncooldown deadline"))
        need(set(r) == {"schema_version", "mode", "phase", "reason", "attempts", "steps",
                        "authority", "billing_reclassified", "cooldown_until"}
             and r["authority"] is False and r["billing_reclassified"] is False, (name, "receipt"))
    return len(cases)


def mutants():
    replacements = [
        ("MAX_ATTEMPTS = 3", "MAX_ATTEMPTS = 4"),
        ("or tick < s.until", ""),
        ("if not admitted:", "if False:"),
        ('if s.phase in TERMINAL:\n        return s', 'if False:\n        return s'),
        ('if status == "TIMEOUT" or effect == "UNKNOWN":', 'if False:'),
        ('if effect != "NO_EFFECT":', 'if False:'),
        ('or e["scope"] != scope', ""),
        ('or not cost.scope(e["scope"], cost.load_classifier())', ""),
        ('or e["tick"] <= last', ""),
        ('or e["event_ref"] in seen', ""),
        ('if entries.get(prior_ref) != {', 'if False and entries.get(prior_ref) != {'),
        ('or observation["observed_at"] != tick', ""),
        ('if tick >= deadline:', 'if False:'),
        ('if e["cost"]["policy"] != admitted_policy:', 'if False:'),
        ('if any(entries.get(key) != row for key, row in prior_entries.items()):', 'if False:'),
    ]
    killed, surviving = 0, []
    for i, (old, new) in enumerate(replacements):
        need(old in SRC, ("mutation missing", i))
        m = load(SRC.replace(old, new, 1), f"mutant_{i}")
        try:
            finite(m)
            controls(m)
        except AssertionError:
            killed += 1
        else:
            surviving.append(i)
    return killed, surviving


if __name__ == "__main__":
    comparisons, states, admissions, fp, fn, wrong = finite(M)
    n = controls(M)
    killed, surviving = mutants()
    print(json.dumps({"transition_comparisons": comparisons, "reachable": states,
                      "independent_admission_transitions": admissions, "FP": fp, "FN": fn,
                      "wrong_stage": wrong, "literal_controls": n,
                      "mutants_killed": killed, "surviving": surviving}, sort_keys=True))
    need(not surviving, ("surviving mutation", surviving))
