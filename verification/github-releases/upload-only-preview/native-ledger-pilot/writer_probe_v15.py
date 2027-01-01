"""Inactive V15 conditional synthetic CAS probe; no real defaults or CLI."""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bridge as b
import diagnostic_precheck_v14 as v14
import expiring_preview as prior
import hosted_cli as h
import ruleset_dual_v14 as dual
from check import digest, enc, hex64, need, oid, positive, sha
from native_adapter import strict_json
from ruleset_semantic import CachedReader

KIND = "ledger-conditional-synthetic-cas-v15"
OBSERVATION = {
    "run_id": 53115402724,
    "source": "f2bdf1d7433d11572a61dfb32f70684d835f1b1a",
    "receipt_sha256": "d72b1f0df7a7d963cd9ccc7c3dfa3880f091a39bca0760b7853367e5e6c50c61",
    "write_authority": False,
}
DECLARED = {"contents": "write", "actions": "read"}
EXTRA = {
    "workflow_sha", "workflow_blob", "issued_at", "expires_at", "operator_sha256",
    "allow_hidden_bypass_probe", "owner_public_raw", "ruleset_semantic_public_sha256",
    "owner_history", "owner_history_sha256", "prior_read_only_observation",
    "declared_writer_permissions", "actual_writer_token_scope", "max_pair_requests",
    "max_artifact_bytes", "conditional_synthetic_only", "allow_owner_self_review",
}
FLAGS = frozenset({
    "owner_no_bypass_confirmed", "admin_bypass_disabled", "source_reviewed",
    "no_competing_runs_confirmed", "free_budget_confirmed", "conditional_pair_accepted",
    "signer_discovery_accepted", "error_discovery_accepted", "repo_wide_ceiling_accepted",
    "no_unexpected_triggers_confirmed", "single_nonreentrant_job_confirmed",
})
SHARED = v14.SHARED | {
    "prior_read_only_observation", "declared_writer_permissions", "actual_writer_token_scope",
    "max_pair_requests", "max_artifact_bytes", "conditional_synthetic_only", "allow_owner_self_review",
}
HOLD = {"result": "HOLD", "write_authority": False, "actual_writer_token_scope": "UNKNOWN"}


def same(a, b):
    return enc(a) == enc(b)


def validate(grant, now):
    need(type(grant) is dict and set(grant) == {"kind", "setup", "operator"}
         and grant["kind"] == KIND, "v15-version")
    s, o = grant["setup"], grant["operator"]
    need(type(s) is dict and set(s) == set(v14.SCOPE) | EXTRA
         and type(o) is dict and set(o) == SHARED | FLAGS | {"checked_at", "evidence_sha256"},
         "v15-shape")
    need(all(same(s[k], val) for k, val in v14.SCOPE.items())
         and all(same(o[k], s[k]) for k in SHARED)
         and all(o[k] is True for k in FLAGS), "v15-scope")
    need(same(s["prior_read_only_observation"], OBSERVATION)
         and same(s["declared_writer_permissions"], DECLARED)
         and s["actual_writer_token_scope"] == "UNKNOWN"
         and type(s["max_pair_requests"]) is int and s["max_pair_requests"] == 2
         and type(s["max_artifact_bytes"]) is int and s["max_artifact_bytes"] == 8192
         and s["conditional_synthetic_only"] is True and s["allow_owner_self_review"] is True
         and type(s["allow_hidden_bypass_probe"]) is bool, "v15-conditional")
    need(oid(s["workflow_sha"]) and hex64(s["workflow_blob"]) and hex64(o["evidence_sha256"])
         and hex64(s["operator_sha256"]) and digest(o) == s["operator_sha256"]
         and all(positive(x) for x in (s["issued_at"], s["expires_at"], o["checked_at"], now))
         and s["issued_at"] <= o["checked_at"] <= now < s["expires_at"]
         and 0 < s["expires_at"] - s["issued_at"] <= 900, "v15-time-binding")
    need(same(s["owner_public_raw"], v14.OWNER_PUBLIC)
         and v14.digest(s["owner_public_raw"]) == s["ruleset_public_sha256"]
         and v14.digest(v14.semantic_public(s["owner_public_raw"])) == s["ruleset_semantic_public_sha256"]
         and same(s["owner_history"], v14.OWNER_HISTORY)
         and v14.digest(s["owner_history"]) == s["owner_history_sha256"], "v15-owner-binding")
    return s, o


def legacy_setup(s):
    # Exact original bridge data shape, not its legacy operator assertion.
    # Do not call legacy admit/setup_from_input or create a true
    # native_job_token_scope_confirmed/native_token_scope_confirmed bit.
    legacy = {k: s[k] for k in b.SETUP_KEYS if k in s}
    legacy.update(operator_setup_sha256=s["operator_sha256"],
                  exact_two_synthetic_writes_accepted=True,
                  signer_discovery_accepted=True, error_discovery_accepted=True)
    b.validate_setup(legacy)
    return legacy


def typed_read(key, row):
    """Close loose numeric equality at all inherited V15-consumed read gates.

    Original frozen source stays unchanged. Identity integers are positive;
    counts are nonnegative. Explicit bool/float aliases never match.
    """
    def ids(*values):
        need(all(positive(v) for v in values), "v15-typed-observation")
    def count(value):
        need(type(value) is int and 0 <= value <= 2**63 - 1, "v15-typed-count")
    if key == "repo":
        ids(row["id"], row["owner"]["id"])
    elif key == "run":
        ids(row["id"], row["run_attempt"], row["repository"]["id"], row["head_repository"]["id"],
            row["actor"]["id"], row["triggering_actor"]["id"])
    elif key == "jobs":
        count(row["total_count"])
        for job in row["jobs"]:
            ids(job["id"], job["run_id"])
    elif key == "rules":
        for rule in row:
            ids(rule["ruleset_id"])
    elif key == "ruleset":
        ids(row["id"])
    elif key == "environment":
        ids(row["id"])
        policy = row["deployment_branch_policy"]
        need(type(policy) is dict and set(policy) == {"protected_branches", "custom_branch_policies"}
             and all(type(policy[k]) is bool for k in policy), "v15-typed-environment-policy")
        for rule in row["protection_rules"]:
            if rule["type"] == "required_reviewers":
                for reviewer in rule["reviewers"]:
                    ids(reviewer["reviewer"]["id"])
    elif key in {"environment_branches", "target_runs"}:
        count(row["total_count"])

class PairedProjection:
    """Each real read fenced; only fully validated consecutive pair projected."""
    def __init__(self, reader, s, o, clock):
        self.reader, self.s, self.o, self.clock = reader, s, o, clock
        self.calls = 0
        self.pending = None
        self.receipts = []

    def get(self, key, value=None):
        self.clock()
        need(self.calls < b.READ_CALLS, "v15-read-cap")
        need(self.pending is None or key == "ruleset", "v15-pair-order")
        need(key != "ruleset" or self.pending is not None, "v15-pair-order")
        self.calls += 1
        raw = copy.deepcopy(self.reader.get(key, value))
        self.clock()
        typed_read(key, raw)
        if key == "rules":
            self.pending = copy.deepcopy(raw)
        elif key == "ruleset":
            rules = self.pending
            self.pending = None
            replay = CachedReader(rules, copy.deepcopy(raw))
            _, receipt = dual.read_rules(replay, self.s, self.o)
            need(replay.index == 2, "v15-pair-consumed")
            projected = copy.deepcopy(raw)
            for field in ("created_at", "updated_at"):
                projected[field] = self.s["owner_public_raw"][field]
            self.receipts.append(receipt)
            raw = projected
        return raw


def begin(grant, context, phase, reader_factory, clock):
    temporal = h.InvocationClock(clock)
    now = temporal.tick()
    s, o = validate(grant, now)
    temporal.arm(s)
    l = legacy_setup(s)
    b.verify_context(l, context, phase)
    temporal.tick()
    # Only caller-injected factory; no token or provider selected here.
    reader = PairedProjection(reader_factory(l, context), s, o, temporal.tick)
    prior.exact_live_fence(reader, l, context)
    return s, o, l, reader, temporal


def prepare(grant, context, reader_factory, clock):
    grant, context = copy.deepcopy((grant, context))
    s, _, l, reader, temporal = begin(grant, context, "prepare", reader_factory, clock)
    observed = temporal.tick()
    snap = b.shared_snapshot(reader, l, context, "prepare")
    need(len(reader.receipts) == 1, "prepare-pair")
    prior.exact_live_fence(reader, l, context)
    temporal.tick()
    raw = enc({"schema": KIND, "grant_sha256": digest(grant), "run_id": context["run_id"],
               "attempt": 1, "prepare_id": snap["prepare_id"], "pilot_name": "pilot",
               "prepared_at": observed, "protection": snap["protection"],
               "comparison": reader.receipts[0]})
    need(0 < len(raw) <= s["max_artifact_bytes"], "v15-manifest-limit")
    return raw


def approval_comment(raw, artifact_id, artifact_sha, run_id):
    need(type(raw) is bytes and 0 < len(raw) <= 8192 and sha(raw) == artifact_sha
         and positive(artifact_id) and positive(run_id), "v15-artifact")
    return "ledger-cas-pilot-grant:" + b.approval_digest(raw, artifact_id, artifact_sha, run_id)


def admit(grant, context, raw, artifact_id, artifact_sha, reader_factory, clock):
    grant, context = copy.deepcopy((grant, context))
    s, _, l, reader, temporal = begin(grant, context, "pilot", reader_factory, clock)
    started = temporal.tick()
    approval = approval_comment(raw, artifact_id, artifact_sha, context["run_id"])
    m = strict_json(raw)
    need(type(m) is dict and raw == enc(m)
         and set(m) == {"schema", "grant_sha256", "run_id", "attempt", "prepare_id",
                        "pilot_name", "prepared_at", "protection", "comparison"}
         and m["schema"] == KIND and m["grant_sha256"] == digest(grant)
         and positive(m["run_id"]) and m["run_id"] == context["run_id"] and type(m["attempt"]) is int and m["attempt"] == 1
         and m["pilot_name"] == "pilot" and positive(m["prepare_id"]) and positive(m["prepared_at"])
         and s["issued_at"] <= m["prepared_at"] <= started < s["expires_at"], "v15-manifest-binding")
    a = reader.get("artifact", artifact_id)
    need(positive(a.get("id")) and a.get("id") == artifact_id and a.get("name") == b.ARTIFACT and a.get("expired") is False
         and a.get("digest") == "sha256:" + artifact_sha and positive(a.get("size_in_bytes")) and a.get("size_in_bytes") == len(raw)
         and positive(a.get("workflow_run", {}).get("id")) and a["workflow_run"]["id"] == context["run_id"]
         and a["workflow_run"].get("head_sha") == s["workflow_sha"]
         and positive(a["workflow_run"].get("repository_id")) and a["workflow_run"]["repository_id"] == b.REPO_ID
         and positive(a["workflow_run"].get("head_repository_id")) and a["workflow_run"]["head_repository_id"] == b.REPO_ID, "v15-artifact-observation")
    jobs = b.shared_snapshot(reader, l, context, "pilot")
    # Raw provider encodings may vary across jobs; semantic/owner binding and
    # full original protection receipt must remain identical.
    need(len(reader.receipts) == 1 and jobs["prepare_id"] == m["prepare_id"]
         and same(jobs["protection"], m["protection"]), "v15-protection-drift")
    old, current = m["comparison"], reader.receipts[0]
    need(type(old) is dict and set(old) == set(current)
         and all(same(old[k], current[k]) for k in current
                 if k not in {"job_raw_public_sha256", "timestamps"})
         and set(old["timestamps"]) == {"created_at", "updated_at"}
         and all(type(old["timestamps"][k]) is dict
                 and set(old["timestamps"][k]) == {"comparison", "owner_raw_sha256", "job_raw_sha256"}
                 and old["timestamps"][k]["owner_raw_sha256"] == current["timestamps"][k]["owner_raw_sha256"]
                 and hex64(old["timestamps"][k]["job_raw_sha256"])
                 and old["timestamps"][k]["comparison"] in {"raw-exact", "equivalent-instant"}
                 and (old["timestamps"][k]["comparison"] == "raw-exact")
                 == (old["timestamps"][k]["owner_raw_sha256"] == old["timestamps"][k]["job_raw_sha256"])
                 for k in old["timestamps"])
         and hex64(old["job_raw_public_sha256"]), "v15-prepare-comparison")
    b.verify_approval(reader.get("approvals"), l, approval.split(":", 1)[1])
    admitted = temporal.tick()
    exact = {"grant_sha256": approval.split(":", 1)[1], "setup_sha256": digest(l),
             "run_id": context["run_id"], "attempt": 1, "pilot_job_id": jobs["pilot_id"],
             "artifact_id": artifact_id, "manifest_sha256": sha(raw), "issued_at": s["issued_at"],
             "prepared_at": m["prepared_at"], "invocation_started_at": started,
             "admitted_at": admitted, "expires_at": s["expires_at"], "genesis": s["genesis"],
             "target_ref": s["target_ref"], "discovery_only": True, "protection": jobs["protection"]}
    admission = {**exact, "admission_sha256": digest(exact)}
    prior.exact_live_fence(reader, l, context)
    need(b.current_ref(reader) == s["genesis"], "v15-prewrite-genesis")
    temporal.tick()
    return l, reader, temporal, admission


def strict_claim_echo(one_use):
    """Validate typed canonical claim echo before the legacy pair can send."""
    def consume(claim):
        expected = copy.deepcopy(claim)
        got = one_use(copy.deepcopy(claim))
        need(type(got) is dict and same(got, {**expected, "newly_consumed": True}),
             "v15-typed-claim-echo")
        return got
    return consume

def probe(grant, context, raw, artifact_id, artifact_sha, reader_factory, transport_factory, one_use, clock):
    """Only injected inert factories in this source preview; no native CLI binding."""
    try:
        l, reader, temporal, admission = admit(grant, context, raw, artifact_id, artifact_sha,
                                                reader_factory, clock)
        # Fixed existing pair executor consumes before dispatch. No retry.
        result = b.execute_discovery(reader, l, admission, transport_factory(l, admission),
                                     strict_claim_echo(one_use), lambda e, r: {}, temporal.tick)
        if result["result"] == "HOLD":
            return dict(HOLD)
        need(len(reader.receipts) == 2, "v15-post-pair")
        # Preserve digest and fixed booleans; no untrusted arbitrary machine
        # category string can become a published receipt.
        if result.get("error") is not None:
            error = result["error"]
            need(type(error) is dict and set(error) == {"response_sha256", "category", "mutation_path",
                 "expected_head_mentioned", "expected_head_phrase"}
                 and hex64(error["response_sha256"])
                 and all(type(error[k]) is bool for k in ("mutation_path", "expected_head_mentioned", "expected_head_phrase")),
                 "v15-error-shape")
            result["error"] = {**error, "category": "UNCLASSIFIED" if error["category"] is not None else None}
        return {**result, "write_authority": False, "actual_writer_token_scope": "UNKNOWN",
                "admission_comparison_sha256": digest(reader.receipts[0]),
                "post_comparison_sha256": digest(reader.receipts[1])}
    except Exception:
        return dict(HOLD)


if __name__ == "__main__":
    print('{"actual_writer_token_scope":"UNKNOWN","result":"HOLD","write_authority":false}')
    sys.exit(2)
