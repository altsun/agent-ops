# V10 expiring authorization prototype — offline only (L4)

Base: signed Agent Ops main `709c0ce00a4e6ae2c1295a7ae35f6d3993dbb592`,
tree `4a2d1e2960471db3cb59dcb184d7df9e7869f855`, ordered parents
`1ad14c7fdb9978b7173564dba123751280b069be` and
`c93757d6252ffb88b386d7a657fa67eea0ebb863`. The one ordinary public
source fetch was read-only. Existing registered workflow and V9 proof are
unchanged; old activation variable remains absent. No workflow dispatch,
new ref, release, tag, credentials, paid API or production access.

## Problem and decision

An earlier approved one-pilot launch was stopped **before execution** because
its proposed persistent repository boolean would remain enabled through
environment review and could survive interruption/abandonment. Actual
read-only reconciliation showed zero variables, zero pilot and target runs,
unchanged signed main/genesis, exact protection/environment and no new flag
receipt. Do not repeat the rejected action or delegate it to the owner.
A UI switch, variable, workflow enable/disable, delayed cleanup job, external
watchdog, or a finally block is not independent expiry/recovery evidence:
each can persist after client/provider interruption. This separate candidate
does not execute the prior workflow or provide a route around the refusal.

V10 is a **disconnected source prototype**, not a ready-to-register workflow.
It adds a stdlib-only first gate, exact runtime orchestration with explicitly
injected inert factories, and a fixed read-only main-ref route extension.
There is no live CLI, real connection default, credential acquisition, or
new workflow registration. Review this exact source first, then separately
approve a new actual workflow integration and explicitly authorize each real
one-time pilot; the existing registered flag path stays inactive.

## Proposed stronger authorization contract

1. No ambient repository flag; only a manual main dispatch with a new
   canonical bounded V10 envelope, exact signed source identity, fixed
   repository/owner/reviewer identity and hard [issued, expires) interval
   at most 900 seconds. Owner actor ID 23631165 and both actor/triggering
   login altsun are required in hosted context; actual native readback
   separately requires owner actor/triggering actor ID, run attempt1, active
   status and exact current main. A nonowner, moved SHA, stale grant,
   malformed typed attestation, unknown context or missing inputs HOLD.
   The pre-checkout gate is a pure stdlib function independent of repository
   files and does not access a token. For future actual workflow, embed its
   **exact reviewed bytes** as a first inline step, with a checked digest of
   generated projection and positive/negative actual shell controls. Pass
   only the canonical receipt into the actual subsequent entry and validate
   it again. Existing checkout must retain persist-credentials:false. No
   explicit job token environment is mapped into the first step.
2. Prepare is read-only; one immutable bounded artifact and actual owner
   environment approval comment bind exact artifact ID/bytes/hash, manifest,
   run_id, attempt and job. The owner review must be separate and actual
   provider readback must contain exact sole approved owner/environment
   entry; a new run using the same setup cannot borrow the earlier artifact
   or approval. The envelope kind is not itself owner authority. Independent
   owner operator evidence and actual explicit approval remain mandatory.
3. At pilot start recheck first-step receipt binding, expiry and exact
   source/run; a sticky invocation clock detects rollback and expiry across
   admission/claim/mutations. The protected environment can hold a job
   beyond the 5-minute execution timeout; approval before the deadline does
   not extend it. After expiration or abandonment, any later approval still
   fails closed before the entry reads an explicit token or prepares
   mutations. Verify cancellation and main drift at actual native run fence
   before provider pair. A concurrently cancelled job or mutation already
   in flight cannot be recalled; the fixed pair, timeouts and expected head
   still bound the synthetic scope. No authority to retry.
4. Existing immutable protected genesis and expectedHeadOid fence: exactly
   two synthetic operations in an admitted attempt, at most one winner,
   old genesis never reused after a winner. Same-run marker consumes before
   even an unknown outcome. A separate run requires a fresh run-specific
   actual owner approval, same-run rerun attempt>1 HOLD. The local marker is
   **not durable across infrastructure replacement** and neither GitHub
   environment approval nor this proof establishes global atomic
   cross-run consumption. If both writes had no side effect and platform
   independently replayed attempt1 after replacing the runner, this model
   cannot prove the one-use property. Real production requires a separately
   verified durable cross-run reserve/terminal append, no inference from
   this experiment. The owner/admin may still change settings or source,
   the eventual ephemeral pilot token has repository-wide contents:write,
   and owner self-review is not independent two-person review. No global
   exclusive authority is claimed.

The projected first gate is not deployed or wired into actual Actions.
No actual provider token is ever obtained by the prototype, and mock
read/transport factories are required explicitly. The fixed additional GET
route is exact main ref only; no generic route input. Inert integration reaches
32 of the unchanged 32 read-call budget (no spare read headroom); a later
actual workflow integration must verify its full transport/read count and
bounded time, never silently raise limits. Official native environment
approval, job token/signature, actual artifact/receipt, cancellation status,
GitHub run identity and CAS behavior remain unverified in V10. Do not claim
hosted acceptance. The previously documented one-day 8192B artifact and two
5-minute standard public jobs still require an actual fresh approved free
capacity observation for the future attempt.

## Formal and actual inert checks

```
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-expiring.py
python -I -B -O verification/github-releases/upload-only-preview/native-ledger-pilot/check-expiring.py
```

Independent finite oracle enumerates 1,792 combinations from literal owner
identity, triggering actor, event/ref, attempt, exact source, envelope kind
and seven clock values around issuance/operator check/expiry. Only three
explicit identity/time tuples are admitted. FP/FN=0 and positive nonvacuity.
This is exhaustive in that bounded domain, not a theorem about arbitrary
GitHub values. The actual complete pure parser and inherited V9 bridge
also exercise malformed/rehashed attestation, typed scope, cross-run receipt
and approval replay, native run cancelled/foreign/moved main,
late start after previously granted approval, both no-side-effect mutations
with local one-use refusal, one signed synthetic winner and unknown error
HOLD. Actual inert HTTP adapter validates exact fixed read route and unchanged
bounded read/GraphQL transport, not a live provider. Source omission mutants
(actor, attempt, expiry, kind, source; cancelled/main/floor; actual inherited
approval omission) yield intended counterexamples, not unrelated crashes.
Controls 42, mutants 9/9, max inert reads 32. Both normal and optimized
interpreter checks required. All reported outcomes are synthetic; no
production, release or hosted authority.

Historical V9 source and check-registration/check-hosted/bridge/native
fixtures remain byte-identical. Actual live workflow projection (including
generated exact pre-checkout shell, no persistent flag, no direct execution
of this disconnected prototype, exact receipt and protected environment)
requires a fresh independent reviewer and new explicit owner approval.
