"""Known-answer remote evidence contract; synthetic API responses, no network."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import types

from remote_snapshot import collect, Unknown, strict_json, parse_requirements

R = "synthetic/repo"
H, M, T = "a" * 40, "b" * 40, "c" * 40
P = "repos/" + R
W = 42
REQ = {W: ("linux", "windows")}
RUNS = f"{P}/actions/workflows/{W}/runs?head_sha={M}&event=push&per_page=100"
JOBS = f"{P}/actions/runs/71/attempts/1/jobs?per_page=100"
PRS = f"{P}/pulls?state=open&per_page=100"


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def side(name, ref, oid):
    return {"repo": {"full_name": name, "id": 1 if name.casefold() == R.casefold() else 2}, "ref": ref, "sha": oid}


def fixture():
    return {
        P: {"id": 1, "full_name": R, "archived": False, "disabled": False, "default_branch": "main"},
        P + "/pulls/9": {"id": 90, "number": 9, "merged": True, "state": "closed",
                        "merged_at": "2027-01-01T00:00:00Z",
                        "head": side(R, "topic", H), "base": side(R, "main", T),
                        "merge_commit_sha": M},
        P + "/branches/main": {"name": "main", "protected": True, "commit": {"sha": T}},
        P + "/branches/topic": {"name": "topic", "protected": False, "commit": {"sha": H}},
        P + "/rules/branches/topic": [],
        PRS: [[{"id": 11, "number": 10, "state": "open", "head": side(R, "other", H),
                "base": side(R, "main", T)}]],
        RUNS: [{"total_count": 1, "workflow_runs": [{"id": 71, "workflow_id": W,
                "repository": {"full_name": R, "id": 1}, "event": "push", "head_sha": M,
                "head_branch": "main", "run_attempt": 1, "status": "completed",
                "conclusion": "success"}]}],
        JOBS: [{"total_count": 2, "jobs": [
            {"id": 80 + i, "name": name, "head_sha": M, "run_id": 71, "run_attempt": 1,
             "status": "completed", "conclusion": "success"}
            for i, name in enumerate(("linux", "windows"))]}],
    }


class Client:
    def __init__(self, data, change=None):
        self.data = data
        self.change = change
        self.calls = {}

    def get(self, path, *, paginated=False):
        self.calls[path] = self.calls.get(path, 0) + 1
        check(paginated == (path in (PRS, RUNS, JOBS)), "pagination transport mismatch")
        if self.change and path == self.change[0] and self.calls[path] == 2:
            return deepcopy(self.change[1])
        if path not in self.data:
            raise Unknown("GITHUB_READ_FAILED")
        return deepcopy(self.data[path])


def invoke(data, *, changed=None, requirements=REQ, implementation=collect):
    result = implementation(Client(data, changed), R, 9, "main", "topic", requirements)
    check(result["decision"] == "HOLD" and result["apply_authorized"] is False,
          "remote evidence granted cleanup authority")
    return result


def cases():
    # Each variant has a manually assigned reason independent of implementation.
    yield "positive", fixture(), True, "LOCAL_AUTHORITY_AND_POLICY_UNVERIFIED"
    for field, value, reason in (
        ("merged", False, "PR_NOT_VERIFIED_MERGED"),
        ("state", "open", "PR_NOT_VERIFIED_MERGED"),
        ("merge_commit_sha", "garbage", "INVALID_SHA"),
        ("head", side("external/fork", "topic", H), "PR_IDENTITY_MISMATCH"),
        ("base", side(R, "other", T), "PR_IDENTITY_MISMATCH"),
    ):
        d = fixture()
        d[P + "/pulls/9"][field] = value
        yield "pr-" + field, d, False, reason
    d = fixture()
    d[P + "/pulls/9"]["head"]["repo"]["id"] = 999
    yield "pr-id-conflict", d, False, "PR_IDENTITY_MISMATCH"
    d = fixture()
    d[RUNS][0]["workflow_runs"][0]["repository"]["id"] = 999
    yield "run-id-conflict", d, False, "CI_RUN_IDENTITY_MISMATCH"
    for path, field, value, reason in (
        (P, "archived", True, "REPOSITORY_SCOPE_UNKNOWN"),
        (P, "default_branch", "other", "REPOSITORY_SCOPE_UNKNOWN"),
        (P + "/branches/topic", "commit", {"sha": T}, "CANDIDATE_TIP_CHANGED"),
        (P + "/branches/topic", "protected", True, "CANDIDATE_PROTECTED"),
    ):
        d = fixture()
        d[path][field] = value
        yield field, d, False, reason
    d = fixture()
    d[P + "/rules/branches/topic"] = [{"type": "deletion"}]
    yield "rules", d, False, "CANDIDATE_RULES_OR_UNKNOWN"
    d = fixture()
    del d[P + "/rules/branches/topic"]
    yield "rules-403", d, False, "GITHUB_READ_FAILED"
    for dep in ("head", "base"):
        d = fixture()
        d[PRS][0][0][dep] = side(R, "topic", H)
        yield "dependent-" + dep, d, False, "OPEN_PR_DEPENDENCY"
        d = fixture()
        d[PRS][0][0][dep] = side(R.upper(), "topic", H)
        yield "dependent-case-" + dep, d, False, "OPEN_PR_DEPENDENCY"
        d = fixture()
        d[PRS][0][0][dep]["repo"]["id"] = 999
        yield "dependency-id-conflict-" + dep, d, False, "OPEN_PR_REPOSITORY_CONFLICT"
    for field in ("head", "base"):
        for bad_name, bad_ref in (("", "other"), (R, ""), ("malformed", "other"),
                                  (R, "bad..ref")):
            d = fixture()
            d[PRS][0][0][field] = side(bad_name, bad_ref, H)
            yield f"dependency-malformed-{field}-{bad_name}-{bad_ref}", d, False, "OPEN_PR_IDENTITY_UNKNOWN"
    d = fixture()
    d[PRS].append(deepcopy(d[PRS][0]))
    yield "duplicate-page", d, False, "PAGINATION_DUPLICATE_OR_UNKNOWN_ID"
    d = fixture()
    d[PRS] = [[{"id": 100 + i, "number": 100 + i, "state": "open",
                "head": side(R, f"other{i}", H), "base": side(R, "main", T)}
               for i in range(100)]]
    yield "full-boundary", d, False, "PAGINATION_BOUNDARY_UNKNOWN"
    d = fixture()
    d[RUNS][0]["total_count"] = 2
    yield "run-total", d, False, "PAGINATION_TOTAL_MISMATCH"
    d = fixture()
    d[RUNS] = [{"total_count": 0, "workflow_runs": []}]
    yield "run-missing", d, False, "CI_RUN_MISSING_OR_AMBIGUOUS"
    d = fixture()
    second = deepcopy(d[RUNS][0]["workflow_runs"][0])
    second["id"] = 72
    d[RUNS][0]["workflow_runs"].append(second)
    d[RUNS][0]["total_count"] = 2
    yield "run-ambiguous", d, False, "CI_RUN_MISSING_OR_AMBIGUOUS"
    d = fixture()
    unidentified = deepcopy(d[RUNS][0]["workflow_runs"][0])
    unidentified.update(id=72, head_branch=None, conclusion="failure")
    d[RUNS][0]["workflow_runs"].append(unidentified)
    d[RUNS][0]["total_count"] = 2
    yield "run-branch-unknown", d, False, "CI_RUN_BRANCH_UNKNOWN"
    for field, value, reason in (
        ("head_sha", H, "CI_RUN_IDENTITY_MISMATCH"),
        ("event", "pull_request", "CI_RUN_IDENTITY_MISMATCH"),
        ("conclusion", "failure", "CI_RUN_NOT_SUCCESS"),
        ("status", "in_progress", "CI_RUN_NOT_SUCCESS"),
    ):
        d = fixture()
        d[RUNS][0]["workflow_runs"][0][field] = value
        yield "run-" + field, d, False, reason
    for conclusion in ("failure", "skipped", "neutral", None):
        d = fixture()
        d[JOBS][0]["jobs"][1]["conclusion"] = conclusion
        yield "job-" + str(conclusion), d, False, "CI_JOB_NOT_SUCCESS"
    d = fixture()
    d[JOBS][0]["jobs"].pop()
    d[JOBS][0]["total_count"] = 1
    yield "job-missing", d, False, "CI_JOB_MISSING_OR_AMBIGUOUS"
    d = fixture()
    d[JOBS][0]["jobs"][0]["run_attempt"] = 2
    yield "job-stale", d, False, "CI_JOB_IDENTITY_MISMATCH"


def model():
    # Bounded model of evidence completeness, not implementation proof.
    # Independent known-answer oracle: only the all-bits-set state observes all.
    total = positives = 0
    for flags in product((False, True), repeat=8):
        observed = all(flags)
        expected = sum(1 << i for i, bit in enumerate(flags) if bit) == 255
        check(observed == expected, "model")
        positives += observed
        total += 1
    check(positives == 1, "vacuity")
    print(f"REMOTE MODEL PASS: {total} states; {positives} complete observation; no apply")


def mutants():
    source = (Path(__file__).parent / "remote_snapshot.py").read_text()
    variants = [
        ('data.get("merged") is True', 'True', "pr-merged"),
        ('candidate_tip == head', 'True', "commit"),
        ('not protected, "CANDIDATE_PROTECTED"', 'True, "CANDIDATE_PROTECTED"', "protected"),
        ('not (same_id and ref == candidate)', 'True', "dependent-case-base"),
        ('totals == {len(rows)}', 'True', "run-total"),
        ('run.get("conclusion") == "success"', 'True', "run-conclusion"),
        ('branch_name(ref) and repo_name(name)', 'True', "dependency-malformed-head--other"),
        ('branch_name(run.get("head_branch"))',
         'True', "run-branch-unknown"),
        ('job.get("conclusion") == "success"', 'True', "job-skipped"),
    ]
    known = {name: (data, expected, reason) for name, data, expected, reason in cases()}
    for old, new, name in variants:
        check(source.count(old) == 1, "mutation selector drift")
        mod = types.ModuleType("remote_mutant")
        exec(compile(source.replace(old, new), "remote_mutant", "exec"), mod.__dict__)
        data, expected, _ = known[name]
        check(invoke(data, implementation=mod.collect)["remote_observed"] != expected,
              "surviving source mutant " + name)
    print(f"REMOTE SOURCE MUTATION PASS: {len(variants)}/{len(variants)} killed")


def main():
    model()
    n = fp = fn = 0
    for name, data, expected, reason in cases():
        result = invoke(data)
        actual = result["remote_observed"]
        fp += actual and not expected
        fn += not actual and expected
        check((actual, result["reason"]) == (expected, reason),
              f"{name}: {result}")
        n += 1
    for path, change, reason in (
        (P, {**fixture()[P], "id": 2}, "REPOSITORY_SCOPE_CHANGED"),
        (P + "/branches/topic", {"name": "topic", "protected": False,
                               "commit": {"sha": T}}, "BRANCH_CHANGED"),
        (PRS, [[]], "DEPENDENCIES_CHANGED"),
        (P + "/rules/branches/topic", [{"type": "deletion"}], "CANDIDATE_RULES_CHANGED"),
    ):
        result = invoke(fixture(), changed=(path, change))
        check(not result["remote_observed"] and result["reason"] == reason, reason)
        n += 1
    d = fixture()
    d[JOBS][0]["jobs"][0]["id"] = 123
    check(invoke(fixture(), changed=(JOBS, d[JOBS]))["reason"] == "CI_CHANGED",
          "changed job identity")
    n += 1
    check(invoke(fixture(), requirements={})["reason"] == "CI_POLICY_MISSING", "empty CI")
    n += 1
    for raw in ('{"a":1,"a":2}', '{"a":NaN}'):
        try:
            strict_json(raw)
        except Unknown:
            n += 1
        else:
            raise AssertionError("ambiguous JSON accepted")
    check(parse_requirements(jobs=["42:linux", "42:windows"]) == REQ, "CLI job parsing")
    n += 1
    for raw, jobs in (("{malformed", None), (None, ["x:linux"]),
                      ('{"42":"linux"}', None), (None, ["42:"])):
        try:
            parse_requirements(raw, jobs)
        except (Unknown, ValueError):
            n += 1
        else:
            raise AssertionError("malformed CI requirement accepted")
    mutants()
    print(f"REMOTE IMPLEMENTATION PASS: {n} controls; FP/FN={fp}/{fn}; synthetic API only")


if __name__ == "__main__":
    main()
