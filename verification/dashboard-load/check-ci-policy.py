"""Static, offline acceptance check for the PR-only dashboard runner."""
import argparse
import copy
import itertools
from pathlib import Path
import subprocess
import sys

import yaml


WORKFLOW = ".github/workflows/dashboard-load-pr.yml"
HARNESS = "verification/dashboard-load/"
REPO = "altsun/agent-ops"
TYPES = ("opened", "synchronize", "reopened")
GUARD = ("github.repository == 'altsun/agent-ops' && "
         "github.event.pull_request.head.repo.full_name == github.repository")
CHECKOUT = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
NODE = "actions/setup-node@820762786026740c76f36085b0efc47a31fe5020"


def verify(data):
    assert set(data) == {"name", "on", "permissions", "concurrency", "jobs"}, "root capabilities"
    assert data["permissions"] == {"contents": "read"}, "permissions"
    triggers = data["on"]
    assert set(triggers) == {"pull_request"}, "PR trigger only"
    pr = triggers["pull_request"]
    assert set(pr) == {"branches", "paths"} and pr["branches"] == ["main"], "target branch"
    assert set(pr["paths"]) == {WORKFLOW, HARNESS + "**"}, "path scope"
    jobs = data["jobs"]
    assert set(jobs) == {"disposable-postgres"}, "one job"
    job = jobs["disposable-postgres"]
    assert set(job) == {"if", "runs-on", "timeout-minutes", "steps"}, "job capabilities"
    assert job["if"] == GUARD, "repository isolation"
    assert job["runs-on"] == "ubuntu-24.04" and job["timeout-minutes"] == 12, "standard bounded runner"
    checkout, setup, npm, bench = job["steps"]
    assert checkout == {"uses": CHECKOUT, "with": {"persist-credentials": False}}, "checkout pin/credentials"
    assert setup == {"uses": NODE, "with": {"node-version": "22", "package-manager-cache": False}}, "Node pin/cache"
    assert npm == {"run": "npm ci --ignore-scripts --no-audit --no-fund"}, "locked install"
    assert set(bench) == {"name", "shell", "run"} and bench["shell"] == "bash", "benchmark capabilities"
    script = bench["run"]
    syntax = subprocess.run(["bash", "-n"], input=script, text=True, check=False)
    assert syntax.returncode == 0, "Bash syntax"
    assert "pg_bin=/usr/lib/postgresql/16/bin\n" in script, "bundled native PG"
    assert script.count("node --import tsx verification/dashboard-load/benchmark.mjs ") == 1, "single real benchmark"
    assert 'if test "$status" -ne 0; then exit "$status"; fi' in script, "benchmark failure propagates"
    assert ".activation_approved == false and .measurement_valid == true" in script, "receipt fence"

    # Model the documented event and paths policy; independent table below
    # lists the complete finite set of authorized combinations.
    def admitted(event, action, branch, repository, sender_head, path):
        configured = triggers.get(event)
        return (bool(configured) and action in TYPES and branch in configured["branches"]
                and repository == REPO and sender_head == repository
                and any(path == scope or (scope.endswith("**") and path.startswith(scope[:-2]))
                        for scope in configured["paths"]))

    allowed = {("pull_request", action, "main", REPO, REPO, path)
               for action in TYPES for path in (WORKFLOW, HARNESS + "benchmark.mjs")}
    observed = set()
    cases = list(itertools.product(("pull_request", "push", "schedule", "workflow_dispatch", "pull_request_target"),
                                  (*TYPES, "closed"), ("main", "release"), (REPO, "other/agent-ops"),
                                  (REPO, "other/agent-ops"), (WORKFLOW, HARNESS + "benchmark.mjs", "docs/elsewhere.md")))
    for case in cases:
        if admitted(*case):
            observed.add(case)
    assert observed == allowed, "admission policy"
    return len(cases), len(observed)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("workflow", nargs="?", default=WORKFLOW)
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    source = sys.stdin.read() if args.workflow == "-" else Path(args.workflow).read_text(encoding="utf-8")
    original = yaml.safe_load(source)
    cases, accepted = verify(original)
    mutations = (
        ("permissions", lambda d: d["permissions"].update(contents="write")),
        ("PR trigger only", lambda d: d["on"].update(push={"branches": ["main"]})),
        ("path scope", lambda d: d["on"]["pull_request"]["paths"].append("**")),
        ("repository isolation", lambda d: d["jobs"]["disposable-postgres"].update({"if": "true"})),
        ("standard bounded runner", lambda d: d["jobs"]["disposable-postgres"].update({"runs-on": "self-hosted"})),
        ("checkout pin/credentials", lambda d: d["jobs"]["disposable-postgres"]["steps"][0]["with"].update({"persist-credentials": True})),
        ("benchmark failure propagates", lambda d: d["jobs"]["disposable-postgres"]["steps"][3].update(run=d["jobs"]["disposable-postgres"]["steps"][3]["run"].replace('exit "$status"', "exit 0"))),
        ("receipt fence", lambda d: d["jobs"]["disposable-postgres"]["steps"][3].update(run=d["jobs"]["disposable-postgres"]["steps"][3]["run"].replace(".measurement_valid == true", ".measurement_valid != false"))),
    )
    for reason, mutate in mutations:
        mutant = copy.deepcopy(original)
        mutate(mutant)
        try:
            verify(mutant)
        except AssertionError as error:
            assert str(error) == reason, (reason, error)
        else:
            raise AssertionError(f"Unexpectedly accepted policy mutant: {reason}")
    print(f"PASS: {cases} bounded event inputs; {accepted} allow witnesses; {len(mutations)}/{len(mutations)} intended mutants rejected")


if __name__ == "__main__":
    main()
