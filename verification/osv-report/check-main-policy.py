#!/usr/bin/env python3
"""Bounded policy check for the exact two-lane advisory workflow."""
from itertools import combinations, product
from pathlib import Path
import re
import subprocess

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/osv-dependency-report.yml"
RAW = WORKFLOW.read_text(encoding="utf-8")
CHECKOUT = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
SCOPE = frozenset({
    "package-lock.json", ".github/workflows/osv-dependency-report.yml",
    "scripts/report-osv.sh", "verification/osv-report/report.py",
    "verification/osv-report/npm-coverage.py", "verification/osv-report/check-main-policy.py",
})
GROUP = "$" "{{ github.event_name == 'push' && format('osv-dependency-report-{0}', github.sha) || 'osv-dependency-report' }}"


def shape(source):
    # Narrow parser: assert exact line layout and full key inventory; unsupported
    # YAML features fail rather than being interpreted differently than Actions.
    lines = "\n".join(line for line in source.splitlines()
                      if line.strip() and not line.lstrip().startswith("#")) + "\n"
    match = re.fullmatch(
        r"name: OSV dependency report \(advisory\)\non:\n  workflow_dispatch:\n"
        r"  push:\n    branches: \[([a-zA-Z-]+)\]\n    paths:\n"
        r"((?:      - '[a-zA-Z0-9_./-]+'\n)+)"
        r"permissions:\n  contents: read\nconcurrency:\n"
        + "  group: " + re.escape(GROUP) + "\n"
        + r"  cancel-in-progress: false\njobs:\n"
        r"  report:\n([\s\S]+)  npm-main:\n([\s\S]+)", lines,
    )
    assert match, "advisory workflow scope, permissions, or concurrency drift"
    branch, path_list, manual, automatic = match.groups()
    paths = re.findall(r"'([^']+)'", path_list)
    assert len(paths) == len(set(paths)), "duplicate push path"
    lanes = []
    guard = None
    for section, auto in ((manual, False), (automatic, True)):
        name = "    name: npm advisory report on main\n" if auto else ""
        prefix = ""
        if auto:
            marker = "      - name: Require exact main push before checkout\n        shell: bash\n        run: |\n          set -euo pipefail\n"
            start = section.find(marker)
            assert start >= 0, "missing case-sensitive guard before checkout"
            line = section[start + len(marker):].splitlines()[0]
            guard_match = re.fullmatch(
                r""" {10}\[ "\$\{GITHUB_REPOSITORY-\}:\$\{GITHUB_REF-\}:\$\{GITHUB_EVENT_NAME-\}" = '[A-Za-z_:/-]+' \]""",
                line,
            )
            assert guard_match, "unexpected shell guard syntax"
            prefix = marker + line + "\n"
            guard = "set -euo pipefail\n" + line.strip() + "\n"
        steps = f"      - uses: {CHECKOUT} # v7 (existing pinned checkout)\n"
        steps += "        with:\n          persist-credentials: false\n"
        if auto:
            steps += "          ref: $" "{{ github.sha }}\n"
        steps += (
            "      - name: Check report policy and controls\n"
            "        run: python3 verification/osv-report/check.py\n"
        )
        if auto:
            steps += (
                "      - name: Verify exact main routing\n"
                "        run: python3 verification/osv-report/check-main-policy.py\n"
            )
        steps += (
            f"      - name: {'Report advisories for the pinned npm inventory' if auto else 'Report advisories for the two pinned manifests'}\n"
            f"        shell: bash\n        run: bash scripts/report-osv.sh{' --npm-only' if auto else ''}\n"
        )
        info = re.fullmatch(
            re.escape(name)
            + r"    if: github\.repository == '([a-zA-Z0-9/-]+)' && "
              r"github\.event_name == '([a-z_]+)' && github\.ref == '([a-zA-Z0-9/-]+)'\n"
            + f"    runs-on: ubuntu-latest\n    timeout-minutes: {10 if auto else 15}\n    steps:\n"
            + re.escape(prefix + steps), section,
        )
        assert info, "runner, trigger guard, or scanner command drift"
        lanes.append(info.groups())
    return branch, frozenset(paths), lanes, guard


def allowed_by_shell(guard, **environment):
    result = subprocess.run(
        ("/usr/bin/bash", "--noprofile", "--norc", "-c", guard),
        env=environment, stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=2,
    )
    assert result.returncode in (0, 1) and not result.stdout and not result.stderr, "invalid shell guard result"
    return result.returncode == 0


def evaluate(policy, event, repo, ref, changed, guard_approved):
    branch, paths, lanes, _ = policy
    identity = (repo, event, ref)
    accepted = set()
    # The manual lane is unchanged; model its original literal authorization.
    if event == "workflow_dispatch" and lanes[0] == identity:
        accepted.add(0)
    # Conservatively allow case-insensitive provider selection. Checkout still
    # cannot run unless the actual isolated Bash predicate authorizes it.
    if (event == "push" and ref.casefold() == ("refs/heads/" + branch).casefold()
            and bool(paths.intersection(changed))
            and tuple(word.casefold() for word in lanes[1]) == tuple(word.casefold() for word in identity)
            and guard_approved):
        accepted.add(1)
    return frozenset(accepted)


def verify(source):
    policy = shape(source)
    branch, paths, _, guard = policy
    assert branch == "main" and paths == SCOPE, "push admission path drift"
    paths_and_noops = (*sorted(SCOPE), "README.md", "docs/decisions/note.md", "uv.lock",
                       "package-lock.json.bak", "src/report.py")
    changes = ((), *((item,) for item in paths_and_noops), *combinations(paths_and_noops, 2))
    repos = ("altsun/agent-ops", "other/agent-ops", "Altsun/agent-ops")
    refs = ("refs/heads/main", "refs/heads/Main", "refs/heads/main-fix", "refs/tags/main", "refs/pull/7/merge")
    events = ("push", "workflow_dispatch", "pull_request", "pull_request_target", "schedule", "")
    # Independent oracle: literal allowed repository/ref entitlements, then
    # positive relevance tags taken from the known affected file vocabulary.
    rights = {
        ("altsun/agent-ops", "refs/heads/main", "workflow_dispatch"): 0,
        ("altsun/agent-ops", "refs/heads/main", "push"): 1,
    }
    approvals = {}
    for event, repo, ref in product(events, repos, refs):
        approved = allowed_by_shell(guard, GITHUB_EVENT_NAME=event, GITHUB_REPOSITORY=repo, GITHUB_REF=ref)
        assert approved == (rights.get((repo, ref, event)) == 1), ("case-sensitive shell guard", event, repo, ref)
        approvals[event, repo, ref] = approved
    valid_env = dict(GITHUB_EVENT_NAME="push", GITHUB_REPOSITORY="altsun/agent-ops", GITHUB_REF="refs/heads/main")
    for missing in (*valid_env, None):
        environment = {} if missing is None else {k: v for k, v in valid_env.items() if k != missing}
        assert not allowed_by_shell(guard, **environment), ("unset shell context accepted", missing)
    for event, repo, ref, changed in product(events, repos, refs, changes):
        role = rights.get((repo, ref, event))
        expected = frozenset((role,)) if role is not None and (role == 0 or any(
            file in SCOPE for file in changed
        )) else frozenset()
        assert evaluate(policy, event, repo, ref, changed, approvals[event, repo, ref]) == expected, (event, repo, ref, changed)
    return len(approvals) * len(changes), len(approvals) + 4


def main():
    cases, shell_cases = verify(RAW)
    mutations = (
        ("branches: [main]", "branches: [Main]"),
        ("- 'package-lock.json'", "- 'uv.lock'"),
        ("- 'package-lock.json'", "- 'package-lock.json'\n      - 'README.md'"),
        ("'workflow_dispatch' && github.ref", "'push' && github.ref"),
        ("'push' && github.ref", "'pull_request' && github.ref"),
        ("'refs/heads/main'", "'refs/tags/main'"),
        ("'altsun/agent-ops'", "'other/agent-ops'"),
        ("contents: read", "contents: write"),
        ("persist-credentials: false", "persist-credentials: true"),
        ("bash scripts/report-osv.sh --npm-only", "bash scripts/report-osv.sh"),
        ("bash scripts/report-osv.sh --npm-only", "bash scripts/report-osv.sh --npm-only || true"),
        ("|| 'osv-dependency-report'", "|| github.sha"),
        ("  npm-main:", "  continue-on-error: true\n  npm-main:"),
        ("= 'altsun/agent-ops:refs/heads/main:push'", "= 'Altsun/agent-ops:refs/heads/main:push'"),
        ("= 'altsun/agent-ops:refs/heads/main:push'", "= 'altsun/agent-ops:refs/heads/Main:push'"),
        ("= 'altsun/agent-ops:refs/heads/main:push'", "= 'altsun/agent-ops:refs/heads/main:workflow_dispatch'"),
        ("          ref: $" "{{ github.sha }}", "          ref: refs/heads/main"),
        ("      - name: Require exact main push before checkout",
         f"      - uses: {CHECKOUT}\n      - name: Require exact main push before checkout"),
    )
    for before, after in mutations:
        assert before in RAW, f"mutation fixture drift: {before}"
        try:
            verify(RAW.replace(before, after, 1))
        except AssertionError:
            pass
        else:
            raise AssertionError(f"mutated workflow accepted: {after}")
    print(f"{cases} bounded workflow decisions; {shell_cases} real shell guards; {len(mutations)} negative controls rejected")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled for workflow verification.")
    main()
