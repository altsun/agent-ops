"""Inactive Phi-only reader admission; fixture exchange only, no live CLI or token."""
import re

REPO = "altsun/phi-calculator"
RID = 1493616805
OWNER = 23631165
CONFIRM = "approved-one-read-only-phi-proposal"
WORKFLOW = REPO + "/.github/workflows/contributors-reader-pilot.yml@refs/heads/main"
MAX_TTL = 600
OID = re.compile(r"[0-9a-f]{40}")
KEYS = {"repository", "repository_id", "owner_id", "actor", "actor_id",
        "triggering_actor", "event", "ref", "ref_type", "workflow_ref",
        "sha", "workflow_sha", "run_id", "attempt", "expected_sha",
        "issued_at", "expires_at", "confirm"}
FIXED = {"repository": REPO, "repository_id": RID, "owner_id": OWNER,
         "actor": "altsun", "actor_id": OWNER, "triggering_actor": "altsun",
         "event": "workflow_dispatch", "ref": "refs/heads/main",
         "ref_type": "branch", "workflow_ref": WORKFLOW, "attempt": 1,
         "confirm": CONFIRM}


class Hold(ValueError):
    pass


def need(ok, reason):
    if not ok:
        raise Hold(reason)


def admit(context, now):
    need(type(context) is dict and set(context) == KEYS, "context_shape")
    need(all(type(context[k]) is type(v) and context[k] == v for k, v in FIXED.items()),
         "context_identity")
    sha = context["sha"]
    need(type(sha) is str and OID.fullmatch(sha) is not None
         and type(context["expected_sha"]) is str and context["expected_sha"] == sha
         and type(context["workflow_sha"]) is str and context["workflow_sha"] == sha,
         "exact_sha")
    need(type(context["run_id"]) is int and 0 < context["run_id"] < 10**18, "run_identity")
    start, end = context["issued_at"], context["expires_at"]
    need(type(start) is int and type(end) is int and type(now) is int
         and 0 < start <= now < end <= 10**11 and 0 < end - start <= MAX_TTL,
         "grant_time")
    return {"repository": REPO, "repository_id": RID, "owner_id": OWNER,
            "ref": context["ref"], "sha": sha, "event": context["event"]}


def preview(planner, transport, p2, ns, context, exchange, clock):
    """One bounded inert invocation, no live adapter or authority is established."""
    need(not isinstance(exchange, transport.HttpsGet), "live_disabled")
    need(callable(clock), "clock")
    now = clock()
    scope = admit(context, now)
    # Freeze all admitted context; a caller mutation cannot extend the session.
    context = dict(context)
    last = now
    spent = False

    def tick():
        nonlocal last
        t = clock()
        need(type(t) is int and last <= t < context["expires_at"], "clock_fence")
        last = t

    def bounded(route, timeout, cap):
        nonlocal spent
        need(not spent, "terminal")
        tick()
        left = context["expires_at"] - last
        try:
            result = exchange(route, float(min(timeout, left)), cap)
            tick()
            return result
        except Exception:
            spent = True
            raise

    receipt = p2.preview(planner, transport, ns, scope, bounded)
    tick()
    spent = True
    need(receipt["repository"] == REPO and receipt["repository_id"] == RID
         and receipt["base"] == scope["sha"]
         and receipt["status"] in ("PROPOSAL_ONLY", "NO_CHANGE")
         and receipt["writer_authority"] is False
         and receipt["actual_provider_calls"] is False
         and receipt["runtime_schedule"] is False
         and receipt["live_transport_verified"] is False, "receipt_scope")
    # Grant receipt is explicitly only a synthetic invocation witness. No durable
    # global authorization/CAS or effective hosted token permission is claimed.
    return {"evidence": "SYNTHETIC_PHI_ONLY", "status": receipt["status"],
            "writer_authority": False, "actual_provider_calls": False,
            "runtime_schedule": False, "permission_verified": False,
            "base": scope["sha"], "run_id": context["run_id"], "attempt": 1,
            "issued_at": context["issued_at"], "expires_at": context["expires_at"],
            "plan": receipt}


if __name__ == "__main__":
    raise SystemExit("HOLD: inactive synthetic-only Phi reader; no live CLI")
