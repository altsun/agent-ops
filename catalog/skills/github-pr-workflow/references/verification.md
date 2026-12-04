# Verification checklist

Use this checklist selectively for security, data-integrity, operational, and migration changes. Derive test cases from the actual defect and the repository's documented contracts. A written test, mock result, green CI, and production observation are different kinds of evidence.

## Security and ownership

- Model at least two independent users/tenants and each relevant role. Check authorized and unauthorized reads and writes, including direct identifiers, joins, bulk operations, and inconsistent foreign-key ownership. Cover null or optional ownership explicitly where allowed.
- For PostgreSQL RLS, use a disposable instance with the real schema and migration sequence. Exercise the restricted application role rather than a superuser, owner, or role with BYPASSRLS. Inspect effective grants, policy composition, USING/WITH CHECK, RLS enablement and FORCE status when relevant. A SQL string test cannot establish RLS semantics.
- Check that sensitive values do not enter logs, fixtures, diffs, PR descriptions, or telemetry. Use synthetic credentials and data. Do not access production or weaken authentication, isolation, or approval policies.

## Data integrity and concurrency

- Reproduce the failure before the fix when possible. Assert the persisted state and side effects, not merely response codes or mocked call counts.
- Exercise failure midway through a transaction, concurrent or stale revisions, duplicate requests, retries after an ambiguous response, idempotency, and rollback as applicable. Use independent connections or isolated workers for races; avoid relying on arbitrary sleeps.
- Check that incomplete data is not published as complete. For checkpoint/resume, simulate an interrupted run and a fresh worker restoring only compatible checkpoint data. Verify isolation between workloads and exactly-once effects where required.
- For time-sensitive data, use explicit time zones, controlled clocks, boundary instants, holidays, missing inputs, and finality rules as relevant.

## Migrations and external dependencies

- Verify migration ordering, current and target schema versions, upgrade behavior on representative existing synthetic data, preservation or explicit quarantine of inconsistent rows, and downgrade/rollback limitations. Treat destructive data repair as a separate authorized operation.
- Run database tests only against a disposable instance with restricted credentials and an explicit test database guard. A skipped integration test is not a pass.
- Mock HTTP, mail, storage, and other external dependencies; test retryable and permanent errors, timeout, rate limits, partial responses, and exhausted retries. Keep real tokens and paid endpoints out of tests.
- For workflow or deployment changes, test positive and negative trigger/path cases, missing or shallow Git history, and safe failure behavior. Distinguish ordinary CI, preview builds, and production deployments; do not trigger prohibited operations.

## Evidence and merge gate

- Record the exact revision, test commands, exits and pass/fail/skip counts. Document unexecuted checks and why they could not run.
- Inspect final diff and verify the current PR HEAD, required checks, skipped/cancelled jobs, reviews and unresolved threads. Compare any stale review's SHA to HEAD. Never treat an old green run as current.
- Describe prerequisites, operational risks, and reversible rollout/rollback steps when relevant. Do not perform deployment or merge unless explicitly authorized.
