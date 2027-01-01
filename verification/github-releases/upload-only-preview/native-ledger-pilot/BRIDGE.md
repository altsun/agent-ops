# V3 separate dormant native authority/readback bridge (synthetic only)
This is a separate preparation; prior model, native V2 and Agent Ops combined
inactive source candidate untouched. No actual GitHub ref, ruleset, environment,
workflow/configuration, release, artifact upload, API call or credential
access. All executable tests use synthetic HTTPSConnection. Not active.
The old one-job .disabled projection remains historical; new
bridge.workflow.yml.disabled projects two jobs (both literal false, hard CLI
HOLD). Neither registered in .github/workflows. The exact proposed synthetic
repo/ref/environment remains altsun/agent-ops ID1450053763,
refs/heads/mana-release-ledger-cas-pilot-20261231-01 and
release-ledger-cas-pilot-20261231-01.

## Documented read primitives and trust boundaries
- [Actions run-attempt jobs](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt) and [run approval history](https://docs.github.com/en/rest/actions/workflow-runs#get-the-review-history-for-a-workflow-run) with Actions read. Exact run attempt1, repo/head/source/actor, sole prepare and pilot name/IDs/status, complete pages and owner reviewer ID/comment/env. Waiting pilot job ID can be absent during prepare; it is observed after approval in the exact in-progress pilot job. No guessed ID.
- [Artifact metadata](https://docs.github.com/en/rest/actions/artifacts#get-an-artifact) with exact digest/ID/workflow run. Direct-file official pinned upload/download, no archive decompression, digest mismatch error. The manifest cannot incorporate its own artifact ID/digest; producer writes canonical manifest bytes and returns artifact ID/digest. Owner approval comment after upload binds SHA of exact manifest bytes + observed artifact ID/digest + run1/pilot-name. Pilot compares independently downloaded bytes, artifact metadata and exact job readback. No mutable version/other run artifact.
- [Active branch rules](https://docs.github.com/en/rest/repos/rules#get-rules-for-a-branch), rule detail and [environment GET](https://docs.github.com/en/rest/deployments/environments), [deployment branch policy](https://docs.github.com/en/rest/deployments/branch-policies). Require exact synthetic-only ruleset with active nonfastforward/deletion/linear/signatures and explicit empty bypass actors. Missing bypass list (possible permission restriction), additional inherited rules, unknown or contradictory readback HOLD. GitHub environment GET documentation does not expose an administrator-bypass flag; this option must be independently authenticated exact operator setup attestation and actual fresh settings readback before job (no blind assumption, no permission widening). Environment sole owner reviewer and exact main branch policy; owner chooses one of two modes, explicitly included in manifest:
  1. prevent-self-review true, distinct already authorized initiator and owner reviewer, no new credentials.
  2. Sole owner initiator AND separate exact environment review, new synthetic-only environment prevent-self-review false only if owner explicitly approves same-owner mode and protection-admin bypass disabled/verified. This is not independent two-person approval and does not relax any existing environment.
  If neither available or exact provider/operator readback cannot be verified, HOLD.
- [GraphQL GitSignature](https://docs.github.com/en/graphql/reference/git) exposes isValid/state/signer user. Git commit verified source/genesis and exact reviewed workflow byte hash, sole orphan genesis marker tree. Read final exact ref, commit sole genesis parent, preserved marker blob plus exactly one winner addition, verified signature and observed signer/author/committer IDs (nullable). One later ref reread and no target Actions runs. No assumption actual GITHUB_TOKEN signer equals initiating owner. External integrations cannot be proven absent purely by Actions data; authenticated operator pre/post acceptance remains required. No actual provider error enum or signer prior knowledge required for the synthetic discovery itself. Unknown actor/signature or generic error after actual allowed synthetic pair remains DISCOVERY_HOLD, not CAS pass. Error receipt only bounded ASCII machine type and exact response digest, no raw message.
- Read transport accepts only fixed symbolic canonical repo/run/env/ref/rules/artifact/object calls and literal GraphQL read-only signature query; canonical TLS verified api.github.com:443, GET/GraphQL query only, max32 requests per phase client, 262144 response cap, 12s per socket plus monotonic deadline, no redirect/retry/partial-page/uncertain read, conservative actual rate header >=50. Does not read environment or private credentials. The token would be passed by the separately approved activated workflow job, not extracted or copied. GitHub rate limits and runner capacity must be reverified, outer job 5min cap. No permission grant or paid usage inferred. The actual metadata endpoint fields/visibility have not been acceptance-tested; undocumented/missing fields or actual 403 => HOLD, no alternative credentials/API route.

## Inactive bridge wiring
prepare read-only context on exact registered workflow SHA (default branch
execution source, never main mutation target). Source and workflow separately
reviewed before registrar activation. The current callable prepare_manifest
produces a bounded canonical manifest from independent signed workflow/genesis,
repo/run/rules/environment observations. The .disabled workflow projects
pinned checkout with persist-credentials:false and pinned direct artifact
handoff, exactly same-run pilot download. The current CLI intentionally never
reads token or emits manifest; future separately reviewed activation must
explicitly wire hosted job-only token/context/operator attestation and call
functions, persist exact manifest bytes and expose official action-produced
digest and ID. No token access or upload was executed here.

The admitted synthetic pilot requires exact native job context and owner
approval readback plus operator setup/no-bypass/nonreentry/free-budget evidence.
Operator booleans in this offline model are typed trusted inputs; they are NOT
a real authenticated authority mechanism. Native bridge still needs supported
independent exact operator attestation/readback (e.g. owner-provided signed
scope manifest and authenticated verified settings; no extra credential)
and verified job-only context/token injection. Missing evidence stops. A
definite new one-use grant/run/actual job ID must be consumed before pair.
Noncommitted uncertain result/reentry cannot be solved merely by SQLite on
ephemeral runner; actual one native job/run1 nonreentrancy must be established
or keep HOLD. Do not claim native release authority.

Exact synthetic-only setup explicitly accepts two writes to one protected
ref for discovery of actual writer/signer/error. DiscoveryNativeHTTP
inherits real fixed GraphQL mutation transport, no arbitrary endpoint or
third write. Signed winner and demonstrably explicit expected-head
rejection may produce DISCOVERY_WITNESS_PREVIEW only under synthetic inputs;
unknown signer/error preserves sanitized observation and DISCOVERY_HOLD.
No risk acceptance of wrong/unknown authority itself. The actual provider
error classifier must be separately reviewed from exact bounded semantics;
no fabricated expected error enum (fake test type is not native provider
contract). If native response permits no demonstrable causal evidence,
keep HOLD. No generic error accepted. Actual signed/actor observations
would be read-only facts, not an authorization lift to real ledger or release.

## Practical separate approval sequence
1. Publish only the separately authorized dormant source PRs after existing
gates; no pilot source registration here. Check current workflow/CI settings.
2. Obtain owner explicit approval narrow new synthetic-only protected ref with
signed orphan genesis marker (one file), exact new environment/ruleset and
owner review mode, no administrative bypass/no broad permissions, no other
ref/tag/release writes. Verify actual provider and owner settings readback
before attempting active test. Setup and canonical source/manifest fields
must be frozen to observed SHA/IDs/digests, not placeholder synthetic numbers.
3. Separately approve registered exact test workflow source activation after
independent review of job context/token/owner setup mechanism and actual
expected proof/readback permissions. Native job remains disabled if any
unsupported permission/identity readback; do not route around denial.
4. One free bounded synthetic hosted run only, approved environment comment
after exact artifact receipt, two mutations once, no retries; actual outcome
and retained proof/limitations, no release/asset operations. Keep protected
synthetic ref/evidence by default; separate cleanup approval if needed.
5. Only after actual authority and acceptance separately reviewed, consider
real ledger integration/source activation and separately approved real draft
upload-only. Existing release workflow and both dormant V3 gates unchanged.
Do not bump a version to prove automation; no actual release until separately
authorized exact full gate. Native GraphQL CAS is not CAS on release assets.

Final exact bridge verification: all 12 commands Windows/WSL normal/-O exit 0.
Prior pure pilot 32 worlds, 1 admit FP/FN0, 35 controls, 7 model and 8 YAML
mutants. Native mutation path 39 controls, 4 mutants, max2 inert attempts.
New bridge 16 approval worlds, 1 admitted FP/FN0, 26 direct controls,
5 actual source omission mutants and 8 exact workflow projection mutants;
inert integrated pair exactly two writes, hard bridge CLI HOLD exit2.
No actual provider, network, credentials, settings, source registration or
workflow execution. Both owner-review modes independently checked in exact
inert fixture; neither is currently verified as configured on GitHub.

## V4 independent review correction: authenticated admission time fence
Independent review of V3 found a concrete temporal regression: setup issuance
100/expiry 200, prepare at 120, admit at 121, then clock 99 could yield
DISCOVERY_WITNESS_PREVIEW with two inert writes. V4 preserves all previous
source unchanged except bridge.py, check-bridge.py and this receipt. Admission
now contains typed issued_at, prepared_at, admitted_at, expires_at and exact
SHA-256 of complete canonical admission readback, requiring
issued <= prepared <= admitted < expiry. The owner comment digest binds the
prior immutable manifest (including issuance/expiry/prepared time);
admitted_at is a separate independently authenticated later observation,
not retroactively claimed as part of the owner's earlier comment. Both
request payloads and the consumed one-use authority claim bind the exact
admission receipt digest and run/job/artifact identities. Supplied
observations remain trusted synthetic model inputs; no actual authentication
bridge or native live authority is established.

The sticky shared locked temporal fence reads monotonic positive integer clock
ticks at initial invocation before any claim, after claim, before and after
each separately authorized concurrent mutation, and immediately before/after
the complete final readback. Every tick must be >= last/admitted_at and
strictly before expiry. A normalized mutation observation timestamp must
equal its actual posttick and be >= its matching pretick; later readback time
must be >= all mutation observations. Invalid type, rollback, expiry or
invalid source permanently stops further admissions through this invocation.
Already in-flight sibling calls from the exact authorized pair cannot be
recalled or rolled back; HOLD remains and no third dispatch/retry/reclaim.
The original prior witness now yields zero claims and zero inert writes.
Actual per-attempt rollback after first uncertain response verifies no
additional dispatch/replay beyond the already-authorized pair. The real
trusted time source and owner-authenticated admission receipt mechanism still
require separately approved hosted proof. No live token or API use.

Final V4 all 12 exact normal/-O Windows/WSL verifier commands exited 0.
Prior pure/native counts retained; bridge 16 approval worlds/one admit,
FP/FN0, 26 direct controls,5 bridge mutations,8 disabled YAML projection
mutations; new 24 temporal controls and 5 actual temporal omission mutants.
Actual earlier clock99 witness false-admission removed; same grant cannot
replay on any post-claim temporal failure. No actual provider access.
