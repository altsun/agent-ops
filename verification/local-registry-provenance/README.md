# Generated-token local registry provenance (L3)

Base: ef20a5aed56aa6aaffa17593b492607af6aa2cf9. Security boundary:
scripts/local_registry.py can issue a registry hash for an existing
arbitrary keyring value. The existing Node API verifies an exact SHA-256
bearer digest (not a human password). A fast digest of an arbitrary weak
token can enable cheap guessing if the registry becomes available. This
correction limits new registry issuance to CSPRNG-generated machine tokens
with matching trusted local provenance. It does not change that wire
digest or any server authentication/runtime credential read.

## Admission and failure invariants

- Newly missing credentials are generated through secrets.token_urlsafe(32),
  the existing 32-random-byte machine-token contract. A separate nonsecret
  provenance marker in the trusted OS keyring service
  agentops-provisioning-v1 binds exact canonical token shape, device UUID,
  purpose, schema/generator and SHA-256 digest. No new persistent secret
  key is introduced, no plaintext file fallback. Shape alone is never
  accepted as evidence of generation. The marker is a trusted local record,
  not cryptographic entropy proof: a local attacker with write access to
  both records can fabricate them. No claim of resistance to compromised
  OS keyring or account, or retroactive entropy verification.
- Existing unmarked, malformed, empty, noncanonical, mismatched or
  wrong-device/purpose tokens are refused before any write or registry
  output, unless that purpose was explicitly selected for owner rotation.
  Missing token with stale marker is also refused unless selected.
  Existing operational credential reads in agentops.settings.token are
  unchanged, including explicit process-local overrides. No existing
  server digest is replaced/revoked by this patch: existing weak server
  credentials remain a possible hazard until deliberate owner migration.
  No automatic legacy enrollment or rotation, no actual credential touch.
- Every enabled purpose preflights before mutation, and duplicate token
  digests across enabled scopes refuse the entire registry. Explicit
  repeated --rotate options allow coordinated migration of all legacy
  purposes without partial registry emission. No implicit selection.
  The existing single-purpose programmatic/CLI rotation stays supported.
- Write/readback all required token+marker pairs, re-observe complete
  requested state, only then emit the same registry schema once.
  On observed write failure, compensate attempted entries in reverse
  order, including a backend failure after side effect. Restore only
  if current value matches this invocation's desired value and check
  restoration; unknown other writer or failed rollback returns a
  generic recovery-required error with no registry stdout or token.
  All errors exposed by this script are fixed nonsecret codes. OS keyring
  has no portable transaction or CAS; this is best-effort compensation
  and observed-state checking, not guaranteed atomic storage in the
  presence of process death, backend rollback failure or concurrent
  processes. Owners must not run concurrent provisioning or edits.
  A partial storage failure after process death may need deliberate
  recovery; runtime reads remain unchanged and an invalid marker blocks
  subsequent emission. Never claim server registry synchronization.

## Rerunnable independent bounded evidence

    python -I -B verification/local-registry-provenance/check.py
    python -I -B -O verification/local-registry-provenance/check.py

The verifier loads the actual script with fake in-memory keyring and fake
synthetic installation settings modules, and uses independent literal
state classifications and canonical marker expectations. It never imports
the real OS keyring, reads local client data or accesses a provider.
The existing verified Node runtime is used solely to execute the extracted
pure API TypeScript digest body against six literal synthetic tokens;
set REGISTRY_CHECK_NODE to that existing executable if node is not in
PATH. It does not import the API module, database, registry or network.

484 bounded combinations across two required purposes, eleven independent
credential classes, and explicit rotation flags: 169 admitted; FP/FN
0/0, every inadmissible world zero writes and no partial registry output.
25 direct controls include every new-pair write failure before/after
side effect, existing rotation rollback, rollback failure and external
writer preservation, final marker drift, silent write, duplicate digest,
invalid rotation/generation, two-purpose explicit migration/reuse, admin
scope and local-marker trust limitation. 10/10 actual source omission
mutants rejected, and six actual Python/API-TypeScript digest parity
controls pass. A marker fabricated by a malicious local actor is an
explicit positive trust-boundary witness, not evidence of entropy.

Windows Python 3.12 and Ubuntu WSL Python 3.10 normal/optimized runs
returned the same bounded counts using the existing Node 24.22.3
runtime. Existing focused pytest with an in-memory keyring and actual
candidate settings source: reuse/generation/rotation plus legacy runtime
read unchanged, 2 passed. Ruff on all three changed Python files passed.
No actual keyring calls, provider calls, server registry read/write,
production credential, revocation/rotation, paid API, or scanner
execution. Full hosted regression and actual CodeQL disposition remain
separate exact-head gates. This is a local source correction, not a
security clearance or proof that all deployed tokens are high entropy.
