# Merge-gate verification

Risk classification: **L3 (High)**. The gate is security/authorization-adjacent
and has broad merge-control blast radius. L4 was assessed and is not triggered
for this source change because it does not mutate production data, execute a
financial transaction or publish a release; the rollout still requires
representative isolated real GitHub interface checks and independent review.

This directory contains:

- `decision.py`: pure, fail-closed decision function; no network, clock,
  environment or filesystem access;
- `github_collector.py`: read-only GitHub metadata collector;
- `run.py`: trusted workflow entrypoint and check publisher;
- `preflight.py`: agent-side refusal for private fallback merges;
- `drift_audit.py`: read-only policies/workflow drift comparison;
- `formal/`: bounded model checker, independent oracle, mutation suite and
  receipt;
- `consumer_check.py`: offline distribution/profile integrity check.

## Interfaces and invariants

The gate accepts only a non-empty required workflow inventory. Each required
workflow is identified by workflow ID, path, file SHA-256 and exact required job
names (including every matrix leg). The latest run attempt for the exact
repository, PR, event and HEAD is selected. A completed required workflow must
have every required job present and successful. The decision also binds review
attestations to the current HEAD and repository/PR.

The pure implementation was checked against an independent predicate over a
bounded abstract state space. See [`formal/README.md`](formal/README.md) for
the specification, bounds, oracle derivation, non-vacuity witnesses and
mutation results. The formal claim covers the specification/implementation
decision logic only. It does not prove GitHub's service, Actions execution,
network transport, Python's runtime or the live server-side protections.

## Local checks

Run from the repository root:

```sh
python -m pytest tests/test_merge_gate.py -q
python -B verification/merge-gate/formal/check.py --mutations
python -O -B verification/merge-gate/formal/check.py
ruff check tests/test_merge_gate.py
ruff check verification/merge-gate --ignore E501
```

The formal checker uses no third-party dependency and produces a JSON receipt
with the tested model counts. The unit suite requires the repository's normal
pytest/jsonschema environment. `consumer_check.py` also requires PyYAML
(`pyyaml>=6,<7`, as declared in `pyproject.toml`). A consumer copy synced from
this canonical source must have PyYAML available in its checker environment;
otherwise the checker fails at import before performing any checks.

## Real-interface acceptance

After the canonical PR merges, acceptance uses a real open PR against the
trusted default branch. The bridge must produce an actual check run for the
exact PR HEAD; the check run must have the stable name
`agent-ops / quality-gate`, and its output must contain a decision report with
repository, PR, HEAD, required workflow IDs and job results. A missing,
skipped, cancelled, failed, stale or unavailable evidence scenario must produce
HOLD or BLOCK, never ELIGIBLE. These real-interface results are recorded in the
PR evidence and post-merge report, not inferred from mocks.
