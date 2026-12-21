"""Static, offline acceptance check for the PR-only dashboard runner."""
import argparse
import copy
import itertools
from pathlib import Path
import shutil
import string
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
NODE = "actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce"
BENCHMARK = ('node --import tsx verification/dashboard-load/benchmark.mjs '
             '"--pg-bin=$pg_bin" > "$receipt" || status=$?')
PROPAGATE = 'if test "$status" -ne 0; then exit "$status"; fi'
FENCE = ("jq -e '.synthetic == true and .activation_approved == false and "
         ".measurement_valid == true' \"$receipt\" > /dev/null")
JQ_CE = ("jq -ce '{synthetic,scope,server_version,configuration,probes,measurement_valid,"
         "activation_approved,pairs:[.pairs[]|{valid,comparison,baseline:.baseline.summary,"
         "mixed:.mixed.summary}]}' \"$receipt\"")
PRE_BENCHMARK = (
    "pg_bin=/usr/lib/postgresql/16/bin",
    'test "$(id -u)" != 0',
    'for binary in initdb postgres pg_ctl; do test -x "$pg_bin/$binary"; done',
    "printf 'Evaluated merged tree: %s\\n' \"$(git rev-parse HEAD)\"",
    "node --version",
    '"$pg_bin/postgres" --version',
    "node verification/dashboard-load/check.mjs",
    "umask 077",
    'receipt="$(mktemp "$RUNNER_TEMP/dashboard-load.XXXXXXXX")"',
    "trap 'rm -f -- \"$receipt\"' EXIT",
    "status=0",
)
BETWEEN = ('if test -s "$receipt"; then', JQ_CE, "fi")
BENCH_INDEX = len(PRE_BENCHMARK)
PROP_INDEX = BENCH_INDEX + len(BETWEEN) + 1



class WorkflowLoader(yaml.SafeLoader):
    """Accept one literal string key per workflow mapping; no merge keys."""

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key, _ in node.value:
            if not isinstance(key, yaml.ScalarNode) or key.tag != "tag:yaml.org,2002:str":
                raise yaml.constructor.ConstructorError(
                    "while reading a workflow mapping", node.start_mark,
                    "expected a literal string key", key.start_mark,
                )
            if key.value in seen:
                raise yaml.constructor.ConstructorError(
                    "while reading a workflow mapping", node.start_mark,
                    "duplicate workflow mapping key", key.start_mark,
                )
            seen.add(key.value)
        return super().construct_mapping(node, deep=deep)


def load_workflow(source):
    return yaml.load(source, Loader=WorkflowLoader)


def verify_mapping_keys():
    """Bounded raw YAML cases with inert names, including nested mappings."""
    cases = 0
    for keys in itertools.product(("first", "second", "third"), repeat=3):
        entries = "".join(f"{key}: {index}\n" for index, key in enumerate(keys))
        expected_unique = all(keys.count(key) == 1 for key in keys)
        frames = (entries, "parent:\n" + "".join("  " + line + "\n" for line in entries.splitlines()))
        for frame in frames:
            try:
                result = load_workflow(frame)
            except yaml.constructor.ConstructorError as error:
                assert error.problem == "duplicate workflow mapping key"
                assert not expected_unique
            else:
                assert expected_unique
                observed = result.get("parent", result)
                assert list(observed.items()) == list(zip(keys, range(len(keys))))
            cases += 1
    for frame in ("same: one\n'same': two\n", "parent:\n  same: one\n  'same': two\n"):
        try:
            load_workflow(frame)
        except yaml.constructor.ConstructorError as error:
            assert error.problem == "duplicate workflow mapping key"
        else:
            raise AssertionError("quoted alias accepted as a distinct key")
        cases += 1
    for frame in ("123: value\n", "root:\n  ? [first, second]\n  : value\n"):
        try:
            load_workflow(frame)
        except yaml.constructor.ConstructorError as error:
            assert error.problem == "expected a literal string key"
        else:
            raise AssertionError("non-string key accepted")
        cases += 1
    return cases


def wrapper_lines(script):
    # The pinned wrapper needs only printable ASCII, tab, and LF. Apply
    # this boundary to the parsed YAML value before any shell invocation.
    assert all(c in "\t\n" or " " <= c <= "~" for c in script), "unsupported wrapper characters"
    return [line.strip(" \t") for line in script.split("\n")]


def check_script(script):
    lines = wrapper_lines(script)
    executed = [line for line in lines if line and not line.startswith("#")]
    # Require the exact executed sequence. This rejects heredocs, wrapped
    # compound blocks, duplicate commands, status resets and extra exits.
    assert len([line for line in executed if "benchmark.mjs" in line]) == 1, "single real benchmark"
    assert executed[:BENCH_INDEX] == list(PRE_BENCHMARK), "single real benchmark"
    assert executed[BENCH_INDEX:BENCH_INDEX + 1] == [BENCHMARK], "single real benchmark"
    assert executed[BENCH_INDEX + 1:PROP_INDEX + 1] == list(BETWEEN) + [PROPAGATE], "benchmark failure propagates"
    assert executed[PROP_INDEX + 1:] == [FENCE], "receipt fence"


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
    check_script(script)
    # Bytes keep LF on Windows (text-mode stdin would translate to CRLF).
    syntax = subprocess.run(["bash", "-n"], input=script.encode("utf-8"), check=False)
    assert syntax.returncode == 0, "Bash syntax"
    assert "pg_bin=/usr/lib/postgresql/16/bin\n" in script, "bundled native PG"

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



def verify_wrapper_characters():
    # Independent Python character classes supply the oracle. This is
    # inert text only, never a shell command or workflow.
    permitted = set(string.ascii_letters + string.digits + string.punctuation + " \t\n")
    for code in range(256):
        char = chr(code)
        for trial in (f"{char}token", f"to{char}ken", f"token{char}"):
            try:
                observed = wrapper_lines(trial)
            except AssertionError as error:
                assert str(error) == "unsupported wrapper characters"
                assert char not in permitted, code
            else:
                assert char in permitted, code
                assert len(observed) == (2 if char == "\n" else 1), code
    return 768


def verify_status_fragment(script):
    """Check isolated status handling with no workflow or database execution."""
    lines = wrapper_lines(script)
    fragment = lines[lines.index(PROPAGATE)]
    command = 'status="$1"\n' + fragment + "\nprintf 'continued'\n"
    bash = shutil.which("bash")
    if not bash:
        raise AssertionError("bash is required for the status fragment check")
    for status in range(256):
        checked = subprocess.run(
            [bash, "--noprofile", "--norc", "-e", "-o", "pipefail", "-c",
             command, "fixture", str(status)],
            env={}, capture_output=True, check=False, timeout=10,
        )
        expected_marker = b"continued" if status == 0 else b""
        assert (checked.returncode, checked.stdout, checked.stderr) == (
            status, expected_marker, b"",
        ), status

    # The summary is before propagation. This is a bounded model of the
    # ordering, not an execution of alternate workflow commands.
    assert lines.index(JQ_CE) < lines.index(fragment) < lines.index(FENCE)
    witnesses = {
        (0, 0, 0): 0,
        (2, 0, 0): 2,
        (2, 4, 0): 4,
        (0, 0, 1): 1,
    }
    for (benchmark, summary, fence), expected in witnesses.items():
        if summary != 0:
            observed = summary
        elif benchmark != 0:
            observed = benchmark
        else:
            observed = fence
        assert observed == expected, (benchmark, summary, fence)
    return 256, len(witnesses)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("workflow", nargs="?", default=WORKFLOW)
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    source = sys.stdin.read() if args.workflow == "-" else Path(args.workflow).read_text(encoding="utf-8")
    original = load_workflow(source)
    mapping_cases = verify_mapping_keys()
    cases, accepted = verify(original)
    character_cases = verify_wrapper_characters()
    status_cases, order_cases = verify_status_fragment(original["jobs"]["disposable-postgres"]["steps"][3]["run"])

    def edit_script(transform):
        def mutate(data):
            step = data["jobs"]["disposable-postgres"]["steps"][3]
            changed = transform(step["run"])
            assert changed != step["run"]
            step["run"] = changed
        return mutate

    mutations = (
        ("permissions", lambda d: d["permissions"].update(contents="write")),
        ("PR trigger only", lambda d: d["on"].update(push={"branches": ["main"]})),
        ("path scope", lambda d: d["on"]["pull_request"]["paths"].append("**")),
        ("repository isolation", lambda d: d["jobs"]["disposable-postgres"].update({"if": "true"})),
        ("standard bounded runner", lambda d: d["jobs"]["disposable-postgres"].update({"runs-on": "self-hosted"})),
        ("checkout pin/credentials", lambda d: d["jobs"]["disposable-postgres"]["steps"][0]["with"].update({"persist-credentials": True})),
        ("Node pin/cache", lambda d: d["jobs"]["disposable-postgres"]["steps"][1].update({"uses": "actions/setup-node@v7.2.0"})),
        ("Node pin/cache", lambda d: d["jobs"]["disposable-postgres"]["steps"][1].update({"uses": "actions/setup-node@820762786026740c76f36085b0efc47a31fe5020"})),
        ("Node pin/cache", lambda d: d["jobs"]["disposable-postgres"]["steps"][1]["with"].update({"node-version": "24"})),
        ("Node pin/cache", lambda d: d["jobs"]["disposable-postgres"]["steps"][1]["with"].update({"package-manager-cache": True})),
        ("benchmark failure propagates", edit_script(lambda s: s.replace('exit "$status"', "exit 0"))),
        ("receipt fence", edit_script(lambda s: s.replace(".measurement_valid == true", ".measurement_valid != false"))),
        ("single real benchmark", edit_script(lambda s: s.replace(BENCHMARK, "# " + BENCHMARK))),
        ("benchmark failure propagates", edit_script(lambda s: s.replace(PROPAGATE, "exit 0\n" + PROPAGATE))),
        ("receipt fence", edit_script(lambda s: s.replace(FENCE, FENCE + " || true"))),
        ("benchmark failure propagates", edit_script(lambda s: s.replace(PROPAGATE, "status=0\n" + PROPAGATE))),
        ("single real benchmark", edit_script(lambda s: s.replace(BENCHMARK, "cat <<'EOF' > \"$receipt\"\n" + BENCHMARK + "\nEOF"))),
        ("single real benchmark", edit_script(lambda s: s.replace(BENCHMARK, "if false; then\n" + BENCHMARK + "\nfi"))),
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
    print(f"PASS: {mapping_cases} inert raw YAML mapping cases")
    print(f"PASS: {character_cases} inert wrapper-character cases")
    print(f"PASS: {status_cases} isolated Bash status witnesses; {order_cases} abstract ordering witnesses")
    print(f"PASS: {cases} bounded event inputs; {accepted} allow witnesses; {len(mutations)}/{len(mutations)} intended mutants rejected")


if __name__ == "__main__":
    main()
