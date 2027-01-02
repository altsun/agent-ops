"""Known-answer synthetic post-merge CI profile and real Git source proof."""
from __future__ import annotations

import hashlib
import json
import tempfile
from copy import deepcopy
from dataclasses import replace
from itertools import product
from pathlib import Path

import postmerge_profile as pm
from check import check, run
from check_guarded import load_mutant
from decision import git
from remote_snapshot import Unknown

REPO = "synthetic/repo"
PUSH = ".github/workflows/ci.yml"
PR = ".github/workflows/pr.yml"
BUILD = ".github/workflows/build.yml"
POLICY_PATH = ".agentops/postmerge-policy.json"
PREFIX = "repos/" + REPO
PUSH_BYTES = b"""name: checks
on:
  push:
    branches: [main]
  pull_request:
jobs:
  client:
    name: client (${{ matrix.os }})
    strategy:
      matrix:
        include:
          - os: linux
          - os: windows
    runs-on: ubuntu-latest
  gate:
    runs-on: ubuntu-latest
  fixture:
    if: github.event_name == 'pull_request'
    runs-on: ubuntu-latest
"""
PR_BYTES = b"""name: PR only
on:
  pull_request:
jobs:
  benchmark:
    runs-on: ubuntu-latest
"""
BUILD_BYTES = b"""name: build
on:
  push:
    branches: [main]
jobs:
  build:
    runs-on: ubuntu-latest
"""
REQUIRED = ["client (linux)", "client (windows)", "gate"]
EXCLUDED = [{"name": "fixture", "reason": "JOB_PR_ONLY"}]
INVENTORY = ((42, PUSH), (43, PR), (44, BUILD))


def canonical(value):
    # Fixture serialization is independent of the implementation entrypoint.
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()


def hash_(data):
    return hashlib.sha256(data).hexdigest()


def require_git(repo, *args):
    result = git(repo, *args)
    check(result.returncode == 0, "synthetic Git command")
    return result.stdout


def sources_at(repo, commit):
    # Actual exact Git object identity and path membership, never a worktree read.
    rows = require_git(repo, "ls-tree", "-r", "-z", commit, "--", ".github/workflows")
    result = []
    for row in rows.split(b"\0"):
        if not row:
            continue
        metadata, path = row.split(b"\t", 1)
        mode, kind, oid = metadata.decode("ascii").split()
        check(kind == "blob" and mode == "100644", "ordinary workflow blob")
        content = require_git(repo, "cat-file", "blob", oid)
        result.append(pm.Source(REPO, 1, commit, path.decode("ascii"), mode, oid, content))
    return tuple(result)


def build_profile(sources, policy_revision, policy_sha):
    by_path = {source.path: source for source in sources}
    return {"version": 1, "mode": "SYNTHETIC_ONLY", "repository": REPO, "repository_id": 1,
            "target": "main", "integration": sources[0].integration,
            "policy_revision": policy_revision, "policy_sha256": policy_sha,
            "workflows": [
                {"id": 42, "path": PUSH, "blob_sha": by_path[PUSH].blob_sha,
                 "sha256": hash_(by_path[PUSH].raw), "kind": "REQUIRED_PUSH",
                 "required": list(REQUIRED), "excluded": deepcopy(EXCLUDED)},
                {"id": 43, "path": PR, "blob_sha": by_path[PR].blob_sha,
                 "sha256": hash_(by_path[PR].raw), "kind": "EXCLUDED_PR_ONLY",
                 "required": [], "excluded": [{"name": "benchmark", "reason": "WORKFLOW_PR_ONLY"}]},
                {"id": 44, "path": BUILD, "blob_sha": by_path[BUILD].blob_sha,
                 "sha256": hash_(by_path[BUILD].raw), "kind": "REQUIRED_PUSH",
                 "required": ["build"], "excluded": []},
            ]}


def policy_bytes(profile):
    return canonical({k: profile[k] for k in
                      ("version", "mode", "repository", "repository_id", "target", "workflows")})


def run_key(integration, workflow_id=42):
    return (f"{PREFIX}/actions/workflows/{workflow_id}/runs?"
            f"head_sha={integration}&event=push&per_page=100")


def jobs_key(run_id=71, attempt=1):
    return f"{PREFIX}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100"


def data_for(integration, *, omit=False, run_id=71, attempt=1):
    names = REQUIRED if omit else REQUIRED + ["fixture"]
    return {
        f"{PREFIX}/actions/workflows/42": {"id": 42, "path": PUSH, "state": "active"},
        f"{PREFIX}/actions/workflows/43": {"id": 43, "path": PR, "state": "active"},
        f"{PREFIX}/actions/workflows/44": {"id": 44, "path": BUILD, "state": "active"},
        run_key(integration, 44): [{"total_count": 1, "workflow_runs": [{
            "id": 73, "workflow_id": 44, "repository": {"id": 1, "full_name": REPO},
            "path": BUILD, "event": "push", "head_sha": integration, "head_branch": "main",
            "run_attempt": 1, "status": "completed", "conclusion": "success",
        }]}],
        jobs_key(73): [{"total_count": 1, "jobs": [
            {"id": 90, "name": "build", "head_sha": integration, "run_id": 73,
             "run_attempt": 1, "status": "completed", "conclusion": "success"}]}],
        run_key(integration): [{"total_count": 1, "workflow_runs": [{
            "id": run_id, "workflow_id": 42, "repository": {"id": 1, "full_name": REPO},
            "path": PUSH, "event": "push", "head_sha": integration, "head_branch": "main",
            "run_attempt": attempt, "status": "completed", "conclusion": "success",
        }]}],
        jobs_key(run_id, attempt): [{"total_count": len(names), "jobs": [
            {"id": 80 + i, "name": name, "head_sha": integration, "run_id": run_id,
             "run_attempt": attempt, "status": "completed",
             "conclusion": "skipped" if name == "fixture" else "success"}
            for i, name in enumerate(names)]}],
    }


def verdict(result):
    check(result["decision"] == "HOLD" and result["apply_authorized"] is False
          and result["live_authority"] is False, "preview invented cleanup authority")
    return result["evidence_matched"]


def invoke(profile, expected, sources, first, second=None, *, implementation=pm.verify):
    raw = canonical(profile)
    return implementation(raw, expected, sources, first, first if second is None else second)


def model(profile, expected, sources):
    fp = fn = allowed = total = 0
    for flags in product((False, True), repeat=7):
        digest_ok, repo_ok, integration_ok, policy_ok, source_ok, jobs_ok, inventory_ok = flags
        row = deepcopy(profile)
        src = sources
        exp = expected
        if not repo_ok:
            row["repository_id"] = True
        if not integration_ok:
            row["integration"] = "c" * 40
        if not policy_ok:
            row["policy_sha256"] = "d" * 64
        if not source_ok:
            src = (replace(sources[0], integration="e" * 40),) + sources[1:]
        if not jobs_ok:
            row["workflows"][0]["required"] = REQUIRED[:-1]
        if not inventory_ok:
            exp = replace(exp, inventory=((42, PUSH),))
        raw = canonical(row)
        exp = replace(exp, profile_sha256=hash_(raw) if digest_ok else "f" * 64)
        try:
            pm.validate(raw, exp, src)
            observed = True
        except Unknown:
            observed = False
        wanted = all(flags)
        fp += observed and not wanted
        fn += wanted and not observed
        allowed += wanted
        total += 1
    check((fp, fn, allowed) == (0, 0, 1), "finite profile model")
    return {"worlds": total, "admitted": allowed, "FP": fp, "FN": fn}


def known_cases(profile, expected, sources, changed_sources):
    integration = expected.integration
    good = data_for(integration)
    cases = [
        ("positive", profile, expected, sources, good, good, True, "SYNTHETIC_MATCH_ONLY"),
        ("excluded absent", profile, expected, sources, data_for(integration, omit=True),
         data_for(integration, omit=True), True, "SYNTHETIC_MATCH_ONLY"),
        ("later attempt", profile, expected, sources, data_for(integration, attempt=2),
         data_for(integration, attempt=2), True, "SYNTHETIC_MATCH_ONLY"),
        ("newer content at wrong revision", profile, expected, changed_sources, good, good,
         False, "SOURCE_INTEGRATION_UNKNOWN"),
        ("second observation changed", profile, expected, sources, good,
         data_for(integration, run_id=72), False, "POSTMERGE_EVIDENCE_CHANGED"),
        ("second excluded disappeared", profile, expected, sources, good,
         data_for(integration, omit=True), False, "POSTMERGE_EVIDENCE_CHANGED"),
    ]
    for field, value, reason in (
        ("repository_id", 1.0, "PROFILE_REPOSITORY_OR_REF"),
        ("integration", "e" * 40, "PROFILE_INTEGRATION"),
        ("policy_revision", "e" * 40, "PROFILE_POLICY_DRIFT"),
        ("target", "other", "PROFILE_REPOSITORY_OR_REF"),
        ("version", True, "PROFILE_VERSION_OR_ENCODING"),
    ):
        p = deepcopy(profile)
        p[field] = value
        exp = replace(expected, profile_sha256=hash_(canonical(p)))
        cases.append((field, p, exp, sources, good, good, False, reason))
    for field, value, reason in (
        ("id", True, "WORKFLOW_IDENTITY_UNKNOWN"),
        ("sha256", "c" * 64, "SOURCE_CONTENT_DRIFT"),
        ("blob_sha", "c" * 40, "SOURCE_CONTENT_DRIFT"),
        ("required", REQUIRED[:-1], "JOB_APPLICABILITY_DRIFT"),
        ("excluded", [], "JOB_APPLICABILITY_DRIFT"),
        ("kind", "EXCLUDED_PR_ONLY", "JOB_APPLICABILITY_DRIFT"),
    ):
        p = deepcopy(profile)
        p["workflows"][0][field] = value
        exp = replace(expected, profile_sha256=hash_(canonical(p)))
        cases.append((field, p, exp, sources, good, good, False, reason))
    for label, variant, reason in (
        ("source file mode", replace(sources[0], mode="120000"), "SOURCE_INTEGRATION_UNKNOWN"),
        ("source repo ID", replace(sources[0], repository_id=True), "SOURCE_INTEGRATION_UNKNOWN"),
        ("source raw", replace(sources[0], raw=sources[0].raw + b"# drift\n"),
         "SOURCE_CONTENT_DRIFT"),
    ):
        cases.append((label, profile, expected, (variant,) + sources[1:], good, good,
                      False, reason))
    for field, value, reason in (
        ("path", PR, "RUN_PATH_OR_REF_DRIFT"),
        ("head_branch", "topic", "RUN_PATH_OR_REF_DRIFT"),
        ("event", "pull_request", "CI_RUN_IDENTITY_MISMATCH"),
        ("head_sha", "f" * 40, "CI_RUN_IDENTITY_MISMATCH"),
        ("workflow_id", 42.0, "CI_RUN_IDENTITY_MISMATCH"),
        ("run_attempt", True, "RUN_PATH_OR_REF_DRIFT"),
        ("status", "in_progress", "CI_RUN_NOT_SUCCESS"),
        ("conclusion", "failure", "CI_RUN_NOT_SUCCESS"),
    ):
        data = deepcopy(good)
        data[run_key(integration)][0]["workflow_runs"][0][field] = value
        cases.append((field, profile, expected, sources, data, data, False, reason))
    for field, value, reason in (
        ("head_sha", "c" * 40, "JOB_INTEGRATION_OR_ATTEMPT_DRIFT"),
        ("run_attempt", 2, "JOB_INTEGRATION_OR_ATTEMPT_DRIFT"),
        ("run_id", True, "JOB_INTEGRATION_OR_ATTEMPT_DRIFT"),
        ("conclusion", "skipped", "CI_JOB_NOT_SUCCESS"),
        ("name", "unexpected", "JOB_INVENTORY_DRIFT"),
        ("status", "queued", "CI_JOB_NOT_SUCCESS"),
    ):
        data = deepcopy(good)
        data[jobs_key()][0]["jobs"][0][field] = value
        cases.append((field, profile, expected, sources, data, data, False, reason))
    data = deepcopy(good)
    data[jobs_key()][0]["jobs"] = data[jobs_key()][0]["jobs"][1:]
    data[jobs_key()][0]["total_count"] -= 1
    cases.append(("missing matrix", profile, expected, sources, data, data,
                  False, "REQUIRED_JOB_MISSING"))
    data = deepcopy(good)
    data[jobs_key()][0]["jobs"][-1]["conclusion"] = "success"
    cases.append(("excluded executed", profile, expected, sources, data, data,
                  False, "EXCLUDED_JOB_UNEXPECTED"))
    data = deepcopy(good)
    data[f"{PREFIX}/actions/workflows/42"]["path"] = PR
    cases.append(("workflow path", profile, expected, sources, data, data,
                  False, "WORKFLOW_METADATA_DRIFT"))
    data = deepcopy(good)
    data[jobs_key()][0]["jobs"][1]["name"] = REQUIRED[0]
    cases.append(("duplicate matrix", profile, expected, sources, data, data,
                  False, "JOB_INVENTORY_DRIFT"))
    data = deepcopy(good)
    data[run_key(integration)][0] = {"total_count": 0, "workflow_runs": []}
    cases.append(("missing run", profile, expected, sources, data, data,
                  False, "CI_RUN_MISSING_OR_AMBIGUOUS"))
    data = deepcopy(good)
    added = deepcopy(data[run_key(integration)][0]["workflow_runs"][0])
    added["id"] = 72
    data[run_key(integration)][0]["workflow_runs"].append(added)
    data[run_key(integration)][0]["total_count"] = 2
    cases.append(("ambiguous attempts", profile, expected, sources, data, data,
                  False, "CI_RUN_MISSING_OR_AMBIGUOUS"))
    data = deepcopy(good)
    data[jobs_key(73)][0]["jobs"][0]["id"] = 83
    cases.append(("cross-workflow excluded ID collision", profile, expected, sources, data, data,
                  False, "GLOBAL_JOB_ID_COLLISION"))
    cases.append(("typed expected inventory", profile,
                  replace(expected, inventory=((42.0, PUSH), (43, PR), (44, BUILD))),
                  sources, good, good, False, "WORKFLOW_EXPECTED_INVENTORY_UNKNOWN"))
    cases.append(("wrong policy bytes", profile,
                  replace(expected, policy_raw=expected.policy_raw + b" "),
                  sources, good, good, False, "POLICY_SOURCE_DRIFT"))
    changed, exp = wrong_typed_policy(profile, expected)
    cases.append(("malformed policy workflow ID", changed, exp, sources, good, good,
                  False, "POLICY_WORKFLOW_DRIFT"))
    data = deepcopy(good)
    data["other"] = {}
    cases.append(("extra unclassified evidence", profile, expected, sources, data, data,
                  False, "COLLECTION_EXTRA_EVIDENCE"))
    fp = fn = 0
    for label, item, exp, src, one, two, wanted, reason in cases:
        result = invoke(item, exp, src, one, two)
        observed = verdict(result)
        fp += observed and not wanted
        fn += wanted and not observed
        check(result["reason"] == reason, f"{label}: {result['reason']} not {reason}")
    check((fp, fn) == (0, 0), "actual projection controls")
    return len(cases)


def classifier_cases():
    check(pm.classify_workflow(PUSH_BYTES, REPO, "main") == (
        "REQUIRED_PUSH", REQUIRED, EXCLUDED), "known job projection")
    checks = [
        (PUSH_BYTES.replace(b"branches: [main]", b"branches: [topic]"), "PUSH_REF_UNPROVEN"),
        (PUSH_BYTES.replace(b"branches: [main]", b"branches: [main]\n    paths: ['src/**']"),
         "PUSH_REF_UNPROVEN"),
        (PUSH_BYTES.replace(b"os: windows", b"os: linux"), "MATRIX_DUPLICATE_OR_UNKNOWN"),
        (PUSH_BYTES.replace(b"os: windows", b"os: true"), "MATRIX_LEG_UNKNOWN"),
        (PUSH_BYTES.replace(b"os: windows", b"os: 7"), "MATRIX_LEG_UNKNOWN"),
        (PUSH_BYTES.replace(b"if: github.event_name == 'pull_request'", b"if: always()"),
         "JOB_APPLICABILITY_UNKNOWN"),
        (PUSH_BYTES.replace(b"  gate:\n", b"  gate:\n    needs: fixture\n"),
         "JOB_SEMANTICS_UNSUPPORTED"),
        (PUSH_BYTES.replace(b"  gate:\n", b"  gate:\n    continue-on-error: true\n"),
         "JOB_SEMANTICS_UNSUPPORTED"),
        (PUSH_BYTES.replace(b"  gate:\n", b"  gate:\n    uses: elsewhere/other.yml\n"),
         "JOB_SEMANTICS_UNSUPPORTED"),
        (PUSH_BYTES.replace(b"  gate:\n", b"  gate:\n    name: gate\n    name: other\n"),
         "WORKFLOW_DUPLICATE_KEY"),
        (PUSH_BYTES.replace(b"  gate:\n", b"  gate: &unknown\n"), "WORKFLOW_ALIAS_OR_TAG"),
        (PR_BYTES.replace(b"  pull_request:", b"  workflow_dispatch:\n  pull_request:"),
         "WORKFLOW_APPLICABILITY_UNKNOWN"),
    ]
    for raw, reason in checks:
        try:
            pm.classify_workflow(raw, REPO, "main")
        except Unknown as error:
            check(str(error) == reason, "classifier refusal reason")
        else:
            raise AssertionError("classifier accepted unsupported semantics")
    return 1 + len(checks)


def wrong_typed_policy(profile, expected):
    item = deepcopy(profile)
    policy = json.loads(policy_bytes(item))
    policy["workflows"][0]["id"] = 42.0
    raw = canonical(policy)
    item["policy_sha256"] = hash_(raw)
    exp = replace(expected, policy_raw=raw, policy_blob_sha=pm.blob_oid(raw),
                  policy_sha256=hash_(raw), profile_sha256=hash_(canonical(item)))
    return item, exp


def approve_fixture_profile(profile, expected):
    # Deliberately internally consistent but possibly incorrect synthetic policy;
    # actual source projection must still independently reject wrong applicability.
    raw = policy_bytes(profile)
    profile["policy_sha256"] = hash_(raw)
    return replace(expected, policy_raw=raw, policy_blob_sha=pm.blob_oid(raw),
                   policy_sha256=hash_(raw), profile_sha256=hash_(canonical(profile)))


def mutations(profile, expected, sources):
    text = Path(pm.__file__).read_text(encoding="utf-8")
    good = data_for(expected.integration)
    cases = []
    wrong = replace(expected, profile_sha256="c" * 64)
    cases.append(("digest(raw) == expected.profile_sha256", "True", profile, wrong,
                  sources, good, good, "PROFILE_DIGEST_UNKNOWN"))
    changed = deepcopy(profile)
    changed["policy_sha256"] = "c" * 64
    exp = replace(expected, profile_sha256=hash_(canonical(changed)))
    cases.append(('profile["policy_sha256"] == expected.policy_sha256', "True", changed, exp,
                  sources, good, good, "PROFILE_POLICY_DRIFT"))
    changed = deepcopy(profile)
    changed["workflows"][0]["sha256"] = "c" * 64
    exp = approve_fixture_profile(changed, expected)
    cases.append(('digest(source.raw) == item["sha256"]', "True", changed, exp,
                  sources, good, good, "SOURCE_CONTENT_DRIFT"))
    new_source = (replace(sources[0], integration="c" * 40),) + sources[1:]
    cases.append(("source.integration == expected.integration", "True", profile, expected,
                  new_source, good, good, "SOURCE_INTEGRATION_UNKNOWN"))
    changed = deepcopy(profile)
    changed["workflows"][0]["required"] = REQUIRED[:2]
    exp = approve_fixture_profile(changed, expected)
    data = deepcopy(good)
    data[jobs_key()][0]["jobs"].pop(2)
    data[jobs_key()][0]["total_count"] -= 1
    cases.append(('(item["kind"], item["required"], item["excluded"]) == projection',
                  "True", changed, exp, sources, data, data, "JOB_APPLICABILITY_DRIFT"))
    data = deepcopy(good)
    data[run_key(expected.integration)][0]["workflow_runs"][0]["path"] = PR
    cases.append(('run.get("path") == item["path"]', "True", profile, expected,
                  sources, data, data, "RUN_PATH_OR_REF_DRIFT"))
    data = deepcopy(good)
    data[jobs_key()][0]["jobs"][-1]["conclusion"] = "success"
    cases.append(('job.get("conclusion") == "skipped"', "True", profile, expected,
                  sources, data, data, "EXCLUDED_JOB_UNEXPECTED"))
    data = deepcopy(good)
    data[jobs_key(73)][0]["jobs"][0]["id"] = 83
    cases.append(("len(client.all_job_ids) == len(set(client.all_job_ids))", "True",
                  profile, expected, sources, data, data, "GLOBAL_JOB_ID_COLLISION"))
    changed, exp = wrong_typed_policy(profile, expected)
    cases.append(('canonical(policy["workflows"]) == canonical(workflows)', "True",
                  changed, exp, sources, good, good, "POLICY_WORKFLOW_DRIFT"))
    cases.append(("first_result == second_result", "True", profile, expected, sources,
                  good, data_for(expected.integration, run_id=72), "POSTMERGE_EVIDENCE_CHANGED"))
    for index, (old, new, p, exp, src, one, two, reason) in enumerate(cases):
        check(text.count(old) == 1, "mutation selector")
        normal = invoke(p, exp, src, one, two)
        check(not verdict(normal) and normal["reason"] == reason, "mutation negative control")
        mutant = load_mutant(text.replace(old, new), "postmerge_" + str(index))
        # Expected/Source are exact typed inputs; construct mutant-local copies.
        exp2 = mutant.Expected(**exp.__dict__)
        src2 = tuple(mutant.Source(**item.__dict__) for item in src)
        check(verdict(invoke(p, exp2, src2, one, two, implementation=mutant.verify)),
              "omission not exposed")
    return len(cases)


def main():
    with tempfile.TemporaryDirectory(prefix="agentops-postmerge-profile-") as temporary:
        repo = Path(temporary)
        require_git(repo, "init", "--initial-branch=main")
        run(repo, "config", "user.name", "Synthetic Fixture")
        run(repo, "config", "user.email", "fixture@example.invalid")
        (repo / ".github/workflows").mkdir(parents=True)
        (repo / PUSH).write_bytes(PUSH_BYTES)
        (repo / PR).write_bytes(PR_BYTES)
        (repo / BUILD).write_bytes(BUILD_BYTES)
        run(repo, "add", "--", PUSH, PR, BUILD)
        run(repo, "commit", "-m", "synthetic initial workflow source")
        initial = sources_at(repo, run(repo, "rev-parse", "HEAD"))
        policy = policy_bytes(build_profile(initial, "a" * 40, "b" * 64))
        (repo / ".agentops").mkdir()
        (repo / POLICY_PATH).write_bytes(policy)
        run(repo, "add", "--", POLICY_PATH)
        run(repo, "commit", "-m", "synthetic approved policy source")
        revision = run(repo, "rev-parse", "HEAD")
        policy_blob = run(repo, "rev-parse", revision + ":" + POLICY_PATH)
        actual_policy = require_git(repo, "cat-file", "blob", policy_blob)
        check(actual_policy == policy, "policy object identity")
        run(repo, "switch", "-c", "topic")
        (repo / "synthetic.txt").write_text("fixture", encoding="utf-8")
        run(repo, "add", "--", "synthetic.txt")
        run(repo, "commit", "-m", "synthetic topic")
        run(repo, "switch", "main")
        run(repo, "merge", "--no-ff", "-m", "synthetic reviewed integration", "topic")
        integration = run(repo, "rev-parse", "HEAD")
        sources = sources_at(repo, integration)
        profile = build_profile(sources, revision, hash_(actual_policy))
        expected = pm.Expected(REPO, 1, "main", integration, revision, hash_(actual_policy),
                               policy_blob, actual_policy, hash_(canonical(profile)), INVENTORY)
        # A new main tip changes workflow content; exact old integration source
        # remains provable. Reading the worktree or latest tip cannot substitute.
        (repo / PUSH).write_bytes(PUSH_BYTES + b"# later revision\n")
        run(repo, "add", "--", PUSH)
        run(repo, "commit", "-m", "synthetic later workflow")
        changed_sources = sources_at(repo, run(repo, "rev-parse", "HEAD"))
        check(sources_at(repo, integration) == sources, "historical object changed")
        result = model(profile, expected, sources)
        result["actual_projection_controls"] = known_cases(profile, expected, sources,
                                                           changed_sources)
        result["classifier_controls"] = classifier_cases()
        result["source_mutants_killed"] = mutations(profile, expected, sources)
    result.update({"real_git_exact_source": True, "actual_network_calls": 0,
                   "remote_writes": 0, "live_authority": False})
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
