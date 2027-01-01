# Inactive same-repository hosted ledger CAS pilot candidate
Separate from current Agent Ops combined source tree 98d3b4f12723263159adb041f5c371309ad0ab97. No modification to V3, original release workflow/publisher, actual ref, rules, environment, credentials, CI or deployments. Current main at preparation 1e34e22cdb69d4cfefab25c20260a54924270818. The proposed synthetic ref is a fixed distinct name, not an existing real ledger:
- repository altsun/agent-ops immutable numeric ID 1450053763 (public PR #232 metadata)
- refs/heads/mana-release-ledger-cas-pilot-20261231-01
- isolated environment release-ledger-cas-pilot-20261231-01
- unique same-repo one-use job pilot; projected workflow future .github/workflows/release-ledger-cas-pilot.yml, source under approved exact main commit; main is execution source only, never mutation target.

## Official supported primitives and unknowns
[GitHub workflow GITHUB_TOKEN](https://docs.github.com/en/actions/concepts/security/github_token) is an installation token restricted to its repository. [Installation authentication](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-as-a-github-app-installation) and [GraphQL authentication](https://docs.github.com/en/graphql/guides/forming-calls-with-graphql) support GraphQL using GitHub App installation credentials. [App permission guidance](https://docs.github.com/en/apps/creating-github-apps/registering-github-apps/choosing-permissions-for-a-github-app) requires testing actual mutation permissions. [createCommitOnBranch](https://docs.github.com/en/graphql/reference/commits#createcommitonbranch) takes explicit expectedHeadOid, appends to the branch and updates it, signs automatically only when supported. Docs do not establish that this exact repo's GITHUB_TOKEN can use the mutation under actual protections, which signer will be observable, or precise error enum for stale expected head. No assumption that status 403/422, generic GraphQL error or race timing proves conflict. No actual GraphQL call has been made.

[GraphQL rate limits](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api) document 1000 points/hour/repo for standard GITHUB_TOKEN, 100 concurrent requests shared limit, secondary rules and content limits. Those are service ceilings, not this account's measured remaining quota or authorization. Proposed one bounded two-request concurrent pair only, no retry, no loop; conservative preflight at least 50 GraphQL points remaining from actual headers and no secondary restriction/Retry-After, max 5-minute job, bounded per-call timeout and response size, no other writes. If current rate/runner/free scope unverified or any rate denial, stop rather than retry. Ordinary API best practices discourage unnecessary concurrency; this one deliberate tiny synthetic race needs explicit scope approval.

[Environment rules](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) support public repo required reviewer; [review history](https://docs.github.com/en/rest/actions/workflow-runs#get-the-review-history-for-a-workflow-run) returns reviewer/decision/comment/environment IDs. It does not document approval decision time. Future approved bridge must independently verify exact owner principal, expected writer identity, complete history and sole exact approved comment binding grant manifest digest (including declared issue/expiry, exact run1/job workflow SHA and source, synthetic ref and genesis OID/tree, protection snapshot digest and residual risk). Trusted observation time separately, no guessed historical decision timestamp. Current owner/environment, writer signing identity, and live rights NOT verified. Only projected job permissions contents:write (repository-wide, unavoidable residual risk) plus actions:read for approval/job evidence. No PAT, new App, credential extraction, bypass, paid API, real release/tag, production or external write. Hard HOLD remains.

## Actual intended hosted witness, after separate activation permission only
1. Inspect live active repo, current ref inventory, inherited rules, workflows/CI/CD integrations, actor and signature requirements, free runner/rate budget. Confirm proposed ref and environment absent/unused; no reuse of an earlier pilot. Separately authorized owner creates exact synthetic genesis with one marker only, signed and pinned exact commit/tree plus repository ID. Establish active exact branch rule blocking force/non-fast-forward and deletion, requiring linear signed commits, no bypass, no relaxation inherited/main/tag protection. Confirm actual branch/environment preconditions by readback. If current required-PR constraints or token prevent direct signed metadata-only append, HOLD; do not weaken them. No actual branch, env, workflow registration, or settings operation authorized by this preparation.
2. Approved separate workflow registration is a later source PR (standard workflow_dispatch needs registered default branch source); this .disabled projection lives outside workflow directory and job is literal false plus CLI stop. Exact independently reviewed activated source must pin workflow SHA, owner-approved environment on main execution source, exact expected GITHUB_TOKEN actor, attempt=1, one authorized non-reentrant environment job. Required reviewer cannot be claimed merely because a variable or token exists. Confirm protection, grant issuance/expiry and digest-bound approval readback. No same-run reexecution on uncertain no-side-effect reservation, no new external credentials. If unsupported, HOLD.
3. Generate exactly A and B canonical small distinct synthetic file additions with identical expectedHeadOid equal to genesis, exact target ref/repo. Neither changes any previous file, no deletion, tag, branch creation, author impersonation, or release API. Submit both once concurrently with native GraphQL on a reviewed adapter (V2 dormant source below; no live bridge). Store no raw response bodies, tokens, or actual approval text. Request digests, result categories, commit OID, parent/changed path/digest and signature/expected actor plus exact readback only. No alternate API / force / retry / second batch. If an ambiguous failure, preserve state and report HOLD.
4. Verify exactly one successful result and one explicitly attributable expected-head mismatch. Unknown reason, 403/422 without causal evidence, timeout, second success, both failure, partial result or generic GraphQL error => HOLD. No raw unsupported conflict enum invented by this prototype: synthetic expected-head-rejection is a normalized classification requiring actual independently supported observations. Re-read complete exact final ref one child of genesis with verified writer/signature, preserved genesis tree, exactly winning addition digest, no prior changes or extra commit/file, unchanged rules and no unexpected trigger. Only then PASS scoped native CAS witness; actual release write authority/exclusive writer and durable ledger semantics remain separate gates. The synthetic fake's predicted OIDs are not expected real GitHub OIDs; native readback must independently observe real result.
5. Cleanup: preserve exact synthetic genesis/tree, signed child OID, event receipt, run/job and rules/environment readback. No automatic cleanup or deletion; branch protection intentionally blocks it. Owner separately decides retain protected metadata ref (preferred evidence during integration) or independently review exact deletion exception solely for synthetic inactive ref after proof no dependencies/user changes, preserve immutable evidence and restore temporary protection settings precisely. Never weaken real ledger, main/tag or historic release protections. No cleanup action authorized now.

## Offline model
check.py has no HTTP/client/token. Builds two pure request envelopes, verifies exact scope, expected head, complete signed genesis/owner/job/environment/trust inputs, typed expiry/rate and fixed two-call budget. Actual thread-safe inert fake compares head under lock, not a GitHub claim. Independent literal finite oracle enumerates 32 result/cause worlds, admits only one exact winner+explicit conflict corresponding to known readback. Direct controls cover ref, attempt, identity, time/rate, trigger, unsigned/wrong signer, parents, data and receipt drift; source omission mutants witness fail-open errors. Any actual actor, permission, conflict reason, concurrent server linearization or cleanup still unverified. No live upload, release/tag/branch mutation, setup, credentials or environment changes. Run python -I -B check.py and python -I -B -O check.py. Projected YAML has literal false condition, fixed ref and hard exit 2; no native transport wired to the job.

Actual final offline evidence: Windows Python 3.12 and WSL Python 3.10 normal/-O
all exit 0: 32 result/cause worlds, one admitted, FP/FN=0; 35 direct controls,
7 actual model omission mutants and 8 actual disabled-YAML projection mutants
killed, one real local thread pair (two inert fake calls). Projection parsed
with existing PyYAML, no installation. An intermediate source-slice syntax
error in checker mutation harness was corrected and all four final checks
rerun. No hosted/native API calls, no real ref, environment or permissions.

## V2 dormant native fixed HTTPS adapter
The earlier pure pilot model and exact fixed request planner are preserved.
The new source native_adapter.py adds only the canonical mutation transport:
Python standard library HTTPSConnection with verified TLS to api.github.com:443
and literal POST /graphql, no URL input/proxy discovery, no redirect following,
alternate endpoint, authentication fallback, automatic retries or secret
reads/logs. The credential would have to be explicitly injected by a future
independently approved authority bridge; this source never reads environment
or user credential files. Each adapter instance accepts precisely the two
planner-bound request objects and consumes each label before transport,
including failures. The actual native mutation string is the fixed
createCommitOnBranch expectedHeadOid operation; no other requests are
implemented. JSON bytes and response bounded (4096/65536), response
Content-Length/actual length validated, strict duplicate and nonfinite JSON
rejected, per-call socket timeout 12s and monotonic deadline before/after
bounded reads, no Retry-After or missing rate evidence accepted. Socket timeout
is not an absolute guarantee against OS resolver/TLS stalls; a future native
job still requires an independently enforced 5-minute outer termination cap.
No automatic retry after errors or timeouts; both exact requests submitted
once as the authorized concurrent pair, not a third write even if one returns
uncertain.

execute_native_pair checks exact synthetic grant/context and obtains definite
new one-use claim tied to grant/run/attempt and both exact request digests
from a separately established authority bridge before any transport. The
fake claim recorder is an inert in-memory model, not cross-run durable
authorization; native one-use reentry exclusion must be independently verified
even for a no-side-effect timeout before the real test. Strict normalized
success checks exact commit/ref identity. A raw GraphQL error alone does not
prove expected-head rejection: reject partial returned data and require
independent provider-specific evidence bound to the exact request digest,
bounded response digest and expected old head, with explicitly verified
normalized cause. The synthetic error marker in check-native.py is NOT claimed
to be a GitHub documented error enum; unknown actual cause remains HOLD.
Native approved bridge must establish how to observe and attest error cause
without raw response logging. The adapter accepts a separate independently
authenticated final readback callback only after exactly one attributable
success and conflict; exact signed winner/actor/sole parent/path/digest,
unchanged rules and no unintended trigger still required by classifier. This
source has no native final readback/owner environment automation or actual
provider authority; no fabricated signer or opaque gate uplift.

Minimal separate activation gates: verified repo and exact unique synthetic
ref, owner-approved signed genesis/tree and exact protection readback (signed,
linear, no nonfastforward/deletion, no bypass), separate owner-approved
environment required-reviewer configuration and exact approved default-branch
workflow SHA/job/run1, authenticated owner grant digest and time fences,
verified expected native writer/signature identity, one-use job non-reentry
including uncertain/no-side-effect request, exact rate/runner scope and
explicit repo-wide token/concurrent external writer residual acceptance. Need
separately reviewed source bridge to obtain required observations and inject
the native job token; no PAT/App, credential access, settings downgrade or
route around prior refusal. Source activation is not authorized by offline
preparation, current projection remains both if:false and exit2; native CLI
returns HOLD/exit2 even if constant is flipped. No actual GitHub calls.

check-native.py exercises the real ExactNativeHTTP request path with an inert
HTTPSConnection factory (synthetic token, no credential read); verifies
canonical TLS host/port/path/method/body/header, distinct fixed one-use pair,
redirect/denial/rate/timeout, oversized/truncated/duplicate JSON, generic/partial
error and exact proof, wrong ref/signer/parent/asset, no replay/no third write
and hard native CLI stop. Four actual targeted omission mutants. Run:

    python -I -B check-native.py
    python -I -B -O check-native.py

Final V2 exact source verification: Windows native and WSL normal/-O all eight
commands exit 0 (model 32 worlds / 1 admit FP/FN0, 35 controls, 7 model and 8
YAML mutants; actual native path 39 controls, 4 native omission mutants,
maximum 2 inert calls, hard CLI HOLD exit 2). Initial Python isolated import
failure corrected by explicit adjacent source resolution before final tests.
No native API call or provider observation; the actual credential and owner
bridge are not present. No prior pilot candidate modified.
