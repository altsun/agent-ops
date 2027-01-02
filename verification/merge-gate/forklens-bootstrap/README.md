# ForkLens merge-gate profile bootstrap (source only; HOLD)

Risk L3: proposed canonical gate profile, not a gate deployment. Exact Agent Ops
base `379d47e6b6e3199d1ed0564f61616ea4ef243a40`, tree
`cfad409bb7d362840157327b4e8c51deff609db9`.
Exact observed owner-controlled active public nonfork ForkLens
(altsun/forklens, repository ID 1513733717), protected main
`4f5da4e74de7daaebeb773864d7aed0269a4fbe6`, tree
`e13177275dec35dd764718e7ae53ddcb71ba1d1d`. Open contributor PR #26
HEAD `eec0a15ae6ff211d44eb5d576a47ff6eab8106ad`, declared base
`cc8ad9e1256eaf4e9426d5aebc196e1e668dae4d`; this candidate neither
changes ForkLens nor operates on that PR. Its current-base and browser
acceptance blockers remain separate.

Read-only registered workflow identity:
- Tests, ID 470313304, active, path .github/workflows/ci.yml,
  Git blob `b07f3b5d37c64ec6044360c5883d496eefe479af`,
  SHA-256 `d850840e358972a5b61aee35f74ba1217589fa4f06b38d71901d6759d84fc01d`.
  Exact public source bytes retained as ci.yml.txt (proof input only,
  not a registered workflow). Unfiltered pull_request and main push,
  permissions contents:read, one job `offline`, pinned checkout with
  persist-credentials false, pinned Node setup for Node 22, commands
  npm test and npm run verify. No package install or deployment step.
- Exact current main push Tests run 53118433443 attempt 1 SUCCESS,
  job 164487952809 `offline` SUCCESS. This corroborates workflow job
  name only; it is not PR #26 evidence or a new acceptance run.
- ScanCode license inventory (advisory), ID 471665462, existing
  .github/workflows/scancode-license-inventory.yml (main push/manual);
  CodeQL ID 475618942 dynamic/github-code-scanning/codeql. Both advisory,
  not substitutes for required Tests. No actual scan or acquisition.
- Publish Pages ID 470417605, manual-only exact reviewed main SHA gate.
  Not included as mandatory or advisory PR verification and not invoked.
- No local bridge, local profile or checker in the complete consumer tree;
  native main baseline 30976208 PR/deletion/non-fast-forward only,
  no required native status check, no merge queue/linear history observed.
  Current consumer enforcement is **HOLD / not installed**.

The public canonical profile uses the existing schema enum WORKFLOW_READY
to designate the compatibility mode for a future reviewed bridge, not
current installed readiness or authority. It requires exact workflow
identity/digest/job, exact current-HEAD independent review, and the
consumer-owned additive local profile. The current public collector refuses
missing local profile before any workflow evidence can be collected.
The review policy matches the existing canonical public consumer pattern:
OWNER/MEMBER/COLLABORATOR, separate-run or independent attestation.
Owner-required designated independent reviewer still applies; same-account
attestation is not cryptographic identity or proof of independence.

## Verification

The new profile is validated against the existing profile schema in a focused
test; no canonical evaluator/policy/schema/workflow, native activation plan
or nine historical public profiles are changed. Replay:

    python -I -B verification/merge-gate/forklens-bootstrap/check.py
    python -I -B -O verification/merge-gate/forklens-bootstrap/check.py
    python -m pytest -q tests/test_forklens_gate_profile.py tests/test_merge_gate.py

The profile proof binds the fixed independently observed repo/workflow digest,
expected one job and review/advisory inventory. The independent literal
workflow/review categories and BLOCK > HOLD > ELIGIBLE predicate are compared
with the existing actual pure evaluator across 25 workflow cases, seven
review cases, three advisory cases and two draft states (1,050 worlds).
It checks positive exact Tests + review, failure/skip/missing/stale/wrong
workflow identity/job/PR/revision/attempt, latest rerun, review revocation,
draft and advisory-only evidence. Advisory success even with a decoy matching
workflow ID cannot satisfy missing mandatory evidence. Additional identity and
local-profile negative controls reject wrong repository/type/job/digest,
review disablement, missing local requirement and invalid additive inventory.
A fake inert collector with absent local profile must raise the exact HOLD
condition after two bounded metadata calls; no real API client or credentials.
Four actual evaluator omission mutants independently witness false admission
on digest, required job, independent review and Draft omission; each accepts
the known-valid case. Bounded source-level/model evidence, not a proof of
GitHub, hosted runner, app identity, real contributor status or server-side
enforcement. No actual PR, merge, scan, provider call, deployment or settings
change.

## Safe staged adoption sequence (separately gated)

1. Review and merge canonical source profile only after exact Agent Ops
   current-base review and applicable CI. Keep activation plan and native
   rulesets untouched. Rebind exact source if canonical main changes.
2. Re-read ForkLens current base/PRs and actual workflow identity. Only after
   separately authorized consumer scope, use the accepted Mirror #19 pattern:
   add a local additive profile requiring the exact `offline` job and the
   two commands, pinned canonical integrity checker with PyYAML, and a
   protected-default-branch bridge calling the **full merged** Agent Ops SHA.
   The consumer bootstrap PR must itself meet the existing PR/CI/review
   policy; no bypass, no direct push, no action on external PR #26. The
   bridge is absent on the base until that reviewed PR merges. It must
   subscribe to Tests workflow_run completed plus trusted issue_comment
   create/edit/delete only; no pull_request_target, no PR code checkout,
   no secrets or artifact consumption, minimum existing permissions as
   defined in CONSUMER-CONTRACT. A missing bridge/local profile means HOLD.
3. After ordinary successful consumer main CI and actual live exact-HEAD
   check evidence with positive/negative controls (missing, failure, skipped,
   stale, Draft and review revocation), obtain separate explicit native
   activation approval. Preserve baseline and empty bypass; never require
   a check before its trusted producer is demonstrably available. Rollback
   must follow canonical documented policy without lockout/bypass.
   No App creation, check producer permission grant or event-policy change
   in this candidate.

Residual open Agent Ops #285: the existing GitHub Actions integration
15368 is shared, a same-name check from the same App is not cryptographically
bound to the intended workflow. This is not proof of a bypass or a dedicated
producer. #286: without pull_request_target, draft-to-ready may retain HOLD
until a subsequent required workflow or trusted comment; no trigger
expansion, no immediate lifecycle guarantee. Do not weaken any gate.
The native activation plan remains unchanged and activation is not authorized.
Overall #288 Phase 2 remains HOLD; no operational cleanup. Existing Pages
manual release remains separate, not triggered or approved here.

## Actual offline receipt

Native Windows CPython 3.12.0 and existing WSL Ubuntu-22.04 CPython 3.10.12
(unshare -Urn network-isolated namespace), normal and optimized commands:
all four exit 0. Each reports 1,050 worlds, six eligible admissions,
FP 0 / FN 0 / decision-class mismatches 0, 12 identity negatives, six
local-profile negatives, four actual evaluator omission mutants killed,
missing local HOLD, authority NONE. Native existing pinned dependency
toolchain ran the two focused pytest files: 46 passed, including the new
profile schema/receipt wrapper and existing canonical merge gate regression.
An initial wrapper line exceeded Ruff's 100-character limit; formatting
only was corrected, final focused Ruff exit 0 and repeated pytest 46 passed.
Final staged git diff check exit 0. Full other application CI not run.
No new packages, scanner, provider, actual PR or native activation actions.
The existing AO main was still the exact base at freeze; concurrent security
contract PR #311 has five disjoint paths. Reverify/rebind after any main
change before independent review/publication.

## Current-base rebind receipt (2027-01-02)

The preceding base and receipt are historical and preserved exactly. Current
candidate is based on accepted Agent Ops main
`fdfa951a9dac5a7e9c1e07750225f25b31d51e5a`, tree
`13d5195fe5101399d73e87abe37e67376444e235` (normal signed merge #311,
applicable main CI 4/4, CodeQL 3/3). Its five security-evidence source
additions are disjoint and preserved. The original five-path patch
SHA-256 `ee6ef4e0f206d774e971c0995d9965baa17ff7019fb3b849daa581fe7243e7be`
applied without conflict to this base; all five staged Git blobs initially
equal the original freeze. This receipt is the only subsequent byte change.
The canonical decision/collector/policy/schema/consumer-contract/native
activation plan blobs remain respectively 63a91b88, fa559493, b727b9c0,
da43548c, caa2cade, a56bdcc6, unchanged. No existing profile or native
activation configuration altered.

Fresh read-only ForkLens main, protected branch, current Tests registration,
exact raw workflow blob and required offline job/run evidence remain as
above; #26 head/base unchanged, no other consumer PR. #285/#286 are still
open and the current canonical trigger and native-authentication limitations
remain applicable. No contributor action or consumer mutation.

Repeated Windows CPython 3.12.0 and WSL Ubuntu-22.04 CPython 3.10.12
(unshare -Urn) normal/-O all four exit 0: 1,050 worlds, six admissions,
FP/FN 0/0, decision-class mismatches 0, 12 identity and six local negatives,
four actual evaluator mutants killed, missing local HOLD, authority NONE.
Native schema/focused canonical test pair 46 passed (6.22 s), focused Ruff
exit 0 and staged diff check exit 0. No acquisition beyond ordinary public
source materialization, no remote writes, provider/scanner, activation or
production. Independent current-base review and all applicable hosted gates
remain mandatory before publication; consumer bootstrap and native activation
are separate subsequent stages, not performed here.
