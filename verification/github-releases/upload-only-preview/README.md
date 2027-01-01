# Upload-only GitHub release artifact handoff (inactive preview)

Risk **L3**, release supply-chain identity and mutation authority. This is a
disconnected offline decision model, not a workflow or uploader. It changes
neither the existing native release workflow nor the full publisher. No live
write, token, credential, tag, draft, asset upload, publish, deployment or
activation is authorized or performed. All modeled actions are previews and
return `publish=false` and `write_authority=false`. The owner still approves
the exact draft and retains the separate manual publish/tag decision; the
intended future change removes the manual *asset upload*, not those gates.

## Actual current and historical evidence

Read-only repository metadata, 2026-12-31, current Agent Ops main
`d0de8e2a966955f9c0fe144cfa74114c38aaff88`. Existing native
[release workflow](../../../.github/workflows/release.yml) blob
`bfc186ecbea5550ed5bafe4f4e69dfe2333e2f61` already contains automated
draft creation/upload/verification/publication with the repository's
`GITHUB_TOKEN`. It is registered active but exact tag opt-in gated.
The only observed run, [52675827351](https://github.com/altsun/agent-ops/actions/runs/52675827351),
for v0.1.0 was skipped; no successful native upload was observed. No repository
variable/secret value was read. The cause of the skipped job beyond its
conditional gate is not proven.

The existing `scripts/release_publication.py` blob
`8b5db545f146ca0a708741e2b20fca6ed381a7b2` provides exact draft identity,
complete paginated census, upload URL/digest/size checking, no overwrite,
fresh tag/readback boundaries and an idempotent pure planner. The existing
`release_gate.py` `5a6e618d0e0ada4e6043013582b8a48ccc22d941` and
`release_package.py` `75c74f3e76f5f5f56c94e755c63a016de3ca0338`
provide exact CI, signed tag, authenticated provenance, allowlisted committed
package and checksum evidence. This preview reuses only the pure
`plan_publication` decision; it never constructs the API client, invokes
`publish_release`, emits an actual authorization or changes those modules.

The current immutable [v0.1.0 release](https://github.com/altsun/agent-ops/releases/tag/v0.1.0)
ID 503515432 was published 2026-12-30 06:56:45 UTC. GitHub readback shows
annotated tag object `43be21d12009b8ac36dabcd5c31b22e52d378a2f` verified valid,
target commit `67a7dff9596abba0f3e6cd64f4782d5d64b05d25`; exact tag CI
[52675827349](https://github.com/altsun/agent-ops/actions/runs/52675827349) success.
The following assets are uploaded, all uploader `altsun` (metadata only;
no asset download or byte re-verification today).

| Asset ID | Asset | Bytes | Reported SHA-256 |
|---|---|---:|---|
| 969950435 | agent-ops-0.1.0.tar.gz | 30549 | `104f9b120cc8faaa424dcbc13807145f24a0e487484ff65c4062db7bfab30757` |
| 969985870 | agent-ops-0.1.0.manifest.json | 6880 | `bd19a32e3ca75badf2449761909b3c61a71a417112597c2001ec4b4eeab1273d` |
| 969993458 | agent-ops-0.1.0.tar.gz.sha256 | 89 | `8378b7a28701760da7e539e29e3fee2dc93864fec88c8b151860520d43a937d6` |

Historical `target_commitish=main`: GitHub's documented behavior permits a
branch/default value because the parameter is unused when a tag exists.
The old strict publisher requires exact commit echo, so this preview **keeps
that guard unchanged**. The actual v0.1.0 is immutable and not an upload
target. Never try to retrofit it, reinterpret the branch echo as verified
tag authority, or move/delete its tag.

Repository default workflow permission observed `read`, can-approve-PR false;
no deployment environment observed. Active release tag ruleset 30858311
matches precisely refs/tags/v0.1.0, blocks update and deletion, no bypass actors.
No future-tag protection, approved environment or actual hosted write
capability established. These are separate blockers, not an invitation to
increase broad permissions or change credentials.

Official documentation: [create/update release and target commitish](https://docs.github.com/en/rest/releases/releases),
[release asset upload](https://docs.github.com/en/rest/releases/assets),
[immutable releases](https://docs.github.com/en/code-security/concepts/supply-chain-security/immutable-releases),
[workflow token permissions](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax),
[artifact handoff](https://docs.github.com/en/actions/tutorials/store-and-share-data).
Native contents:write permits release creation; the existing public-repo
provider supports upload before publishing an immutable draft. Documentation
does not prove the account's actual authorized token, permission, or atomic
compare-and-swap behavior. Prior local upload/API permission boundaries
must be respected: this is a proposed owner-approved future native workflow,
not an alternate route for an already refused action.

## Proposed future upload-only architecture (not installed)

1. Keep the existing authenticated signed-tag/TSA, CI and allowlisted package
   gate. A read-only producer builds once from the exact tag and records exact
   release-plan bytes and three assets, with SHA-256, sizes, commit, annotated
   tag object, successful tag CI and authenticated provenance. No upload from
   mutable workspace or rebuilt/substituted artifact.
2. A separately approved GitHub Actions environment for the asset uploader
   would provide an exact-draft, one-release approval. Only this job can have
   `contents:write` (GitHub does not scope that permission to one draft);
   others stay read-only. No new App/PAT or broad permission change. Artifact
   ID, its ZIP digest and exact run ID/attempt must be independently bound
   to the trusted producer, and record exact plan digest via trusted output.
   Future pinned official upload/download actions and exact artifact
   readback validation must be separately reviewed; a digest warning alone
   cannot be considered verification. No actual job/pins installed here.
3. Re-read exact existing mutable draft, ID, signed tag object/commit,
   provenance, approved environment, authorized CI receipt, complete remote
   asset inventory and owner approval over exact plan digest. Require the
   existing strict canonical metadata/asset decision to be resumable;
   no draft creation, no published/immutable target, no target-echo exception,
   no replacement/deletion. Require documented owner acceptance of residual
   repo-wide token scope and concurrent writer/TOCTOU risk for this exact
   draft; an absence of observed conflicts is not proof of exclusive access.
   Stop if any authority or visibility unknown.
4. Plan one missing asset at a time, upload only approved bytes with exact
   size/digest through the existing reviewed official endpoint/client; re-read
   exact draft and prior asset set immediately after. A successful response
   is not acceptance until exact added asset matches and all old metadata
   is preserved. An error/uncertain response stops all further same-run
   writes even if the asset appears uploaded. No automatic retry, deletion,
   or rollback. A later fresh separately authorized attempt may reconcile
   complete fresh state, uploading only remaining missing exact assets.
   A conflicting/starter/extra asset or missing draft blocks. If all three
   are exact, the upload-only job stops. Owner separately verifies and
   publishes the immutable release; no automatic publish or tag creation.

A later source change must integrate this plan with actual independently
established hosted observations, not just set all booleans true or use a
repository token to simulate approval. This model takes trusted typed evidence
as input, not verified GitHub statements. It verifies actual synthetic local
plan/asset byte digests, not a real ZIP download/artifact attestation, TSA,
CI, API response, permission or environment. Those are mandatory external
preconditions, including exact artifact digest and run attempt. An observed
race stops further writes but cannot undo a previous successful write.

## Formal model and controls

Independent finite oracle: exact all-True witness over ten ternary guards gives
only one admitted guard world. Asset state independent domain of three
approved names, each absent, exact match, mismatched digest or starter; 64
worlds. Expected action is HOLD if any mismatch/starter, otherwise only the
lexicographically first absent asset may be proposed, or COMPLETE if none.
No action is actual write or publish authority. Explicit per-asset reconciliation
controls test exact single-asset add, no event, wrong/extra new asset, existing
asset replacement, uncertain/error outcome and fresh partial resume. Type,
draft ID, tag/commit/target echo, environment, run/attempt/artifact and local
identity controls close the targeted failure modes. Six actual source omission
mutants must show literal invalid counterexamples; no real API or scanner
execution. Finite oracle FP counts unsafe admitted guard worlds and FN false
holds in the valid guard world, not release correctness metrics. Asset
wrong-decision count distinct. Bounds and fixture labels are independent of
the production pure planner.

Run from the trusted checkout (standard Python only):

```sh
python -I -B verification/github-releases/upload-only-preview/check.py
python -I -B -O verification/github-releases/upload-only-preview/check.py
```

Native Windows 3.12.0 normal and optimized, WSL Ubuntu-22.04 Python 3.10.12
normal and optimized: 59049 guard worlds, one admitted, 64 asset worlds,
FP/FN/wrong decisions all 0, 34 direct controls, 6/6 actual source omission
mutants killed. Model results are not hosted upload permission or release
acceptance. No actual workflow activation, build, tag, publish, API write,
new archive, or paid tool used. Separate exact-source PR approval and
independent review required. After that, separate exact-draft environment,
scope, token, artifact and tag/provenance verification plus explicit owner
authorization are needed for any actual hosted write.

## Inactive official Actions wiring and tested adapter (V2)

The projection `upload-only.workflow.yml.disabled` is deliberately **outside**
`.github/workflows`; both job conditions are literal false. The upload job
also has an unconditional pre-transport stop. The CLI `adapter.py upload`
returns HOLD/exit 2: `LIVE_AUTHORITY_BRIDGE=False`, and changing that flag
alone still cannot enable a live call. Nonempty approval text, a token, a
successful check or an approved draft by itself is not sufficient.

The actual projected producer calls the existing release gate with exact
signed-tag CI, provenance inputs, source archive and offline formal evidence.
It packages the three already verified bytes plus exact release-plan JSON into
a bounded deterministic single ZIP; no extraction or rebuild by uploader.
It projects the official single-file raw upload action, pinned v7.0.2
`cf430e030ddbb5b0abf93d22962f4752f3646cd9`
([release](https://github.com/actions/upload-artifact/releases/tag/v7.0.2),
action.yml blob `7cb4d1e81db55320b41217e1a78a1a46e3d2baef`), using
`archive:false`, `overwrite:false`, `if-no-files-found:error`, 1-day
retention. The privileged projected job consumes the exact same-run artifact
ID with official v8.0.2 download action
`9000827ccba6bdab643e8b6fd33ac0654aef8333`
([release](https://github.com/actions/download-artifact/releases/tag/v8.0.2),
action.yml blob `8b8c65029ccad20750a29fecb438eca5a607fc57`),
`skip-decompress:true` and `digest-mismatch:error`. Both exact action input
contracts were read from the upstream pinned source metadata, not installed
or executed. A hosted test must still establish actual service digest and
direct-file path semantics; if they differ, HOLD, not substitution.

The exact public approval manifest schema contains repository, tag, commit,
annotated tag object, owner-selected pre-existing draft ID, exact plan SHA-256,
producer run ID/attempt/artifact ID, exact raw artifact SHA-256 and environment.
`inspect_manifest` validates strict base64 JSON, exact producer observations
and actual bounded ZIP bytes; it never claims approval authentication.
The projected job wires the manifest via environment-controlled variable
`RELEASE_ASSET_APPROVAL_B64` and same-run outputs; the user or owner-approved
configuration would have to independently authenticate it and verify environment
approval, tag protection, authority and no-extra-cost before activation.
No such environment was observed. Do not derive trust booleans from the
manifest itself, supply alternate credentials, or circumvent a prior refusal.
The environment job has job-scoped `contents:write` and `actions:read` only;
even pinned actions in that job may access the repo-wide token, and external
writers remain a residual risk that requires explicit exact-draft acceptance.

`adapter.py` contains real narrow `NativeAssets` facade calling existing
official client methods `require_tag`, `get_release_by_tag`,
validated `upload_asset` only. No create/tag/edit/publish/delete method is
called or exposed by the facade. The control-flow uses injected transport,
fresh exact tag and draft reads before each prospective write, exact post-write
readback, and an inter-read drift stop. At most three missing assets requested;
any failure/uncertainty stops the same invocation, preserves confirmed prefix,
does not retry or infer rollback. A separately approved fresh identity may
resume a matching partial draft. Tests replace the native client with an
inert recorder and exercise actual adapter call sequence, incomplete/uncertain
writes and URL validation. Any published release (including an exact
asset match with `immutable:false` or `immutable:true`) is rejected as not an
upload target.

Separate finding concerning existing full publisher, outside this patch:
its existing pure planner's exact published match can return noop even if
`immutable:false`, and the same outcome meets its post-PATCH final check.
A later full-publication hardening must independently require immutable
terminal state and exact identity. This candidate does not modify that
publisher and cannot publish.

Executable checks (existing installed PyYAML verifies the actual projection,
not downloaded or installed by this work):

    python -I -B verification/github-releases/upload-only-preview/check-adapter.py
    python -I -B -O verification/github-releases/upload-only-preview/check-adapter.py

Native Windows and WSL normal/optimized all exit 0: 22 actual adapter
controls, 18 byte bundle/manifest controls, three adapter omission mutants,
nine workflow projection omission mutants, native CLI HOLD/exit 2. Earlier
projection checker iterations failed specifically on the checker using an
environment mapping key rather than value and a missing-key mutation
throwing unrelated KeyError; both corrected to literal intended assertions
before final proof. No workflow was run, no external service contacted by
the adapter/checker. Existing 59049+64 preview worlds and six mutants
remain unchanged. These artifacts establish a source candidate; the live
authority bridge is unimplemented and explicitly blocked pending separate
approved configuration and exact review. This is not a route around any
permission denial.


## V3 replay reservation, exact owner grant and authority boundary

On independent review of V2, a synthetic after-timeout followed by an
ordinary repeat of the same approval/run/context could resume the upload:
the caller's resettable uncertainty Boolean was not durable evidence. V3
keeps that Boolean only as an additional conservative input; the execution
adapter now requires an atomic, persistent one-use reservation before any
transport call. There is no implicit fresh ledger or recovery reset.

The exact grant binds a positive typed owner numeric account ID, a unique
nonzero 256-bit nonce, declared issuance/expiration (maximum 30 minutes),
exact canonical approval-manifest SHA-256, exact workflow commit SHA,
environment ID and the single upload job. The manifest remains bound to
repo/tag/commit/tag-object, existing draft ID, plan and direct producer
run/attempt/artifact ID and digest. Attempt is exactly 1, with fresh run
required for any additional authorization. Manifest canonical UTF-8 bytes
are required so the grant's digest and the inspected bytes are identical.
The actual independent environment/owner source is still unverified.

Official GitHub [environment protection documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)
describes required reviewers for public repositories, including Free, and
optional prevention of initiator self-review. The documented
[review history endpoint](https://docs.github.com/en/rest/actions/workflow-runs#get-the-review-history-for-a-workflow-run)
uses read-only Actions permissions and exposes decision, comment, reviewer
numeric ID and environment IDs. It does not document a decision timestamp;
environment created/updated timestamps are not approval issuance. A future
sanctioned bridge would obtain complete authenticated review history for the
exact run, project only those fixed fields, require the exact sole approved
record and a comment containing the exact grant digest (which incorporates
declared issuance/expiry and manifest identity), independently attest
workflow/job/attempt/producer and environment configuration, and record
trusted fresh observation time. This is a synthetic projection, not an
authenticated HTTP call or real approval. Neither arbitrary comment text,
an approval variable, nor unverified caller-supplied numeric identity is
native owner authorization. Current environment list was empty; no such
live configuration was observed. Same-owner initiation and reviewer policy,
future tag protection, whether the repository's write capability is
authorized, and residual token/race risk need separate explicit approval.

Synthetic SQLite storage models durable reservation across reopening the
same existing trusted file. Unique owner+grant nonce and run ID prevent
grant reuse or rerun even with altered manifest/artifact or changed nonce.
Reservation stores exact manifest and grant digests, draft ID and reservation
time; an active same-draft reservation refuses another run in that ledger.
A later reservation cannot move backward relative to earlier reservations
on that draft. Only exact current reservation may transition to COMPLETE
or UNCERTAIN. An exception or uncertain side effect preserves confirmed
prefix and consumes the grant; a crash leaves RESERVED and refuses replay.
A new grant and run with complete fresh state may reconcile a terminal
UNCERTAIN partial, but never erase or resume the old grant. Terminal ledger
failure itself yields HOLD. Missing ledger cannot silently recreate; explicit
initialization is only for newly allocated synthetic test files and refuses
overwriting. No global/external ledger CAS, exactly-once GitHub mutation,
cross-run persistence of ephemeral GitHub runners or external writer
exclusion is established. A crash-reserved draft needs explicit separately
reviewed recovery, not an automatic reset. Live bridge remains hard HOLD
until a supported durable authorization/reservation mechanism is established;
a one-time approval event, run_attempt=1 and Actions concurrency group alone
are not a release CAS.

The injected trusted synthetic clock must be a positive integer timestamp;
observation lies within issuance/expiry, and each subsequent check must be
monotonically nondecreasing, below expiration and within 60 seconds of the
observation. Check at reservation, before each tag/read iteration, immediately
before upload, after upload and after verified readback. A stale/time-reversal
or expiry stops further mutations (possibly leaving a partial remote state).
This deliberately conservative 60-second proof bound is not a production
timeout recommendation; a real bridge must verify refreshed observations
without resurrecting consumed grants.

V3 final current base `1e34e22cdb69d4cfefab25c20260a54924270818`:
same existing full publisher and workflow unchanged. The independent literal
grant oracle covers 128 finite worlds over owner, reviewer decision, attempt,
expiry, observation and current time; exactly 1 admitted, FP/FN=0. Actual
SQLite/fake transport tests cover no-side-effect and side-effect timeouts,
successful terminal result, repeated call after reopening same DB, same
nonce/new run, new nonce/same run, distinct grant/run exact resume, durable
clock rollback, leftover crash reservation and separate connection exclusion,
missing/reset ledger, invalid principal, workflow/job/environment/manifest
and typed time controls. Actual omission mutants witness admission when
reservation, pre-write time check, exact manifest/attempt/review/expiry/age,
clock monotonicity and durable rollback are removed. No actual GitHub
authorization or upload was exercised. Both projected workflow jobs remain
disabled; no existing release or tag was mutated.

Actual V3 verification: the same four commands above (check.py and
check-adapter.py, each normal and -O) on Windows Python 3.12.0 and WSL
Ubuntu-22.04 Python 3.10.12 passed exit 0. Final preview 59049 guard worlds
(one admitted), 64 asset worlds, FP/FN/wrong=0, 34 direct controls, 6/6
omission mutants. Final grant finite oracle 128 worlds, one admitted,
FP/FN=0, 7/7 grant omission mutants; 59 actual durable/replay/temporal
controls, 21 actual adapter controls, 20 byte bundle/manifest controls,
5/5 adapter omission mutants, 9/9 inactive YAML projection omission mutants,
actual native CLI HOLD/exit 2. Initial V3 adapter syntax and chained
comparison mutation-anchor errors were corrected and the relevant exact
normal/optimized checks rerun; an unsuccessful fixture-insertion anchor
attempt changed no files, then the corrected final bundle checks passed
on both platforms. No workflow/remote execution occurred.
