# V7 synthetic protection visibility correction (L4; inactive)
The earlier V6 source (#252 HEAD
0cc97fe23051e3bce8b2d65379fd3257174d8231, tree
26c70d6e3118229643c71451c1a0b4d0b91a64db) remains preserved. The current
provisional base is its isolated signed commit, not the eventual merged
main. Rebind after #252 actual main acceptance. Only synthetic pilot
source/verifiers and this dossier change; real upload-only publisher,
ledger, current release workflow and prior receipts unchanged.

## Actual documented blocker
[Get repository ruleset](https://docs.github.com/en/rest/repos/rules#get-a-repository-ruleset)
explicitly limits visibility of bypass_actors to callers that can write
the ruleset. [Workflow token permissions](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#permissions)
do not offer administration/rulesets write; contents:write/actions:read
must remain least privilege. V6's requirement for job-visible [] is thus
not a supported assumption. Environment GET docs likewise do not
guarantee a can_admins_bypass field; UI permits disabling administrator
bypass. Do not grant broad admin/PAT/App permissions, skip rules, or
treat omitted fields as actual empty/disabled. Actual protected native
probe still NOT RUN.

V7 introduces exact synthetic-only residual acceptance:
- Owner independently verifies pre-run exact new synthetic ruleset via
  existing authorized owner UI/admin readback, actual bypass actor list
  empty; verifies new environment administrator protection bypass
  disabled, owner reviewer and main policy. Record sanitized evidence
  SHA-256; same exact owner digest approval authenticates setup, not
  native job authority. No guessed attestation or credential transfer.
- Exact setup includes allow_hidden_bypass_probe (typed bool explicit
  owner grant), canonical observable ruleset digest of identity/name/
  source/type/target/enforcement/conditions/created_at/updated_at/four
  required types, exact documented updated_at and environment updated_at.
  Strict fixed source/ref and active rule attributes, no inherited extra
  rules, unknown fields/params/errors/changed timestamps/digests HOLD.
  Owner expected no-bypass digest is separate from job observable digest.
- Job read records actual visibility separately. Explicit present
  bypass_actors must equal [] and explicit can_admins_bypass must be false;
  nonempty/null/true or malformed is HOLD even with residual acceptance.
  Omitted field HOLD unless exact synthetic-only owner residual
  acceptance; then record owner-attested-not-job-visible, never []
  or false. Preparation manifest, owner digest comment, admission and
  both requests bind exact same protection observation. Changed
  visibility or metadata between prepare/admission/final HOLD.
  Matching updated_at is a documented metadata drift detector, not
  proof no edits occurred (precision/TOCTOU/external-writer residual).
- Hidden probe sends at most the previously approved fixed pair to the
  protected synthetic ref only, preserves exact signed readback and
  error observations if available, and returns DISCOVERY_HOLD with
  post_owner_attestation_required even with a synthetic explicit
  conflict. Never certify native CAS, durable live ledger, release
  authority or overall security from job-hidden settings alone.
  Post-owner handoff binds public repo/setup/run/job/ref/winner, exact
  rule/env IDs, both observable protection digests and timestamps,
  grant/admission SHA, actual observed time and protection visibility.
  Independently authenticate actual owner and post UI/admin readback:
  same exact rule/env metadata, no bypass actors, admin bypass disabled,
  sanitized evidence digest and checked time >= observation.
  Optional [ruleset history](https://docs.github.com/en/rest/repos/rules#get-repository-ruleset-history)
  read by already-authorized owner context (Administration write required
  even for GET) can strengthen pre/post version comparison; never grant
  that permission to the job. Offline receipt shape checker only returns
  POST_OWNER_OBSERVATION_PREVIEW and write_authority=false; it does not
  authenticate actual owner, attest UI or upgrade the job result.
- Actual signer and documented expected-head conflict reason still
  unknown. Native CLI does not fabricate error proof; generic/ambiguous
  failure, unsigned/unknown signer or protection drift HOLD, no rerun.

## Supported setup vs owner UI (not executed)
Current exact main and existing rules readback are in CURRENT-BASE.md.
Public repo and normal standard hosted runner model support free
synthetic testing but actual artifact/storage/runner/rate capacity must
be rechecked; no paid/production or new credentials. Current connector
supports repository/rules/branches GET and normal PR/push pathways,
not repository administration mutations, environment/variables or
workflow dispatch. Use separately authorized owner UI (or existing
authorized owner CLI/API only if explicitly approved) for narrow setup.
Official APIs support ruleset creation via Administration write,
[environment creation/update](https://docs.github.com/en/rest/deployments/environments)
and deployment branch policies with administrative write authority,
[Actions variables](https://docs.github.com/en/rest/actions/variables)
and [workflow dispatch](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event)
with respective write access; no new credentials or broader job token.
Actual administrator-bypass setting must be verified in owner UI, not
fabricated by unsupported endpoint or inferred missing field.

Suggested minimal approval sequence, each bounded:
1. After #252 main verified, one gated V7 source PR; optionally combine
   a separately reviewed default-false workflow registration source
   variant (not dispatch). Verify actual existing activation variable
   absent/false before publication; then one ordinary CI/merge gate.
   No automatic host mutation (workflow_dispatch only).
2. Owner separately approves dedicated signed orphan genesis push
   to exact synthetic ref, new exact signed/linear/no force/deletion
   ruleset with empty bypass list and new exact synthetic environment.
   Owner sole-reviewer same-owner explicit separate comment option
   allowed only for new env with no administrator bypass; never
   claim independent two-person approval. Verify actual owner/admin UI
   readback and freeze exact setup/observable metadata and evidence
   digests. If source permissions cannot establish protections without
   broader rights, HOLD; no actual release/tag/main mutation.
3. Separate one-run approval after setup/free capacity and exact
   registered signed source; owner enables exact flag and dispatches
   attempt1 no rerun. Read-only prepare artifact and exact digest
   comment owner approves. Final only two fixed synthetic mutations.
   Hidden protection residual acceptance is explicit, no external
   writer/exclusive claim; independently verify post-owner settings
   and actual native signer/conflict evidence. If unknown, HOLD with
   retained evidence, no second attempt. Deactivate flag separately
   and retain protected evidence ref by default. No real tag/release.
4. Real durable ledger, separate marker-only synthetic asset upload
   acceptance and real owner-approved draft remain later gates.
   This probe never authorizes release upload or a version bump.

Actual offline normal/-O Windows/WSL all 16 prior/new check commands EXIT0.
Pure32 worlds/1 admit FP/FN0,35 controls,7+8 mutants; native41/5;
bridge16 approval worlds/1 admit FP/FN0,26 direct/5+8 mutants,25
temporal/5 mutants, new 24 independent visibility worlds/5 admit
FP/FN0,43 visibility/post-owner controls,6 omission mutants; hosted26
controls,6+8 mutants. Hidden signed/explicit synthetic witness remains
HOLD and post-owner readback requested; actual native token, permissions,
settings, UI attestation, CAS and release NOT RUN. No provider call/write.

## V8 correction (provisional, #252 parent)
The earlier nested post-owner receipt accepted a rehashed contradiction between top-level and nested observable digest/timestamp, or unknown nested visibility.
Require exact typed nested rule/environment objects, exact key sets, digests and timestamps equal to the bound top-level values, valid visibility enums, and at least one hidden field for post-owner shape preview.
The same nested validation now runs against canonical setup in discovery admission before the mutation pair.
17 new literal non-vacuity/adversarial receipt controls (including rehashed combined prior witness, malformed/missing/extra nested keys and rehashed admission before writes); one actual omission mutant reproduces the prior false preview.
The source-only disabled activation projection also places a case-sensitive POSIX shell guard before either checkout, independent of GitHub's case-insensitive expression comparison and the CLI's exact lower-case gate. Actual CLI uppercase denied in each phase before other environment lookups; casefold mutation demonstrates non-vacuity.
Normal/-O Windows and WSL replay all four checks 16 commands EXIT0: preceding counts unchanged except bridge adds 17 nested-binding controls and one mutant; hosted now 29 controls, 7 CLI and 9 workflow omission mutants.
Only inert native adapters; no actual GitHub scheduler, provider reads/writes, credential, owner or hosted authority established. Existing historical V7 receipt retained above. Global release authority remains HOLD.
