"""Bind the inactive ForkLens profile to observed workflow bytes and pure evidence tests."""
from __future__ import annotations

import hashlib
import importlib
import itertools
import json
import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
GATE = ROOT / "verification" / "merge-gate"
sys.path.insert(0, str(GATE))
decision = importlib.import_module("decision")
collector = importlib.import_module("github_collector")
REPO = "altsun/forklens"
BASE = "4f5da4e74de7daaebeb773864d7aed0269a4fbe6"
CI_SHA = "d850840e358972a5b61aee35f74ba1217589fa4f06b38d71901d6759d84fc01d"
CI_BLOB = "b07f3b5d37c64ec6044360c5883d496eefe479af"
WF_PATH = ".github/workflows/ci.yml"
WF_ID = 470313304
HEAD = "a" * 40
PR = 999
PROFILE = ROOT / "merge-gate" / "profiles" / "forklens.json"


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def expected():
    # Independent literal observed identity (not computed from the candidate profile).
    return {
        "schema_version": 1,
        "repository": REPO,
        "base_branch": "main",
        "enforcement_mode": "WORKFLOW_READY",
        "gate_check_name": "agent-ops / quality-gate",
        "required_workflows": [{
            "id": "forklens-tests", "workflow_id": WF_ID, "name": "Tests",
            "path": WF_PATH, "file_sha256": CI_SHA, "required_jobs": ["offline"],
        }],
        "required_review": {
            "enabled": True,
            "allowed_associations": ["OWNER", "MEMBER", "COLLABORATOR"],
            "allow_same_account_reviewer": True,
        },
        "advisory_workflows": [
            {"workflow_id": 471665462, "name": "ScanCode license inventory (advisory)",
             "path": ".github/workflows/scancode-license-inventory.yml"},
            {"workflow_id": 475618942, "name": "CodeQL",
             "path": "dynamic/github-code-scanning/codeql"},
        ],
        "local_profile": {"path": ".github/merge-gate/profile.v1.json", "required": True},
    }


def identity(profile, raw):
    if canonical(profile) != canonical(expected()):
        return "profile"
    if hashlib.sha256(raw).hexdigest() != CI_SHA:
        return "workflow-digest"
    oid = hashlib.sha1(f"blob {len(raw)}\0".encode()+raw, usedforsecurity=False).hexdigest()
    if oid != CI_BLOB:
        return "workflow-blob"
    return "PASS"


def ctx(draft=False):
    return {"repository": REPO, "pr": PR, "head_sha": HEAD, "base_sha": BASE,
            "event": "pull_request", "draft": draft, "author_login": "synthetic-author"}


def fresh_job():
    return {"id": 101, "name": "offline", "status": "completed", "conclusion": "success",
            "head_sha": HEAD, "run_id": 10, "run_attempt": 1}


def fresh_run():
    return {"id": 10, "run_attempt": 1, "run_number": 1, "created_at": "2027-01-01T00:00:00Z",
            "head_sha": HEAD, "event": "pull_request", "status": "completed",
            "conclusion": "success", "repository": REPO, "pull_request_number": PR,
            "jobs": [fresh_job()]}


def workflow_case(case):
    w = {"workflow_id": WF_ID, "path": WF_PATH, "file_sha256": CI_SHA,
         "runs": [fresh_run()]}
    r = w["runs"][0]
    j = r["jobs"][0]
    if case == "missing":
        return []
    if case == "wrong-id":
        w["workflow_id"] = 470417605  # Manual Pages must never replace Tests.
    elif case == "wrong-path":
        w["path"] = ".github/workflows/pages.yml"
    elif case == "wrong-digest":
        w["file_sha256"] = "0" * 64
    elif case == "no-job":
        r["jobs"] = []
    elif case == "other-job":
        j["name"] = "unrelated"
    elif case == "duplicate-job":
        r["jobs"].append({**j, "id": 102})
    elif case in ("failed-job", "skipped-job", "neutral-job", "unknown-job"):
        j["conclusion"] = {"failed-job":"failure", "skipped-job":"skipped",
                           "neutral-job":"neutral", "unknown-job":"future"}[case]
    elif case in ("queued-run", "pending-run"):
        r["status"] = "queued" if case == "queued-run" else "in_progress"
        r["conclusion"] = None
    elif case == "stale-run":
        r["head_sha"] = "b" * 40
    elif case == "wrong-event":
        r["event"] = "push"
    elif case == "wrong-repo":
        r["repository"] = "altsun/other"
    elif case == "wrong-pr":
        r["pull_request_number"] = PR + 1
    elif case == "wrong-job-head":
        j["head_sha"] = "b" * 40
    elif case == "wrong-job-attempt":
        j["run_attempt"] = 2
    elif case in ("cancelled-run", "timed-out-run"):
        r["conclusion"] = "cancelled" if case == "cancelled-run" else "timed_out"
    elif case in ("latest-fails", "latest-passes"):
        r2 = deepcopy(r)
        r2.update(run_attempt=2, created_at="2027-01-01T00:01:00Z")
        r2["jobs"][0]["run_attempt"] = 2
        failing = r2 if case == "latest-fails" else r
        failing["jobs"][0]["conclusion"] = "failure"
        w["runs"].append(r2)
    elif case == "duplicate-workflow":
        return [w, deepcopy(w)]
    elif case != "valid":
        raise ValueError(case)
    return [w]


def review_case(case):
    r = {"schema_version": 1, "repository": REPO, "pr": PR, "head_sha": HEAD,
         "verdict": "APPROVE", "reviewer": "synthetic separate review",
         "reviewer_login": "synthetic-author", "independence": "separate-run",
         "comment_id": 1, "author_association": "OWNER"}
    if case == "missing":
        return []
    if case == "stale":
        r["head_sha"] = "b" * 40
    elif case == "blocked":
        r["verdict"] = "BLOCK"
    elif case == "bad-association":
        r["author_association"] = "CONTRIBUTOR"
    elif case == "bad-independence":
        r["independence"] = "unknown"
    elif case == "wrong-pr":
        r["pr"] = PR + 1
    elif case != "valid":
        raise ValueError(case)
    return [r]


WF_ORACLE = {
    "valid": "ELIGIBLE", "missing": "HOLD", "wrong-id": "HOLD", "wrong-path": "BLOCK",
    "wrong-digest": "BLOCK", "no-job": "HOLD", "other-job": "HOLD",
    "duplicate-job": "BLOCK", "failed-job": "BLOCK", "skipped-job": "BLOCK",
    "neutral-job": "HOLD", "unknown-job": "HOLD", "queued-run": "HOLD",
    "pending-run": "HOLD", "stale-run": "HOLD", "wrong-event": "HOLD",
    "wrong-repo": "HOLD", "wrong-pr": "HOLD", "wrong-job-head": "BLOCK",
    "wrong-job-attempt": "BLOCK", "cancelled-run": "BLOCK", "timed-out-run": "BLOCK",
    "latest-fails": "BLOCK", "latest-passes": "ELIGIBLE", "duplicate-workflow": "BLOCK",
}
REVIEW_ORACLE = {
    "valid": "ELIGIBLE", "missing": "HOLD", "stale": "HOLD", "blocked": "BLOCK",
    "bad-association": "BLOCK", "bad-independence": "BLOCK", "wrong-pr": "BLOCK",
}


def data(w, review, advisory):
    # Even an apparent successful advisory with the mandatory workflow ID
    # must not rescue an absent/failing mandatory record.
    a = [] if advisory == "absent" else [
        {"workflow_id": WF_ID, "name": "Tests", "conclusion": advisory, "mandatory": False},
        {"workflow_id": 471665462, "conclusion": advisory, "mandatory": False},
        {"workflow_id": 475618942, "conclusion": advisory, "mandatory": False},
    ]
    return {"repository": REPO, "pr": PR, "head_sha": HEAD,
            "workflows": workflow_case(w), "reviews": review_case(review), "advisory": a}


def oracle(w, review, draft):
    if draft:
        return "HOLD"
    pair = (WF_ORACLE[w], REVIEW_ORACLE[review])
    if "BLOCK" in pair:
        return "BLOCK"
    if "HOLD" in pair:
        return "HOLD"
    return "ELIGIBLE"


def evaluate(module, profile, policy, w="valid", review="valid", advisory="absent", draft=False):
    return module.evaluate(profile, data(w, review, advisory), ctx(draft), policy)["decision"]


def local_fixture():
    return {"schema_version": 1, "repository": REPO,
            "required_jobs": [{"workflow_path": WF_PATH, "name": "offline"}],
            "test_commands": ["npm test", "npm run verify"]}


def local_controls(profile):
    local = local_fixture()
    require(decision.apply_local_profile(profile, local) == profile, "local positive")
    controls = [
        {**local, "repository": "altsun/other"},
        {**local, "required_jobs": [{"workflow_path": WF_PATH, "name": "other-job"}]},
        {**local, "required_jobs": [{"workflow_path": ".github/workflows/pages.yml",
                                    "name": "offline"}]},
        {**local, "required_jobs": local["required_jobs"] * 2},
        {**local, "test_commands": []},
        {**local, "schema_version": 2},
    ]
    for candidate in controls:
        try:
            decision.apply_local_profile(profile, candidate)
        except ValueError:
            continue
        require(False, "invalid additive local inventory was accepted")
    return len(controls)


class AbsentLocal:
    """Inert collector transport. No GitHub client, token, or network."""
    def __init__(self):
        self.calls = []

    def get_json(self, path):
        self.calls.append(("pr", path))
        require(path == f"/repos/{REPO}/pulls/{PR}", "unexpected request")
        return {"number": PR, "state": "open", "draft": False,
                "base": {"sha": BASE, "ref": "main", "repo": {"full_name": REPO}},
                "head": {"sha": HEAD, "repo": {"full_name": REPO}}, "user": {"login": "fixture"}}

    def get_content_json(self, repository, path, revision):
        self.calls.append(("local", repository, path, revision))
        require((repository, path, revision) ==
                (REPO, ".github/merge-gate/profile.v1.json", BASE), "unexpected local read")
        return None


def inactive(profile):
    client = AbsentLocal()
    try:
        collector.collect_evidence(client, REPO, PR, profile, expected_head_sha=HEAD)
    except collector.EvidenceUnavailable as exc:
        require(str(exc) == "consumer local profile is absent at the base revision",
                "wrong inactive failure")
    else:
        require(False, "missing local profile allowed evidence collection")
    require(len(client.calls) == 2, "inactive collector attempted extra work")


def identity_controls(profile, raw):
    variants = []
    for key, val in (("repository", "altsun/other"), ("base_branch", "other"),
                     ("schema_version", True), ("enforcement_mode", "AGENT_ENFORCED")):
        p = deepcopy(profile)
        p[key] = val
        variants.append(p)
    for key, val in (("workflow_id", 470417605), ("name", "Publish Pages"),
                     ("file_sha256", "a" * 64), ("required_jobs", ["other-job"])):
        p = deepcopy(profile)
        p["required_workflows"][0][key] = val
        variants.append(p)
    p = deepcopy(profile)
    p["required_review"]["enabled"] = False
    variants.append(p)
    p = deepcopy(profile)
    p["local_profile"]["required"] = False
    variants.append(p)
    p = deepcopy(profile)
    p["advisory_workflows"] = []
    variants.append(p)
    for p in variants:
        require(identity(p, raw) == "profile", "profile drift accepted")
    require(identity(profile, raw + b"\n") == "workflow-digest", "wrong CI bytes accepted")
    return len(variants) + 1


def mutants(profile, policy):
    source = (GATE / "decision.py").read_text(encoding="utf-8")
    controls = [
        ('if workflow.get("file_sha256") != requirement["file_sha256"]:',
         "if False:", "wrong-digest", "valid", False),
        ("review = _review_requirement(profile, evidence, context)",
         "review = None", "valid", "missing", False),
        ("found = by_name.get(name, [])", "found = jobs[:1]", "other-job", "valid", False),
        ('if context["draft"]:', "if False:", "valid", "valid", True),
    ]
    for before, after, w, review, draft in controls:
        require(source.count(before) == 1, "actual mutation identity")
        namespace = {}
        exec(compile(source.replace(before, after, 1), "<offline-mutant>", "exec"), namespace)
        require(namespace["evaluate"](profile, data("valid", "valid", "absent"), ctx(), policy)
                ["decision"] == "ELIGIBLE", "mutant positive")
        require(evaluate(decision, profile, policy, w, review, draft=draft) != "ELIGIBLE",
                "baseline negative")
        require(namespace["evaluate"](profile, data(w, review, "absent"), ctx(draft), policy)
                ["decision"] == "ELIGIBLE", "mutant not witnessed")
    return len(controls)


def main():
    profile = collector.strict_json(PROFILE.read_text(encoding="utf-8"))
    raw = (HERE / "ci.yml.txt").read_bytes()
    require(identity(profile, raw) == "PASS", "canonical profile/CI identity mismatch")
    policy = collector.strict_json((ROOT / "merge-gate/policy.v1.json").read_text(encoding="utf-8"))
    worlds = admitted = fp = fn = mismatch = 0
    for w, review, a, draft in itertools.product(
        WF_ORACLE, REVIEW_ORACLE, ("absent", "success", "failure"), (False, True)
    ):
        want = oracle(w, review, draft)
        got = evaluate(decision, profile, policy, w, review, a, draft)
        worlds += 1
        admitted += int(got == "ELIGIBLE")
        fp += int(got == "ELIGIBLE" and want != "ELIGIBLE")
        fn += int(got != "ELIGIBLE" and want == "ELIGIBLE")
        mismatch += int(got != want)
    require(worlds == 1050 and admitted == 6 and not (fp or fn or mismatch), "oracle mismatch")
    inactive(profile)
    print(json.dumps({"status":"PASS","worlds":worlds,"admitted":admitted,"fp":fp,"fn":fn,
                      "decision_mismatches":mismatch,"local_negatives":local_controls(profile),
                      "identity_negatives":identity_controls(profile, raw),
                      "actual_evaluator_mutants_killed":mutants(profile,policy),
                      "missing_local":"HOLD","authority":"NONE"}, sort_keys=True))


if __name__ == "__main__":
    main()
