# Single-run Actions adapter

L3 preview, Python 3.12 stdlib. Explicit manual execution only, independent of
telemetry capture. From verification/engineering-metrics run these commands
in bash (or cmd.exe with python on PATH). Use a fresh destination.

    python -B verify_actions.py
    python -B actions.py capture 50730117758 > local.json
    python -B actions.py replay 50730117758 < local.json

Only capture uses the network. Public GET only, pinned altsun/agent-ops
repository ID 1450053763, no token, no redirects, 20 second socket timeout.
Use exit status before consuming output. On failure discard the destination.
Keep receipts outside Git. Reference endpoints in GitHub REST documentation:
https://docs.github.com/en/rest/actions/workflow-runs
https://docs.github.com/en/rest/actions/workflow-jobs
https://docs.github.com/en/rest/actions/artifacts

actions-single-v1 contains projected run tip, ordered exact attempts, job
and artifact page streams in collector format, and second tip observation.
The internal one-second envelope feeds the unchanged collector for this ID
only. It never certifies enumeration of a time window. Reviews out of scope.
Run count and status must be stable at both reads, including projected SHA,
timestamps and conclusion. Each attempt must match its endpoint. Job attempt
may be omitted only because the URL already binds it. Links are validated and
the next URL rebuilt locally. Unsupported pagination fails closed. No result
on malformed evidence, permission failure, exhausted budgets or timeout.
Max 50 attempts, 500 pages per stream, 600 requests, 32 MiB per response
and serialized receipt. Use trusted local receipts only. No atomic snapshot,
authenticity, deletion detection, rate-limit recovery or billing claims.

## Formal scope and acceptance

For a terminal tip N the loop visits exactly 1..N by induction on its index.
The URL suffix and attempt number must agree before insertion. For page k
the only allowed successor is k+1 under the same path and page size. The
bounded loop either ends on absent next or aborts, and collector checks
distinct IDs against every total. Together with its binding checks this
excludes partial accepted histories under truthful stable GitHub metadata.

Run verify.py and verify_actions.py without optimization. Synthetic adapter
responses derive from the existing fixture under its external provenance
marker. Exhaustive replay model: independently remove either attempt,
either first-attempt page, one required timestamp or tip stability. The
specification accepts iff all six facts hold. Reachable valid case has two
attempts, paginated overlapping jobs [4,10), [7,11) and [21,24), total
6+4+3=13 and union 7+3=10. All other 63 cases require specific rejection.
This bounded check exercises actual replay, not proof of HTTP behavior.
Additional controls cover redirects, timeout, off-scope links, mixed totals,
wrong binding and CLI output isolation. Separate per-second oracle in the
private handoff checks the real receipt; both assume UTC whole seconds and
half-open intervals. Neither verifies provider clocks. No storage migration,
service load or runtime activation. Multi-attempt and pagination live coverage
remain unverified. Rollback removes only these three new sidecar files.
