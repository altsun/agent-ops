# Contributor intent handoff — offline verification only (L3)

The existing planner receipt checksum authenticates neither its origin nor
authority. It includes observation-specific fields (including read count and
evidence), so a second independent observation can intentionally have a
different checksum while the intended README bytes are identical. Never
reinterpret its existing digest. This verification-only bridge models a
separate, stable canonical intent and demonstrates a fresh synthetic
re-observation. It installs no runtime component, workflow, credential,
writer, scheduled job, policy permission or repository adoption.

## Exact source and properties

Base: signed Agent Ops main 445ba5f6391b2b68cd7139c2cbb2a332efea9c02
(tree ec2ae74c03715b51cae2d395ec5f200f980d803e).
The existing pinned pure V4 generator, synthetic planner and P2 reference
census are reused with exact source-byte checks. Their files and historical
evidence are unchanged. Existing fixture inputs are fictional GET transcripts
only, not authenticated provider observations. This prototype covers the
four already-selected P1/P2 read-only repositories (ForkLens, Manga Reader,
Relationships, Dependency Updater), main only. It does not expand that scope
or assume portability to fork-main.

Define stable intent as a sorted-key, compact, UTF-8 JSON object with schema,
repository name/immutable ID, owner ID, default branch and exact base commit,
exact central revision and generator blob, canonical closed PR census digest,
sorted old README blobs/byte hashes **for every required file**, and sorted
changed paths with old/new Git blob and SHA256 byte digests. The actual pinned
planner reads both complete censuses, tree and selected file blobs, renders
bytes, checks the competing open PR census and rename paths, and performs the
P2 repeated target namespace census with known default positive control.
The bridge independently recomputes the actual byte digests, retains each
observation's separate original plan hash, and compares the full intended
objects plus their digests. A changed census holds even if render bytes are
equal. A bilingual file which needs no update is still part of the bound
baseline. Open unrelated observations can differ without changing intent.
A no-change observation never yields a changed-path handoff.

The synthetic prior receipt separately binds run ID, attempt 1, event,
observation time, plan checksum and intent checksum; the retained prior
receipt and intent checksums must match. The fresh run ID must be distinct,
times exact integer UTC epoch seconds in chronological order, prior age at
most 900 seconds and fresh age at most 60 seconds at the model decision.
These are illustrative closed model bounds, not approved live timing,
cryptographic provenance, owner grant, or a live clock. Strict JSON shape,
duplicate-key and noninteger-token refusals; capped synthetic input.
No trust is conferred by a caller supplying a checksum. Both receipts
are reconstructed from synthetic transcripts. Only a future independently
authenticated hosted receipt and separate owner authorization could provide
an actual authority boundary. Outcome is MATCHED_SYNTHETIC_INTENT_ONLY or
HOLD, always writer_authority=false and actual_provider_calls=false.
No network path, provider client, Git mutation or credential handling.

## Rerunnable verification

Risk L3 because a later writer could act on a stale/ambiguous plan. This
prototype is intentionally verification-only. Independent literal oracle
uses the existing fictional original/output strings plus an independently
stated six-row closed census and expected full intent fields; no expected
render/digest is derived from the implementation under test. The shared
assumptions are the published JSON serialization and cryptographic hash
primitives. Check 32 literal repo/acknowledgment/line-ending/unrelated-PR
worlds for complete byte and digest equality. The independent 7-bit
conjunction has 128 worlds, 1 admitted; only all required guards true passes.
FP/FN 0/0. Actual pinned planner/P2 calls are exercised via synthetic GET
transcripts, not a second model of their rendering/checking algorithms.
Distinct positive observations with unrelated competing PR and different
read counts produce different plan/receipt digests yet identical intent;
exact freshness boundaries admitted. Twenty-three reason-specific negatives,
including stale/retrograde/future observation, repeated run, prior checksum,
central/source mismatch, no-change/foreign source, missing/extra observation,
branch and open PR overlap, unchanged language baseline drift and changed
census despite identical rendered bytes. Six actual source omission
mutants each admit its specific otherwise-refused witness, including one
which incorrectly skips fresh matching-reference checks while preserving
prior observations. Zero survivors. Actual CLI one positive and four
sanitized refusal controls, including malformed/duplicate/noninteger JSON.
A preliminary mutation which skipped refs on *both* observations failed
because the historical transcript still had unconsumed reads; this was
corrected to isolate fresh omission, not counted as a successful mutant.
All four final native/WSL normal/-O runs pass, elapsed 0.625/0.657 and
0.894/1.236 seconds respectively; evidence.json records exact counters.
Existing verification-only tests and a focused ordinary pytest wrapper are
the relevant scope; whole unrelated suite and actual hosted CI NOT RUN.
No actual provider calls, security scan, contributor discovery or live
execution claimed.

    python -I -B verification/contributors-intent-bridge/check.py
    python -I -B -O verification/contributors-intent-bridge/check.py
    python -B -m pytest -q tests/test_contributors_intent_bridge.py

## Before any separate future writer is considered

A genuine hosted changed PROPOSAL_ONLY read (not connectivity-only
NO_CHANGE) is still required, including exact immutable run SHA/attempt,
independently corroborated scope and completeness. Existing hosted receipt
explicitly records permission_verified=false and writer_authority=false.
The synthetic bridge proves neither live transport completeness nor
freshness/authenticity of a provider receipt. Preserve existing observation
receipt digest and define a versioned authenticated intent handoff
separately; no live interpretation of this prototype.

A separately authorized writer must independently acquire/render current
scope, compare canonical intent and exact expected source, guard target
ref admission before each stage, and check exact one-parent signed commit
and changed blobs, then one Draft PR with exact readback. Fixed branch
absence is a lock attempt, not hard exclusion. GitHub GraphQL expected
head only protects its target branch, not an atomic cross-ref/PR transaction.
A concurrent actor may change state after rechecks. Stale/unknown ACK,
partial mutation or conflict must HOLD and be reconciled read-only;
never retry blindly, overwrite or force-delete. Normal human review,
ordinary CI and approved merge/cleanup remain independent. No auto-approve
or merge. This PR candidate does not implement such a writer.

Current GitHub App workload federation is in public preview and requires
a private organization-owned app; the observed owner is a personal
account. A personal-account installation token needs independently
authorized App registration, selected installation permissions,
protected workflow/ref and credential storage/expiry/rotation/revocation,
and hosted acceptance. Contents/Pull requests write is not ref- or
operation-only authority. Prefer read-only planning and separately approved
ordinary signed PRs until those prerequisites are satisfied.

Primary references:
- https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/workload-federation-in-github-apps
- https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app
- https://docs.github.com/en/actions/concepts/security/github_token
- https://docs.github.com/en/actions/concepts/billing-and-usage
