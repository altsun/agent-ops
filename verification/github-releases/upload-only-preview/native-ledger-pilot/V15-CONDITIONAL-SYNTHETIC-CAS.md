# V15 conditional synthetic CAS preview (L4; inactive)

Original exact signed base f2bdf1d7433d11572a61dfb32f70684d835f1b1a,
tree ca2abae358cf8cdc3a2fb054d8ea64274bdae4f5. Current native preview
rebound onto exact signed #264 main b9983562c3220dcab4df976ab9170d946d113ae5,
tree 8cb994ccd6dfb3bf3297535175146c963b2d0392; #264 changes only contributor-hold
checker and README, disjoint from this release source. Registered V14 read-only
workflow and historical V10–V14 source/proofs remain byte-identical.
This patch adds an inactive library, its offline verifier and ordinary
pytest wrapper only. There is no workflow registration, invocation,
native credential selection or default provider transport. Direct CLI HOLD.

## Actual observation, conditional next step

V14 run 53115402724, sole job 164478422808, signed source f2bdf1d,
passed the full bounded read-only chain. Canonical sanitized receipt
d72b1f0df7a7d963cd9ccc7c3dfa3880f091a39bca0760b7853367e5e6c50c61:
DIAGNOSTIC_READ_ONLY, write_authority=false; both raw timestamp
representations differed but exact instants matched. Owner raw digest
dc6d1c03a3f938fa3387e520f7c2de78239b9323219bead8130e4a14b538dc58,
job raw eb7a63f41a8022f1f1ad7f5a0a913a8c294a4cba90234860ecbd8fc106e9d3d8,
owner/job semantic e38fa1fe833ffe86d73d2ecc5671eedb3ade32f9945ebba3394123a599d27e4e.
Job history observation false. Post-state owner history/rule/environment
unchanged, vars0, target protected genesis unchanged, target runs0,
artifact0, approval0. This supplies observed read-only compatibility,
not writer-token scope, signer, exclusivity, approval or release authority.

The original V10 setup parser and bridge.admit require
native_token_scope_confirmed/native_job_token_scope_confirmed true.
That is not established by V14, and exporting true from this receipt
would make an unverified authority statement. V15 uses a disjoint
conditional-synthetic-cas kind, rejects legacy grants and binds the
prior real receipt only as read-only research evidence. It accepts a
hypothetically separately reviewed future grant only with a literal
declared contents:write/actions:read ceiling, owner opt-in for precisely
two synthetic attempts and signer/error discovery, actual writer token
scope UNKNOWN, synthetic only, no extra permissions or routes, and
explicit acceptance that the ephemeral token ceiling is repo-wide.
All other exact owner/protection source and fresh TTL predicates remain.
No legacy native scope assertion is constructed or reinterpreted.

The future operator must independently observe exact owner-admin rule
history, no bypass, unchanged env/branch, protected signed genesis,
no competing runs, zero vars, free standard public compute and
one <=8KiB/one-day artifact storage; actual owner environment review
must bind the exact future run/attempt/artifact and manifest digest.
All current grant values from the checker are synthetic. No actual
future grant is minted by this source; owner consent for a source PR
would not be consent for an actual writer attempt.

## Reused boundaries

V15 pins the exact typed V14 owner raw public fields, semantic
integer-second/nanos digest and owner-attested history. Every physical
rules/ruleset pair in prepare, pilot admission and post-winner readback
is individually run through the complete existing V14 strict original
gate and two cached responses before returning only the exact
projected representation to the historical bridge. No new provider
read; other fields unchanged and both named instants exact. Protection
receipt must match across jobs; raw formatting may legitimately vary.
Sticky before/after every physical read and same invocation clock
through admission/pair; cap32, original 262144 bytes and 12 seconds.
Already in-flight physical calls cannot be recalled.

Reuse actual original shared_snapshot, exact live fences, signature,
genesis/marker, paths, source, artifact metadata and exact owner
approval predicates. V15 has a versioned manifest with complete typed
grant digest and bounded comparison receipt. Same old approval digest
algorithm binds actual artifact ID, exact raw bytes/digest, run/attempt,
pilot job name. New admission uses original legacy *data* shape for
existing pair executor's digest, but full new grant is bound by the
manifest SHA and exact owner approval, and operator digest by legacy
setup. No legacy authority assertion or old flag-based entry called.

Original fixed two request envelopes, expectedHeadOid equal to protected
genesis, two exact pilot/child-a.json and child-b.json paths; no other
files, refs, tags or releases. One local consume marker before mutation;
no retry even on ambiguous timeout/partial outcome. Real CAS winner
may be one, neither, or unknown; two successes forbidden by independent
expected-head invariant under API contract, not asserted on provider
without actual evidence. Preserve sole winner without rollback or
deletion (ruleset prohibits non-forward/deletion); if post-read fails,
report HOLD, retain state and never retry. Generic stale error cannot
be classified as independently verified expected-head rejection.
Arbitrary returned machine category suppressed as UNCLASSIFIED, only
bounded response SHA and fixed booleans. Actual_writer_token_scope
always UNKNOWN and write_authority always false in result. No durable
cross-run/runner-replacement claim or exclusivity; no release ledger
acceptance from this attempt.

## Official GitHub semantics and remaining registration blocker

[GraphQL commits](https://docs.github.com/en/graphql/reference/commits)
documents createCommitOnBranch, expectedHeadOid, signed automatically
*if supported*. [Repository rules](https://docs.github.com/en/rest/repos/rules)
and [ruleset rules](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)
describe branch restrictions and required signatures. No bypass or
actual native signer/identity is assumed. Conditional discovery is
reasonable only through normal provider enforcement and explicit
owner consent; if token lacks role or signing unsupported, actual
provider must reject; record HOLD and do not loosen rules or use an
alternate credential. A repo-wide ephemeral job write ceiling is
not branch-specific provider authority; existing owner/admin race
and cross-run local claim limits remain. If that ceiling is not
acceptable, stop and design separately reviewed least-privilege
mechanism, rather than enabling old persistent flag.

The V10 inactive workflow already pins single raw artifact upload
(archive:false) and download skip-decompress:true/digest-mismatch:error;
[official GitHub non-zipped artifact announcement](https://github.blog/changelog/2026-02-26-github-actions-now-supports-uploading-and-downloading-non-zipped-artifacts/)
supports that distinction. Actual native artifact transfer, SHA/size
and sole member path still must be observed; never confuse raw manifest
with ZIP container. No storage was used for V15.

The earlier V2 candidate was **not ready to register or launch**. It had only
explicit inert Python factories, no real token lookup or phase
workflow integration; next separate exact reviewed source must project
a new disjoint first inline pre-checkout/pre-token owner/source/expiry
gate in both jobs, canonical duplicate-free bounded envelope, verified
runtime source and exact workflow digest, no flags, top permissions
empty, prepare contents:read/actions:read, pilot contents:write/actions:read
only after environment approval, same run attempt1, exact artifact and
strict expiry after environment wait, no new provider surface.
Actual workflow hash and committed current source must be bound;
cannot use historical V14/V10 hash or observed V14 receipt as authority.
A source registration PR, actual one-run conditional write attempt and
owner environment review must be separately approved. Actual platform
permissions, signer, protected non-fast-forward rejection and storage
qualification remain NOT RUN. No production version bump/release/upload.

## Rerunnable proof and limits

Run on exact repo root:
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-writer-probe-v15.py
python -I -B -O verification/github-releases/upload-only-preview/native-ledger-pilot/check-writer-probe-v15.py

Independent finite conjunction of 8 dimensions (256 worlds, one
admitted, FP=FN=0) tests version, unknown role, permission ceiling,
two-attempt cap, read-only actual receipt, owner consent, typed history,
conditional synthetic scope. Reseal each negative to avoid trivial
digest-only rejection. Inert real native read/GraphQL adapter fixture
from prior V10 proof; independent literal request/target/marker/approval
oracle, one non-vacuous fake winner and generic rejection, exactly32
bounded read requests. 58 actual negatives include artifact/approval/
job/main/actor/environment/rule/1ns drift, denial/timeout, expired/
regressed/sticky mid-census, one-use replay after ambiguity, post-drift
after fake winner. 15 actual source mutants killed (version, unknown role, cap, conditional scope, owner approval omission, individual manifest/artifact typed predicates, inherited typed observation omission, canonical protection comparison omission and boolean policy omission). Direct CLI
hard HOLD. Prior V10 fixtures use fake signed source bytes; no V15
registered workflow/source runtime tested. Finite model and actual
inert integration are not provider or distributed proof. No network
or credential acquisition. No UI change.

## V15 typed-identity correction, separate V2 freeze

Independent review found the original inactive V15 manifest compared
run_id to the integer context using loose Python equality. A canonical
manifest with run_id 74.0, recalculated raw SHA, fake artifact metadata,
owner approval digest and literal request oracle was admitted. Actual
old inert probe produced DISCOVERY_HOLD, two mock writes and 32 reads,
with fake target genesis no longer current. Corrected candidate on
the same exact base produces HOLD, zero writes, two initial read
fences, genesis unchanged. This is a genuine gate defect, not a
digest mismatch or a provider observation. Original frozen V1 remains
separate.

Require positive non-bool integers for incoming manifest run identity,
new artifact ID/size and nested run/repo/head-repo IDs. Existing
manifest attempt, prepare ID/time and context types retain original
strict positive predicates. The new per-read typed observation fence
also covers every inherited loose numeric equality used here: repo
and owner IDs, run/attempt/repo/head-repo/actor/triggering actor IDs,
job IDs/run IDs/count, ruleset IDs, environment ID/reviewer ID,
branch-policy and target-run counts. Require strict booleans in the
environment deployment branch policy; 0/1 no longer alias False/True.
Original approval and signature identity positive-integer checks are
also exercised. No historical source changed. Selected admission
protection records are compared by canonical bytes (not dict loose
equality); the original protection records contain string digests,
timestamps and fixed visibility strings, so a float cannot impersonate
a valid protection string, but extra/malformed/wrong-typed values
and canonical disagreement still HOLD. Both raw reader and new
manifest negative controls are resealed where applicable so that a
mere digest mismatch does not satisfy the assertion. Target-run
float count after a mock winner yields HOLD, never rolls back or
retries. Independent source omission controls demonstrate the old
numeric/boolean aliases admit the same mock pair when removed.

Trust boundary: the Python API accepts caller-injected reader,
transport and one-use factories. Their inertness is NOT independently
established by the library and it does not prove arbitrary callers
safe. Tests explicitly supply only the existing inert synthetic
factory. This source is inactive and direct CLI hard HOLD; a future
exact hosted bridge must bind fixed native adapters, real run/job
identity, pre-token/checkout gate, explicit conditional owner decision
and exact protected normal forward-only operation. No actual writer
attempt or permission claim before that review and separate owner
authorization. This is not a workaround for the rejected persistent
flag method.
## V15 integration preview (separate cumulative freeze)

The inherited bridge uses dict equality for the injected one-use claim
echo. V15 now wraps the injected claim function: immutable expected
claim snapshot, explicit deep copy to caller, exact canonical bytes
and typed newly_consumed=true required before the old pair executor
can send. Actual equal-value run_id=74.0, attempt=true, artifact_id=83.0
and discovery_only=1 echoes HOLD without any fake write; removing the
wrapper admits both mock writes for the float/bool witnesses. The
underlying local O_EXCL marker/one-use limitation and no durable
runner-replacement claim remain unchanged.

The new writer_projection_v15.py generates writer_precheck_v15.py
from the exact V14 pure schema primitives and exact current V15
validate body. The inactive conditional-writer-v15.workflow.yml.disabled
is generated from the prior V10 skeleton with both new inline
stdlib first gates before checkout and explicit token handoff,
disjoint manual input conditional_setup_b64, owner/exact repo/source/
run/attempt/clock/no-debug and retained canonical preflight receipts.
Only two 5-minute jobs, no schedule/push flag, top permissions empty,
prepare contents/read + actions/read, pilot contents/write + actions/read
with exact existing synthetic environment; pinned checkout no persisted
credentials, full local transitive file digest checks plus clean exact
checkout/workflow raw-byte binding before explicit token mapping. Raw
single-file artifact pinned upload archive:false, no overwrite, one
day; <=8KiB manifest enforced in library. Exact artifact ID/digest and
owner digest receipt in prepare, pinned download skip-decompress and
digest-mismatch:error in pilot. Environment wait does not extend TTL.

The inactive generated workflow SHA-256 is
30a2e5f7ce2346c86738d7d1856460bdb25f44a0dad7f44291f41ced6ccec11d.
Actual active V14 workflow remains unchanged. The phase entry
writer_probe_entry_v15.py has explicit injected reader and transport
factories only; even if the inactive workflow were accidentally copied
into the active path, the native CLI exits HOLD in prepare, receipt
and pilot. It does not obtain a token or establish native binding.
The phase function checks exact retained preflight, checked-out source
bytes and grant hash before factories, exact immutable raw manifest
and tokenless owner digest output, then repeats full pilot admission
and binds local claim to the actual verified pilot job ID. Actual
factory inertness is only established for tested synthetic fixture,
not arbitrary caller code. The future separate native binder must
verify actual exact source, first-step gates and true job scope,
define fixed approved native adapters, and retain no alternate
credential or role claim. Future workflow registration and single
actual attempt/owner environment review remain separate approval
gates; no activation claim.

Rerun check-v15-integration-preview.py normal and optimized on the
same native Windows and WSL lanes. Actual 22 shell witnesses across
prepare/pilot, 12 phase/source/digest/expiry/direct-HOLD controls,
9 actual shell/structural workflow mutants. Full actual inert
prepare/receipt/pilot path uses the independent fixture pair oracle,
2 mock attempts, exact32 physical reads, one fake winner, generic
rejection DISCOVERY_HOLD, actual_writer_token_scope UNKNOWN,
write_authority false. Wrong source/receipt/late owner wait before
factory, wrong owner digest no pair, repeat no writes. Source-check
step pin closure and workflow structure statically checked; actual
live source-check checkout and native artifact/environment/provider
execution NOT RUN. No real credentials, provider calls, installations,
production, tag, release, upload, deployment or active workflow edits.

## V15 native binder — exact current base, inactive only

Historical V15 V1/V2 and integration freezes are retained separately.
On exact accepted #264 main b9983562c3220dcab4df976ab9170d946d113ae5,
the nine-path frozen integration patch applied unchanged before this
native addition (projected tree 1adae21eb27aadb68bc204e393916536afe3cdde).
No historical active source or old V14 workflow changed.

The regenerated inactive conditional-writer-v15.workflow.yml.disabled
SHA-256 161223df255ab7c24725c2f2d76cd6068c2a97fcbc928a517cf4e3c68254c72b
mechanically preserves both jobs, first inline exact pre-token gate,
source checks, artifact/owner digest steps and environment approval.
The only functional integration is the fixed native entry
writer_native_entry_v15.py --registered-synthetic-only {prepare,receipt,pilot},
and inclusion of the exact binder in both transitive source pin blocks
(14 local source files). Historical inactive workflow digest above refers
to the prior integration freeze; current explicit native candidate
digest is the one here. No active registration performed.

Native entry refuses any other CLI mode, malformed/expired/foreign
owner context, wrong retained first-step receipt, wrong active
workflow bytes, dirty or moved checkout, mismatch between inactive
projection and active source, non-identical file pin blocks or any
missing/extra/changed pinned file hash. Production fixed source
observation uses only bounded local read-only Git metadata and exact
local regular files; Linux uses /usr/bin/git. Local Git child receives
only explicit PATH/system fields, never an injected token or arbitrary
GIT_* overrides. Actual source root and exact checkout are verified.
The owner grant binds future exact signed main and exact raw workflow
SHA; no circular self-commit hash or source auto-repin. Both workflow
shell and native entry verify source; historical active V14 differs
and actual local source is refused before any token access.

Only after source/owner/retained receipt validation can the fixed
phase invoke lazy-read a single job-injected GITHUB_TOKEN. Prepare
uses the original fixed read-only REST plus fixed signature GraphQL
query; receipt reads no token and invokes no provider. In pilot,
actual platform environment approval must precede job start, and
the runtime repeats exact expiring precheck/source, then uses the
job-injected token only for bounded readback of immutable artifact,
actual owner approval history, environment/rules, run, signed
source/genesis and target. The fixed native mutation adapter is
constructed only after all those admission checks; no physical write
until exact typed one-use echo. Actual role still UNKNOWN; the
permission declaration and one specific conditional owner grant
are not claims of provider enforcement. No credential discovery,
arbitrary transport selector/route, retry, bypass or actual role claim.
Test-only source and connection injections have no CLI/env selector.

Minimal subsequent registration is mechanical: separately approved
source PR copying ONLY exact reviewed disabled workflow bytes to the
existing .github/workflows/release-ledger-cas-pilot.yml, retaining the
disabled file and all historical V14 evidence. Add/adjust versioned
current-registration verifier as required, preserving previous proofs,
actual native ordinary CI/CodeQL and independent exact review. No
active registration by this patch. Follow exact native readback of
new signed source, active workflow SHA/input/permissions/only manual
trigger, prior run history, protected synthetic genesis, sole exact
owner ruleset/history/no bypass and env configuration. Free public
standard two jobs each max5 minutes, <=8KiB/one-day artifact requires
fresh explicit owner storage confirmation. Only a separate fresh
owner approval permits ONE official REST dispatch returning exact
run ID with canonical disjoint V15 envelope and TTL <=900s. No
persistent flag or disabled-gate workaround. Owner alone approves
exact prepare manifest/artifact/run digest in environment while TTL
valid; cancellation, late start and owner/source drift refuse.
No self-review by automation, no approval replay or alternate
credential. The actual fixed GraphQL two attempts both use the
unchanged protected synthetic ref and expectedHeadOid=17acf274...
with independent literal distinct fake child markers. GitHub's
required signatures, linear/no deletion/no force rules remain intact.

If actual API role or signer unsupported, provider refusal is a valid
terminal HOLD. If one signed marker commit is observed and the other
returns generic/unknown error, retain bounded exact provider observation
and report DISCOVERY_HOLD (CLI exit2), not successful native CAS or
release authority. If acknowledgement is lost, actual side effect may
be unknown: verify read-only ref and history, never rollback, force,
delete, recreate genesis or retry. The one-use marker is local only,
still not durable across replacement; expectedHeadOid preserves
one-winner bound under documented provider contract, not proof of
exclusive writer control. A real release still needs independent
accepted durable reservation/terminal ledger and separately reviewed
actual upload/served-artifact path. Immutable release remains unchanged.

Rerun check-v15-native-preview.py normal and optimized. Independent
literal pin/route/marker/digest comparison, actual fixed native HTTP
adapters only with existing neutral mocks. Final native controls42:
exact source/receipt/owner/TTL no-token failures; coherent resealed
wrong workflow rejection; local actual inactive checkout refusal and
credential-free Git child; one read token per phase, tokenless receipt,
wrong approval/metadata no pair, full native inert 2 writes/32 reads,
generic rejection HOLD exit2, no retry after denial/timeout and lost
acknowledgement after a fake winner (no rollback), real direct CLI
HOLD. Two actual source omissions killed (clean flag and pin check).
One raw checkout comparison omission survives because independent
entry source/checkout grant checks still reject before token; actual
valid source is reachable and wrong checkout rejected by the second
guard, so do not claim all mutants killed. This bounded surviving
mutant does not prove universal equivalence. Historical V15 core
256/1 FP/FN0, 58 negatives/15 killed, integration22 shell/12 controls/
9 killed; all three checks Windows/WSL normal and optimized passed.
Actual native role, signer, artifact service, owner review, live
dispatch/CAS and release/upload NOT RUN. No overall authority or
security clearance.
## Exact local registration variant and stdlib-only dependency correction

This is the separately staged registration variant on exact signed #264
main b9983562c3220dcab4df976ab9170d946d113ae5, not live registration.
Previous exact inactive native tree e8b537ead27ecd3306a84fdb2652c5629db7e9f0
and patch e7bd7aef8c330253bbe04c37c86ab811f3aef427fff1e514f195e61fed481a7b
remain frozen. The new local active path
.github/workflows/release-ledger-cas-pilot.yml is byte-identical to
the updated conditional-writer-v15.workflow.yml.disabled, SHA-256
fb740152652315b1b963dc6cc48577cfd160f4763d545562b48ac118c6d6511f.
All other currently registered pathways unchanged. The live prior V14
workflow still exists until separately approved exact PR/CI/merge.
This intentionally removes the V14 live manual input dual_diagnostic_b64
and replaces it with disjoint conditional_setup_b64; requires explicit
owner approval of that removal. Same registered filename/ID proposed
for minimum surface. A separate filename would require a versioned
new fixed workflow path/source/actual run binding and review, not
silent reuse of existing exact path predicates.

Exact V14 raw workflow SHA-256
6c94d472ba532f872abf55517b0dc8978d18ab9ce4d41e393f84760e57132c0b
retained in diagnostic.workflow.yml.v14-frozen; historical source,
checker, evidence and live run history retained. Versioned
check-v15-registration.py verifies 44 exact pinned historical source
files using original historical verifier manifest data from independently
pinned source, not automatic repinning. Executes unmodified old V14
verifier with exact historical active workflow in isolated temporary
root for every V10–V14 historical mode. The historical standalone
V14 checker must refuse the new active workflow, not silently treat
V15 as V14. Ordinary historical test wrapper now calls the versioned
historical mode, preserving prior exact assertions. For current
registration run --current-v15: exact active/inactive identity,
6 actual registration-byte mutants, 2 actual new first shell gates
reject a canonical independently validated old V14 grant on the same
hypothetical source identity. Actual old read-only proof remains
256/1 worlds FP/FN0, 4 shells, 5 positive/28 negative/9 killed,
3 redundant survivors explicitly15 bounded worlds. No historical
source alteration or actual hosted acceptance from synthetic proof.

Dependency review found legacy check.py imports PyYAML at module load,
although runtime helpers/constants and prepare/classify have no YAML
dependency. Avoid relying on preinstalled/unpinned third-party library:
generated check_runtime_v15.py SHA
7781360e6ff7771a0227289651ce0ebbe428a215e08212577c90feb1a917f96c
is exact pinned historical check.py prefix through classify, before
fixture/verifier, removing only unused import yaml and normalizing the trailing blank lines to one final LF. Original check.py
SHA56cb7a7c488716ea8d3af9871b5e003905208102ff8471fdd981b7d09a27ae85
and all historical verifiers unchanged. Generated source is checked
against exact original pin, exact split/removed-import anchor and
byte identity both during projection and actual native startup.
Actual direct CLI uses a fresh Python -I -B -S process (no site packages);
fixed pathlib/importlib loader binds exactly this stdlib module under
legacy import name check before any legacy runtime import. Reject
unexpected pre-existing check alias in actual CLI, foreign imported
alias, unexpected runtime alias, drift, nonregular/symlink path or
loader mismatch. Imported synthetic fixtures may already have exact
historical module; actual imported native calls require explicit
injected neutral connections, not a provider default. Both source
gate blocks now pin 15 exact local source files including runtime
prefix. No package installation or network dependency.

check-v15-runtime-dependency.py: 21 controls, 9 exact historical/runtime
function source equalities, actual positive/negative runtime differential,
actual no-site import/direct HOLD and fixed-path decoy/alias/source
mutation refusal, full neutral native prepare/receipt/pilot with
PyYAML import prohibited and fresh runtime module binding (2 mock
requests/32 reads, HOLD/role UNKNOWN). The existing offline historical
test lane retains its normal YAML dependency; actual hosted native
runtime must not use it. No real provider.

Precise credential and observation boundary: GitHub Actions may
provision the job token before any step; checkout/download actions
operate with their normal implicit scoped credentials (checkout
persist-credentials:false). No claim of absent platform provisioning.
The first gate is before checkout/explicit token mapping and the
exact source verification precedes binder explicit one-token lookup.
Pilot owner environment review is verified by the platform before
job start; native readback of the exact owner/artifact approval
takes place using the job token before mutation. No actual token
role or signer claim. The preserved fixed pair executor observes
post-pair target ref, exact parent/tree/marker/signature, target
trigger census and unchanged protection, but does not implement a
post-pair current-main/run/cancellation fence. The prewrite exact
main/run/genesis fences and sticky time guard cannot recall a
physical in-flight call. External authenticated owner poststate
reconciliation is mandatory and must explicitly check current
main/run/target/rules/history/env/flags/artifacts, not infer all
unchanged from native completion. Local consume marker has no
durable cross-run/runner-replacement guarantee. Actual writer,
signature, native CAS cause, artifact service and release upload
remain NOT RUN; no automatic further release, no rollback/retry
after lost ACK/unknown provider side effect.

Rerun current and historical registration lanes:
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-v15-registration.py --current-v15
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-v15-registration.py --historical-v14
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-v15-runtime-dependency.py
Use -O for optimized lanes and prior core/integration/native checks.
Actual CI/CodeQL and independent review of exact registration candidate
are separate; one future conditional dispatch plus exact owner
environment approval requires fresh explicit scope including storage.
## #265 Windows CI portable shell fixture correction only

Actual hosted ordinary Windows run 53121530781 job 164497678307:
test_v15_inactive_workflow_integration_preview and
test_v15_exact_registration_projection failed before executing shell
because the historical V10 helper check-expiring-integration.py:103
requires an exact workstation-specific Python3 executable alias.
877 other tests passed. This is a real portable fixture failure,
not evidence of a runtime authorization defect, and prior failed CI
is not accepted or waived.

New V15-only v15_shell_fixture.py reuses the existing pinned V10
registration PortableShell (source SHA
41ef17deec18fbb0c44ac1548fb2bc5faefc2d1e61e2a2c60739061a0ab7f070),
which already exercises actual selected Git for Windows/OS Bash
identity and a fixture-private deterministic shell alias to exact
running sys.executable, confirmed by actual interpreter witness.
No existing MSI alias, package acquisition, global environment or
historical verifier edit. The original workstation alias refusal
check-expiring-integration.py SHA
4a708f970a1beaac0cd107afe507e67f36c92948557dc8a9345f4780b5c248cc
remains byte-identical. Both V15 callers now use the exact actual
shell step bytes through the portable helper, not a skipped or
rewritten shell. New fixture additionally verifies shell resolution
to the private alias, exact deterministic bytes, regular link-count
one path, fresh root, same running interpreter, exact child PATH and
closed synthetic env, no token or shell startup injection. No
relaxation of previous test expectations.

Run check-v15-portable-shell.py normal/-O: independent literal private
source/actual no-site Python identity, clean root (no alias present
in that root), harmless wrong alias rejected before invocation,
existing root and PATH/BASH_ENV/ENV/PYTHONPATH/PYTHONHOME rejected,
actual hardlink denied, actual symlink denied on WSL; Windows
unprivileged symlink creation unavailable, clearly not claimed passed.
Actual harmless wrong alias executes only when the exact-byte guard
is omitted in a synthetic source mutant; independent witness shows
nonvacuity. Native Windows 4 positives/9 negatives/1 actual killed
mutant, WSL 4 positives/10 negatives/1 killed mutant. No credential,
provider or production source access. All actual native runtime,
workflow bytes, source pin closure and historical evidence unchanged;
registered source SHA remains
fb740152652315b1b963dc6cc48577cfd160f4763d545562b48ac118c6d6511f.
No activation/dispatch/release or role claim. Hosted CI rerun requires
owner separate approval of exact corrected descendant.