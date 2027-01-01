# V10 integrated inactive workflow preview (L4)

This extends the exact independently reviewed disconnected V10 tree
`556e2d56fde4eee0ff027353c77e5f881397c0de` on signed main
`709c0ce00a4e6ae2c1295a7ae35f6d3993dbb592`. Previous five V10 files,
all historical V9 source/proofs and the existing registered workflow remain
byte-identical. This preview is **not** an approved or active GitHub workflow.

## Threat and scope

The prior flag-based launch was denied before execution because a persistent
activation boolean could survive the operator and leave a capability open.
Do not retry that action or use an indirect/user-performed substitute.
This new proposed workflow has **no repository activation variable**, no
enable/disable mutation, no schedule or push event, and no cleanup dependence.
It uses a bounded canonical one-attempt owner dispatch, first-step expiry
fence, separate actual protected-environment owner approval bound to the
specific run/attempt/artifact/manifest and fixed native synthetic CAS pair.
The original flag remains absent; no actual flag, workflow, settings,
credential, provider mutation, release asset/tag/production or paid call.

## Exact executable projection and current boundary

- `expiring_projection.py` produces `expiring.workflow.yml.disabled`
  outside `.github/workflows`. Its pre-checkout source is the byte-bound
  frozen `expiring_precheck.py` (canonical LF SHA256
  `e91e1d2fc3c21677998a503632b92e69265759866242b7156620bfb7d29a0642`).
  One first step in each job executes exactly that code in Bash/Python
  with no explicit token mapping; no checkout or other action precedes
  it. Rejects owner/repo/source/event/ref/attempt mismatch, malformed
  canonical grant or TTL [issued, expires) violation. The safe bounded
  receipt is base64 of canonical JSON bound to exact run, source,
  envelope, job and clock. Only that one fixed output is written to
  the fresh regular GitHub-provided step-output file, within runner temp;
  no user-selected path, extra output, token or arbitrary payload.
- Both jobs have standard ubuntu-latest, five minute timeout, one
  prepare and one protected pilot; exact concurrency group and no
  cancel-in-progress. Prepare only contents:read/actions:read. Pilot's
  separate exact environment requires actual owner approval; ephemeral
  token is contents:write/actions:read for the repository, not a claim
  of branch-only GitHub token authority. GitHub might allocate a job
  token before the first step; this fence prevents explicit lookup,
  checkout and transport use after rejected admission, not provider
  token allocation itself. Checkout pin/ref/persist-credentials:false,
  direct artifact upload one-day retention, exact artifact ID/download
  with digest mismatch error and tokenless owner digest receipt are
  preserved.
- `expiring_entry.py` is the exact projected command; it currently
  requires explicit injected factories and clock for an offline test.
  The direct CLI is deliberately hard HOLD before reading any
  credentials or environment; the projection **must not be registered
  as-is**. The actual entry's injected path executes the previously
  reviewed precheck receipt/fresh native run/owner/source fences,
  existing bounded approval/manifest/artifact/rules/genesis verification,
  monotonic invocation clock and expected-head pair. The reader accepts
  only the existing fixed routes plus exact current main GET, no generic
  input or read budget increase. Maximum inert calls 32/32. The exact
  native GraphQL mutation adapter only accepts the existing two
  synthetic envelopes. Factories are explicitly injected into the
  test, never discovered through CLI, environment or external source.
- Approval is run/attempt/artifact-specific. A different run with a
  fresh first-step receipt still cannot borrow prior manifest/approval.
  The environment approval can wait independently of the job timeout;
  the reviewed precheck and runtime reject starting at/after expiry,
  even if approval existed earlier. The same sticky invocation clock
  detects rollback before or during the pair. Cancellation/native main
  drift before pair refusal, one winner and no retry are exercised in
  the inherited V10 proof. A pair already in flight cannot be recalled.
- The future actual registration must separately bind the exact
  reviewed native connection factories (without generic selector,
  broader permission or hidden environment path), remove the hard
  preview-only CLI stop only in a fresh exact approved source version,
  and replace the old registered workflow via ordinary reviewed source
  PR. Neither that binding nor registration or a dispatch is authorized
  by this prototype. The old flag workflow remains unchanged/inactive.
  A real registration must preserve historical exact proof by explicit
  versioned evidence rather than silently repinning or waiving old
  checks. The complete new registered source must be independently
  reviewed and its exact post-main gate accepted before any separately
  approved hosted run. Actual GitHub environment admin/owner protections,
  exact signed source/genesis, free storage/compute capacity, fixed
  one-run manifest and actual platform run/artifact/digest are fresh
  prerequisites. No assumed provider observation.

## Rerunnable independent proof and actual inert execution

```
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-expiring.py
python -I -B -O verification/github-releases/upload-only-preview/native-ledger-pilot/check-expiring.py
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-expiring-integration.py
python -I -B -O verification/github-releases/upload-only-preview/native-ledger-pilot/check-expiring-integration.py
```

New workflow oracle independently checks literal exact jobs/permissions,
conditions, step order, pinned actions, inline source, receipt plumbing
and artifact constraints. Separate scheduler enumeration covers 96
bounded literal combinations with 2 scheduled (case-fold native
expression edge) and FP/FN0; actual first shell rejects non-exact casing.
The actual Bash code copied from the generated projection is executed
against purely synthetic hosted context on both native Git Bash and
WSL. 30 actual shell controls include owner/actor/trigger/source/ref/
attempt/event/invalid envelope, nonempty and out-of-root file refusal,
expiry and owner omission witnesses. The actual entry program is called
with exact shell receipt and inert fixed adapter factories; it produces
a read-only manifest, token-free exact approval comment, two synthetic
requests with one definite winner and HOLD on unproven error cause,
and refuses replay. Four integrated CLI controls; 14 actual source/
workflow mutants killed; zero real calls; 32/32 read limit. Direct
default remains HOLD. Existing V10 pure proof remains 1792/3 bounded
worlds FP/FN0,42 controls,9 omission mutants. All five preexisting V9
proof commands are retained unchanged.

On Windows the existing independently verified Python3 alias (SHA256
42ac541168e97dedb9aabd8be335539fc41c682e414b9e8d137b164fb68683b0)
is added only to the isolated child Git Bash PATH, not installed or
configured globally. On WSL the existing Python3 and Bash are used.
No dependence on user credentials, inherited token or shell startup.
This test is not a theorem about arbitrary provider/platform behavior.

## Explicit remaining risk and acceptance

No durable cross-run claim is established across runner replacement
after an uncertain no-side-effect pair; attempt1 and separate run-bound
owner approval and one protected expected-head winner are synthetic
scope only. Owner/admin settings mutations, token's repo-wide potential
during admitted job, platform cancellation/pending-run replacement and
in-flight operations remain residual risks. No global exclusion,
provider atomicity, signer, error taxonomy, upload, publication or
production authority claim. Real production requires independently
verified durable claim and terminal ledger, separate approved exact
release mechanics. Actual hosted workflow, provider permissions, env
approval and job cancellation/readbacks, real signature/error evidence
and zero charge acceptance remain NOT RUN. No dispatch or mutation
should be performed simply to test the preview.
