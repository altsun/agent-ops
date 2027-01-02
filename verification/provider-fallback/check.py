"""Independent finite partition oracle and literal actual-interface witnesses."""

import copy
import hashlib
import itertools
import json
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = (HERE / "preview.py").read_text(encoding="utf-8")


def load(source):
    m = types.ModuleType("fallback_under_test")
    m.__file__ = str(HERE / "preview.py")
    exec(compile(source, m.__file__, "exec"), m.__dict__)
    return m


M = load(SRC)
C, CL, H = M.pinned_models()
TICK = 100
BASE = {
    "kind": "REMOTE",
    "provider": "syn-p",
    "credential_ref": "syn-c",
    "account_ref": "syn-a",
    "project_ref": "syn-project",
    "endpoint_ref": "syn-ep",
    "generation": 1,
}
SOURCES = {
    "FREE_TIER": "PROVIDER_FREE_TIER_APPLICABILITY_REVIEW",
    "PAID": "PROVIDER_METERED_BILLING_APPLICABILITY_REVIEW",
    "PROMOTIONAL_CREDIT": "PROVIDER_PROMOTIONAL_CREDIT_APPLICABILITY_REVIEW",
    "LOCAL": "LOCAL_EXECUTION_REVIEW",
}


def need(ok, label):
    if not ok:
        raise AssertionError(label)


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    ).hexdigest()


def observed(ctx, tick, status=200):
    if ctx["kind"] == "LOCAL":
        return None
    return {
        "context": copy.deepcopy(ctx),
        "kind": "HTTP_RESPONSE",
        "observed_at": tick,
        "http_status": status,
    }


def cost_snapshot(
    scope,
    tick,
    ref,
    *,
    billing="FREE_TIER",
    past=(),
    expiry=200,
    observed_at=None,
    status=200,
    cap=8,
):
    ctx = scope["context"]
    evidence = (
        []
        if billing == "UNKNOWN"
        else [
            {
                "evidence_ref": "syn-proof",
                "context": copy.deepcopy(ctx),
                "claim": billing,
                "source": SOURCES[billing],
                "review_status": "VERIFIED",
                "policy_revision": "provider-billing-v1",
                "reviewed_at": 1,
                "valid_from": 1,
                "expires_at": expiry,
            }
        ]
    )
    metered = billing in {"PAID", "PROMOTIONAL_CREDIT"}
    observation = observed(ctx, tick if observed_at is None else observed_at, status)
    classifier = {
        "schema_version": 1,
        "mode": "SYNTHETIC_OFFLINE",
        "policy_revision": "provider-billing-v1",
        "as_of": tick,
        "context": copy.deepcopy(ctx),
        "evidence": evidence,
        "trusted_review_digests": [digest(e) for e in evidence],
        "availability_observation": observation,
    }
    return {
        "schema_version": 1,
        "mode": "SYNTHETIC_COST_PREVIEW",
        "request": {
            "scope": copy.deepcopy(scope),
            "request_ref": ref,
            "expected_ledger_revision": "syn-ledger",
            "count": 1,
            "estimated_microunits": 1 if metered else 0,
        },
        "policy": {
            "scope": copy.deepcopy(scope),
            "mode": "METERED_PREVIEW" if metered else "FREE_ONLY",
            "valid_from": 1,
            "expires_at": 200,
            "max_count": cap,
            "max_microunits": 8 if metered else 0,
            "simulated_allowance": {
                "scope": copy.deepcopy(scope),
                "billing_class": billing,
                "day": 0,
                "valid_from": 1,
                "expires_at": 200,
                "max_count": 8,
                "max_microunits": 8,
            }
            if metered
            else None,
        },
        "ledger": {
            "scope": copy.deepcopy(scope),
            "revision": "syn-ledger",
            "day": 0,
            "status": "COMPLETE",
            "entries": [
                {
                    "request_ref": x,
                    "count": 1,
                    "state": "PENDING_ESTIMATE",
                    "estimated_microunits": 0,
                    "observed_microunits": None,
                }
                for x in past
            ],
        },
        "classification_snapshot": classifier,
        "original_receipt": CL.classify(classifier),
        "latest_observation": copy.deepcopy(observation),
    }


def event(
    scope, kind, tick, ref, *, attempt=None, status=None, effect=None, wait=None, budget=None
):
    return {
        "scope": copy.deepcopy(scope),
        "kind": kind,
        "tick": tick,
        "event_ref": ref,
        "attempt_ref": attempt,
        "status": status,
        "effect": effect,
        "wait": wait,
        "cost": budget,
    }


def health_trace(scope, state="GOOD", tick=TICK):
    if scope["context"]["kind"] == "LOCAL":
        return {
            "kind": "SYNTHETIC_LOCAL",
            "scope": copy.deepcopy(scope),
            "observed_at": tick,
            "status": "READY" if state == "GOOD" else "BLOCKED",
        }
    status = 429 if state == "COOLDOWN" else 200
    final = tick - 60 if state == "STALE" else tick
    return {
        "schema_version": 1,
        "mode": "SYNTHETIC_HEALTH_PREVIEW",
        "scope": copy.deepcopy(scope),
        "start": 1,
        "deadline": 200,
        "events": [
            event(
                scope,
                "ATTEMPT",
                10,
                "syn-start",
                attempt="syn-prior",
                budget=cost_snapshot(scope, 10, "syn-prior"),
            ),
            event(
                scope,
                "RESULT",
                final,
                "syn-result",
                attempt="syn-prior",
                status=status,
                effect="NO_EFFECT" if status == 429 else "COMPLETED",
                wait=30 if status == 429 else None,
            ),
        ],
    }


def fixture(
    names=("syn-a", "syn-b", "syn-c"),
    identities=("syn-id1", "syn-id1", "syn-id2"),
    states=("GOOD", "GOOD", "GOOD"),
    *,
    default="syn-b",
    local=False,
):
    context = dict(BASE)
    if local:
        context.update(kind="LOCAL", credential_ref=None, account_ref=None, project_ref=None)
    aliases, candidates = [], []
    for alias, canonical, state in zip(names, identities, states, strict=True):
        ctx = dict(context, model=alias)
        scope = {"context": dict(ctx, model=canonical), "task_ref": "syn-task",
                 "policy_revision": "provider-cost-v1"}
        aliases.append(
            {
                "alias": alias,
                "canonical_model": canonical,
                "context": ctx,
                "reviewed_at": 1,
                "expires_at": 200,
                "review_status": "VERIFIED",
            }
        )
        trace = health_trace(scope, state)
        billing = (
            state
            if state in {"PAID", "PROMOTIONAL_CREDIT", "UNKNOWN"}
            else ("LOCAL" if local else "FREE_TIER")
        )
        snapshot = cost_snapshot(
            scope,
            TICK,
            "syn-next",
            billing=billing,
            past=() if local else ("syn-prior",),
            expiry=TICK if state == "EXPIRED" else 200,
            observed_at=TICK - 60 if state == "STALE" else TICK,
            cap=1 if state == "CAPPED" else 8,
        )
        candidates.append(
            {"alias": alias, "blocked": state == "BLOCKED", "cost": snapshot, "health": trace}
        )
    registry = {
        "schema_version": 1,
        "revision": "provider-alias-registry-v1",
        "scope_context": context,
        "aliases": aliases,
    }
    return {
        "schema_version": 1,
        "mode": "SYNTHETIC_FALLBACK_PREVIEW",
        "registry": registry,
        "policy": {
            "registry_sha256": digest(registry),
            "task_ref": "syn-task",
            "configured_default": default,
            "reviewed_at": 1,
            "expires_at": 200,
            "cause": "SYNTHETIC_PLAN_ONLY",
            "allowed_aliases": [
                {"alias": a["alias"], "mapping_sha256": digest(a)} for a in aliases
            ],
        },
        "candidates": candidates,
    }


def trust(v):
    return {f"{key}_sha256": digest(v[key]) for key in ("registry", "policy", "candidates")}


def refresh_registry(v):
    v["policy"]["registry_sha256"] = digest(v["registry"])
    v["policy"]["allowed_aliases"] = [
        {"alias": a["alias"], "mapping_sha256": digest(a)} for a in v["registry"]["aliases"]
    ]


def observed_result(m, v, *, tick=TICK, review=None):
    before = copy.deepcopy(v)
    got = m.preview(v, tick=tick, trusted=trust(v) if review is None else review)
    need(
        v == before and got["authority"] is False and got["default_changed"] is False,
        "mutation or authority",
    )
    return got


def oracle(states, partition, default):
    # Independent set difference: every identity containing any non-GOOD
    # member belongs to the banned set. Representatives are minimal names,
    # except the unchanged configured default where its identity survives.
    aliases = ("syn-a", "syn-b", "syn-c")
    banned = {
        identity for identity, state in zip(partition, states, strict=True) if state != "GOOD"
    }
    eligible = []
    for identity in sorted(set(partition) - banned):
        names = {a for a, part in zip(aliases, partition, strict=True) if part == identity}
        eligible.append(
            {"canonical_model": identity, "alias": default if default in names else min(names)}
        )
    chosen = next((x for x in eligible if x["alias"] == default), eligible[0] if eligible else None)
    return eligible, chosen


def worlds():
    totals = dict(worlds=0, admits=0, FP=0, FN=0, wrong_identity=0, duplicates=0)
    for partition, states, default in itertools.product(
        (("syn-id1", "syn-id1", "syn-id2"), ("syn-id1", "syn-id2", "syn-id3")),
        itertools.product(("GOOD", "BLOCKED", "COOLDOWN", "PAID"), repeat=3),
        ("syn-a", "syn-c"),
    ):
        v = fixture(identities=partition, states=states, default=default)
        expected, recommendation = oracle(states, partition, default)
        got = observed_result(M, v)
        totals["worlds"] += 1
        totals["admits"] += bool(expected)
        admitted = got["decision"] == "ELIGIBLE_PREVIEW"
        totals["FP"] += admitted and not expected
        totals["FN"] += not admitted and bool(expected)
        totals["wrong_identity"] += (
            got["eligible"] != expected
            or got["recommendation"] != recommendation
            or got["configured_default"] != default
        )
        totals["duplicates"] += len(got["eligible"]) - len(
            {x["canonical_model"] for x in got["eligible"]}
        )
    need(totals["admits"] > 0 and totals["admits"] < totals["worlds"], "vacuous")
    need(not any(totals[k] for k in ("FP", "FN", "wrong_identity", "duplicates")), str(totals))
    return totals


def controls():
    # Independent literal positive/negative expectations, not scorer-derived.
    cases = []

    def add(name, v, decision="HOLD", reason="NO_ELIGIBLE_IDENTITY", count=0):
        cases.append((name, v, decision, reason, count))

    for state in ("PROMOTIONAL_CREDIT", "UNKNOWN", "EXPIRED", "STALE", "CAPPED", "COOLDOWN"):
        add(state, fixture(states=(state, state, state)))
    add("local", fixture(local=True), "ELIGIBLE_PREVIEW", "SYNTHETIC_ADVICE_ONLY", 2)
    add("local_blocked", fixture(local=True, states=("BLOCKED",) * 3))
    v = fixture()
    v["registry"]["aliases"][0]["context"]["credential_ref"] = "syn-other"
    refresh_registry(v)
    add("cross_context", v, reason="REGISTRY_UNVERIFIED")
    v = fixture()
    v["registry"]["aliases"][0]["expires_at"] = TICK
    refresh_registry(v)
    add("stale_registry", v, reason="REGISTRY_UNVERIFIED")
    v = fixture()
    v["registry"]["aliases"][0]["canonical_model"] = "syn-b"
    refresh_registry(v)
    add("alias_chain", v, reason="REGISTRY_UNVERIFIED")
    v = fixture()
    v["registry"]["aliases"].append(copy.deepcopy(v["registry"]["aliases"][0]))
    refresh_registry(v)
    add("ambiguous_alias", v, reason="REGISTRY_UNVERIFIED")
    v = fixture()
    v["registry"]["aliases"][0]["canonical_model"] = "syn-new"
    add("mapping_changed", v, reason="POLICY_UNVERIFIED")
    v = fixture()
    v["registry"]["aliases"][0]["canonical_model"] = "syn-new"
    v["policy"]["allowed_aliases"][0]["mapping_sha256"] = digest(v["registry"]["aliases"][0])
    add("registry_binding_changed", v, reason="POLICY_UNVERIFIED")
    v = fixture(identities=("syn-id1", "syn-id2", "syn-id3"), states=("PAID", "PAID", "GOOD"))
    add("shared_paid_pool_not_free", v, "ELIGIBLE_PREVIEW", "SYNTHETIC_ADVICE_ONLY", 1)
    add(
        "all_distinct_free",
        fixture(identities=("syn-id1", "syn-id2", "syn-id3")),
        "ELIGIBLE_PREVIEW",
        "SYNTHETIC_ADVICE_ONLY",
        3,
    )
    add("dedup_positive", fixture(), "ELIGIBLE_PREVIEW", "SYNTHETIC_ADVICE_ONLY", 2)
    v = fixture()
    v["policy"]["expires_at"] = TICK
    add("expired_policy", v, reason="POLICY_UNVERIFIED")
    v = fixture()
    v["policy"]["cause"] = "BILLING_DENIAL"
    add("denial_not_trigger", v, reason="POLICY_UNVERIFIED")
    v = fixture()
    v["policy"]["allowed_aliases"] = []
    add("no_authorized_alias", v)
    v = fixture()
    v["candidates"].pop()
    add("missing_census", v, reason="CENSUS_UNVERIFIED")
    v = fixture()
    v["candidates"][1] = copy.deepcopy(v["candidates"][0])
    add("duplicate_census", v, reason="CENSUS_UNVERIFIED")
    v = fixture()
    for c in v["candidates"]:
        c["cost"]["ledger"]["entries"] = []
    add("missing_prior_accounting", v)
    v = fixture()
    for c in v["candidates"]:
        c["health"]["events"] = []
    add("empty_health", v)
    v = fixture()
    for c in v["candidates"]:
        c["health"]["events"].append(copy.deepcopy(c["health"]["events"][-1]))
    add("terminal_suffix", v)
    v = fixture()
    for c in v["candidates"]:
        c["health"]["scope"]["context"]["generation"] = 2
    add("wrong_health_context", v)
    v = fixture()
    for c in v["candidates"]:
        c["cost"]["latest_observation"]["observed_at"] -= 1
    add("unbound_health_observation", v)
    v = fixture()
    v["candidates"][0]["blocked"] = True
    add("blocked_alias_group", v, "ELIGIBLE_PREVIEW", "SYNTHETIC_ADVICE_ONLY", 1)
    v = fixture()
    for candidate in v["candidates"]:
        c = candidate["cost"]
        c["classification_snapshot"]["as_of"] = 99
        c["classification_snapshot"]["availability_observation"]["observed_at"] = 99
        e = c["classification_snapshot"]["evidence"][0]
        e["expires_at"] = TICK
        c["classification_snapshot"]["trusted_review_digests"] = [digest(e)]
        c["original_receipt"] = CL.classify(c["classification_snapshot"])
        need(c["original_receipt"]["billing_class"] == "FREE_TIER", "genuine earlier receipt")
    add("genuine_receipt_expired_at_tick", v)
    v = fixture()
    v["registry"]["aliases"][0]["context"]["generation"] = True
    refresh_registry(v)
    add("typed_generation", v, reason="REGISTRY_UNVERIFIED")
    v = fixture()
    v["registry"]["scope_context"]["generation"] = 2
    for row in v["registry"]["aliases"]:
        row["context"]["generation"] = 2
    refresh_registry(v)
    add("new_generation_old_cost", v)
    v = fixture()
    v["policy"]["allowed_aliases"].pop(0)
    add("unapproved_alias_blocks_group", v, "ELIGIBLE_PREVIEW", "SYNTHETIC_ADVICE_ONLY", 1)
    v = fixture()
    for candidate in v["candidates"]:
        trace = candidate["health"]
        scope = trace["scope"]
        trace["events"][1] = event(
            scope,
            "RESULT",
            20,
            "syn-limit",
            attempt="syn-prior",
            status=429,
            effect="NO_EFFECT",
            wait=30,
        )
        trace["events"].append(event(scope, "RECOVERY", 50, "syn-recovered", status=200))
        candidate["cost"]["latest_observation"]["observed_at"] = 50
    add("valid_recovery", v, "ELIGIBLE_PREVIEW", "SYNTHETIC_ADVICE_ONLY", 2)
    v = fixture(
        names=tuple(f"syn-model-{i}" for i in range(8)),
        identities=tuple(f"syn-id-{i}" for i in range(8)),
        states=("GOOD",) * 8,
        default="syn-model-0",
    )
    add("eight_aliases", v, "ELIGIBLE_PREVIEW", "SYNTHETIC_ADVICE_ONLY", 8)
    v = fixture(
        names=tuple(f"syn-model-{i}" for i in range(9)),
        identities=tuple(f"syn-id-{i}" for i in range(9)),
        states=("GOOD",) * 9,
        default="syn-model-0",
    )
    add("nine_aliases", v, reason="REGISTRY_UNVERIFIED")
    v = fixture(names=("syn-a",), identities=("syn-id1",), states=("GOOD",), default="syn-a")
    v["registry"]["aliases"][0]["canonical_model"] = "syn-id2"
    refresh_registry(v)
    add("remapped_alias_old_canonical_evidence", v)
    v = fixture()
    v["policy"]["allowed_aliases"][0]["mapping_sha256"] = "0" * 64
    add("wrong_mapping_only", v, reason="POLICY_UNVERIFIED")
    v = fixture()
    for c in v["candidates"]:
        c["cost"]["ledger"]["entries"][0].update(state="OBSERVED", observed_microunits=0)
    add("unproven_prior_settlement", v)
    v = fixture()
    for c in v["candidates"]:
        t = c["health"]
        scope = t["scope"]
        t["events"] = [
            event(scope, "ATTEMPT", 10, "syn-start1", attempt="syn-prior1",
                  budget=cost_snapshot(scope, 10, "syn-prior1")),
            event(scope, "RESULT", 20, "syn-limit1", attempt="syn-prior1",
                  status=429, effect="NO_EFFECT", wait=30),
            event(scope, "RECOVERY", 50, "syn-recovery1", status=200),
            event(scope, "ATTEMPT", 51, "syn-start2", attempt="syn-prior2",
                  budget=cost_snapshot(scope, 51, "syn-prior2", past=("syn-prior1",))),
            event(scope, "RESULT", 52, "syn-limit2", attempt="syn-prior2",
                  status=429, effect="NO_EFFECT", wait=30),
            event(scope, "RECOVERY", 82, "syn-recovery2", status=200),
            event(scope, "ATTEMPT", 83, "syn-start3", attempt="syn-prior3",
                  budget=cost_snapshot(scope, 83, "syn-prior3", past=("syn-prior1", "syn-prior2"))),
            event(scope, "RESULT", TICK, "syn-success3", attempt="syn-prior3",
                  status=200, effect="COMPLETED"),
        ]
        c["cost"] = cost_snapshot(scope, TICK, "syn-next",
                                  past=("syn-prior1", "syn-prior2", "syn-prior3"))
        need(H.replay(t)["attempts"] == 3 and H.replay(t)["phase"] == "SUCCEEDED",
             "genuine cap trace")
    add("attempt_cap_observed_success", v)
    for name, v, decision, reason, count in cases:
        got = observed_result(M, v)
        need(
            (got["decision"], got["reason"], len(got["eligible"])) == (decision, reason, count),
            f"{name}: {got['reason']}",
        )
    v = fixture()
    chosen = observed_result(M, v)
    reorder = copy.deepcopy(v)
    reorder["candidates"].reverse()
    reorder["registry"]["aliases"].reverse()
    refresh_registry(reorder)
    got = observed_result(M, reorder)
    need(
        got["eligible"] == chosen["eligible"] and got["recommendation"] == chosen["recommendation"],
        "order",
    )
    review = trust(v)
    v["candidates"][0]["blocked"] = True
    need(observed_result(M, v, review=review)["reason"] == "REVIEW_BINDING_MISMATCH", "trust")
    cyclic = {}
    cyclic["cycle"] = cyclic
    need(M.preview(cyclic, tick=TICK, trusted={})["reason"] == "MALFORMED_INPUT", "cycle")
    need(
        M.preview(fixture(), tick=True, trusted=trust(fixture()))["decision"] == "HOLD", "bool tick"
    )
    return cases


def mutants(cases):
    indexed = {name: (v, decision, reason, count) for name, v, decision, reason, count in cases}
    witnesses = (
        ('or outcome["attempts"] >= health.MAX_ATTEMPTS',
         "or False", "attempt_cap_observed_success"),
        ('or approval["mapping_sha256"] != digest(rows[approval["alias"]])',
         "or False", "wrong_mapping_only"),
        ('row["context"] != context_of(registry, row["alias"])', "False", "cross_context"),
        (
            'or not fresh(row, tick, model) or row["alias"] in rows',
            'or row["alias"] in rows',
            "stale_registry",
        ),
        (
            'or policy["registry_sha256"] != digest(registry)',
            "or False",
            "registry_binding_changed",
        ),
        ('or policy["cause"] != "SYNTHETIC_PLAN_ONLY"', "or False", "denial_not_trigger"),
        (
            "valid = alias in allowed and eligible_candidate(",
            "valid = eligible_candidate(",
            "no_authorized_alias",
        ),
        (
            "if not all(valid for _, valid in members):",
            "if not any(valid for _, valid in members):",
            "blocked_alias_group",
        ),
        ('or len(outcome["steps"]) != len(trace["events"])', "or False", "terminal_suffix"),
        ('or not 0 <= tick - last["tick"] < FRESH_HEALTH', "or False", "STALE"),
        (
            "if row is None:\n                return False",
            "if row is None:\n                continue",
            "missing_prior_accounting",
        ),
        (
            'eligible.append({"canonical_model": canonical_model, "alias": representative})',
            'eligible.extend({"canonical_model": canonical_model, "alias": name} '
            'for name in names)',
            "dedup_positive",
        ),
        ('result["decision"] != "ELIGIBLE_PREVIEW"', "False", "CAPPED"),
        ('candidate["blocked"] is not False', "False", "blocked_alias_group"),
    )
    for old, new, witness in witnesses:
        need(SRC.count(old) == 1, "mutant anchor")
        v, decision, reason, count = indexed[witness]
        got = observed_result(load(SRC.replace(old, new, 1)), v)
        need(
            (got["decision"], got["reason"], len(got["eligible"])) != (decision, reason, count),
            f"mutant survived {witness}",
        )
    # #271 may allow a fictional paid/credit budget; both explicit downstream
    # class and free-mode defenses must be absent to permit this prohibited preview.
    mutant = SRC.replace('or result["billing_class"] not in ("LOCAL", "FREE_TIER")', "or False")
    mutant = mutant.replace('or snapshot["policy"]["mode"] != "FREE_ONLY"', "or False")
    mutant = mutant.replace('or snapshot["policy"]["simulated_allowance"] is not None', "or False")
    need(mutant != SRC, "class mutant anchor")
    v, decision, reason, count = indexed["shared_paid_pool_not_free"]
    got = observed_result(load(mutant), v)
    need(
        (got["decision"], got["reason"], len(got["eligible"])) != (decision, reason, count),
        "combined paid class mutant survived",
    )
    return len(witnesses) + 1


if __name__ == "__main__":
    totals = worlds()
    cases = controls()
    print(totals, "literal_controls", len(cases) + 4, "mutants", mutants(cases))
