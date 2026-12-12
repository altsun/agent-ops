# Engineering Intelligence (local, read-only)

The existing Agent Ops dashboard can display an independently scoped snapshot of
open GitHub PRs alongside usage, API-equivalent cost, and human review metrics.
This is not a hosted dashboard, GitHub polling service or automatic merge gate.

```sh
uv run agentops engineering-report docs/examples/engineering-synthetic.json
uv run agentops dashboard --engineering-file docs/examples/engineering-synthetic.json
# Optional, only with existing explicit report access:
uv run agentops dashboard --live --engineering-file /path/to/private/snapshot.json
```

The first two commands require no network, credentials or database. The last uses
existing usage/cost report access, not GitHub access. Keep actual snapshots outside
repositories and shared folders. The CLI and dashboard never write, upload, cache,
or log the snapshot. Invalid inputs fail closed; existing ticket/Host/origin
checks and CSP remain unchanged. Each authorized page load rereads the file.
The token/cost pane and the PR pane have separate time windows and provenance.

## Snapshot v1 contract

Use one UTF-8 JSON object, at most 2 MiB, with exactly these fields. The bundled
fixture is explicitly synthetic; never treat it as actual usage or PR activity.

| Object | Required fields and meaning |
| --- | --- |
| Root | `schema_version: 1`, `source: synthetic\|github_snapshot`, `as_of` (UTC seconds, `YYYY-MM-DDTHH:MM:SSZ`), `repositories` array. |
| Repository | `repository` (`owner/name`), `coverage: complete\|partial` (producer declaration, not an audit), `pull_requests` array of open PRs. |
| PR | `number`, `created_at` (UTC seconds), `head_sha` (40 lowercase hex), `draft`, `mergeable` (boolean or null), `actor: dependabot\|other\|unknown`, `changed_files` (nonnegative integer or null), `ci`, `evidence`. |
| CI | `null` when unavailable, otherwise `head_sha`, `runs` array. The producer must query/filter runs by this HEAD; use only the desired trigger (e.g. `pull_request`). |
| Run | `workflow_id`, `run_id`, `run_number` (positive integers), `status: success\|failure\|pending\|other`. Normalize completed success/failure and queued/in-progress states explicitly; other conclusions remain other. Keep only the latest attempt of a given run ID. |
| Evidence | `null` when absent, otherwise `head_sha`, `formal: reported_pass\|reported_fail\|unknown`, `rollout_blocked` (boolean or null). Evidence is a producer declaration, not proof or a deployment authorization. |

Query the selected repositories' open PRs using an authorized read-only GitHub
client. Preserve each PR's HEAD and creation date. For each HEAD, obtain workflow
runs and their workflow IDs, run numbers and statuses. If the data is truncated,
mark repository coverage partial; do not fill missing data with zero or pass.
Use a new snapshot rather than appending historical PR rows. No automatic GitHub
collector is bundled in this slice. No PR titles, comments, paths, tokens,
credentials, source code, prompts or responses belong in the snapshot.

The parser rejects extra fields, duplicate keys, repository/PR identities,
duplicate run IDs and tied workflow/run numbers. Stale HEAD CI/evidence is unknown
and contributes no run totals. For each PR and workflow ID, the largest observed
run number represents that workflow; historical runs remain in a separate count.
A latest failure takes precedence, then pending, then all observed success,
otherwise unknown. An empty run list is unknown, not pass. An observed success is
**not** proof of passing required checks, missing checks, other trigger events,
review, formal verification, branch protection or merge readiness. Null counts
mean no matching CI observation, while an observed empty list has zero records.
Counts apply only to the supplied sample. Evidence must not be inferred from CI.
Triage order is declared rollout blocker, latest CI failure, non-draft before draft,
then descending whole-day age; repository and PR number break ties. Age uses the
snapshot timestamp, not the viewer's clock. `mergeable` is informational only.

## Deliberately deferred

No per-PR AI costs, CI runner minutes or reviewer accuracy are inferred. Those
require explicit PR/HEAD-to-project/session linkage, job-duration/runner data,
and adjudicated reviewer comments on the same HEAD. Existing telemetry project
UUIDs remain authoritative; repository strings are not telemetry identifiers.
No schema, production data, keyring, billing, hooks, workflows, or APIs change.

## Offline verification

```sh
PYTHONPATH=src python -m unittest discover -s tests -p 'test_engineering.py' -v
PYTHONPATH=src python verification/engineering/check.py
PYTHONPATH=src python -m unittest discover -s tests -p 'test_dashboard.py' -v
```

The finite checker enumerates all subsets of two workflows with two run numbers
and four status classes, both matching/stale HEADs and both orders: 2,500
comparisons with an independent sort/group oracle. Four negative controls must
produce counterexamples: accepting stale HEAD, treating empty as success,
counting every run as a workflow, and using an obsolete failure. This is bounded
verification of the aggregation rule, not proof of GitHub completeness, timing,
real billing, native browser behavior, or arbitrary inputs. Unit tests cover
invalid/duplicate data, bounded file reading, coverage/null distinctions,
ordering, provenance and HTML escaping. Existing loopback authorization tests
remain required. Run the full repository lint/type/test suite before merging.

### Import-format CI correction

Run `python verification/engineering/check-lint-only.py`. The verifier
reconstructs the exact pre-fix `tests/test_engineering.py` Git blob by
reverting only the import layout. It checks that the Python AST is unchanged and
that three controls are rejected: the original Ruff-rejected layout, a reordered
import and a change to a test constant. The verification is specific to this
format-only correction and does not replace the full Ruff and test workflow.

### Snapshot failure isolation

The dashboard does not display stale PR data after a missing, invalid or
unreadable snapshot. It shows a fixed message only in the Engineering
Intelligence pane; core usage, cost and review reports remain available.
An unconfigured snapshot remains distinct from a configured but unavailable
snapshot. A later successful authorized reload displays fresh data. Core
report failures still follow the existing dashboard failure policy, and the
standalone `engineering-report` command still returns an error on bad input.

Run `PYTHONPATH=src python verification/engineering/check-pane-isolation.py`.
On Python 3.12, all 150 transitions matched the independent outcome table across three groupings
and ordered pairs of five input states. Invalid inputs cannot replace, hide
or change the core reports, leak error text/path/payload, or reuse previously
loaded PR data. Three controls reject abort-on-error, stale data and silent
failure. Permission failure is injected; malformed and missing files use
disposable files. This does not prove arbitrary filesystem race behavior,
native browser behavior, or external service availability. The dashboard
regression also goes through the actual authorized loopback HTTP handler
using a synthetic snapshot.
