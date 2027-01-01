# GitHub-only durable release claim feasibility (offline)
Current related source: Agent Ops V3 staged tree 8d2e259d28a834f1c2583f34d1322aad52aad2a7, base 1e34e22cdb69d4cfefab25c20260a54924270818. This standalone feasibility experiment does not modify that candidate or any repository. No actual GitHub ref, token, approval, environment, hosted workflow, upload, release, tag, branch protection, paid provider or database access.

## Recommendation: explicit expected-head native commit
Official GitHub [GraphQL createCommitOnBranch](https://docs.github.com/en/graphql/reference/commits#createcommitonbranch) appends a commit on a branch and updates the reference, requiring expectedHeadOid. It authors as the authenticating credential, and signs automatically only where supported. Prefer this single expected-head operation over REST [update reference](https://docs.github.com/en/rest/git/refs#update-a-reference), which documents force:false fast-forward behavior but no expected-current-OID argument. Two distinct sole-parent children of the same prior head cannot both be fast-forward successors of each other. This local Git graph property and expected-old update-ref result do not prove hosted concurrency or signature/permission behavior. clientMutationId is not documented as an idempotency key. Never force, never create/update tags, never target main/fork-main, never delete/reset/recreate a ledger. A no-op or duplicate response is not a newly won reservation. No runtime implementation of the native client.

## Proposed per-repository contract
One dedicated metadata-only branch per repository, exact ref and numeric repo ID, pinned verified genesis and strict allowlist. The owner must approve its separate purpose and narrow direct metadata append policy (not an exception to signature or no-force rules, not a code branch or PR bypass). Ordinary owner-authorized initialization only after separate consent; require exact active protection rules disallow deletion and non-fast-forward, linear history and signed commits, no administrator/bot bypass or relaxation of unrelated rule/main/tag protection, no workflows/deploy triggered unintentionally. If the actual repository's inherited required-PR/other rules or bot signature prevent appends, stop; do not broaden permissions. The proposed token is the scoped job GITHUB_TOKEN with contents:write and actions:read only, repository-wide contents exposure remains and requires explicit owner acceptance; no PAT/App issuance, global permission change, cross-repository token, or secrets. Official [rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) and [workflow token guidance](https://docs.github.com/en/actions/tutorials/authenticate-with-github_token) support the primitives, not actual owner authorization.

Require complete readback from known pinned genesis of exact single-parent signed chain, exact authenticated writer account/app ID and independent owner environment approval receipt for every append. Validate complete tree/diff at each commit: exactly one new canonical event file, all previous files untouched, no other objects/paths, no deletes/edits/merge. Enforce canonical strict JSON and hash only: numeric repo/owner/run/draft IDs, tag identity, hash scope of repo ID+draft ID+tag, one-time grant nonce, exact approval-manifest SHA, independently authenticated owner approval receipt SHA (manifest must bind workflow, environment, job, run attempt=1, producer artifact/CI/signed tag, exact bytes and residual risk), bounded timestamp, reservation OID, state, and terminal evidence SHA. No raw logs, approval text, secrets, assets, personal data or unbounded payload. Model cap 2048 events x1024 bytes, full chain always validated; real design must use bounded requests/time and rate budget, fail closed on truncation, missing records, invalid ownership, signature unknown, deleted ref, rewritten head/genesis, changed repo identity, cap or insufficient budget. Do not silently rotate or prune; separately approved successor design only after exact continuity proof.

Read current complete valid history, prepare one RESERVATION event, call native expectedHeadOid exactly once. Must receive definite successful response and independently read back exact appended commit OID, sole prior parent, exact event path/digest, full preserved chain and verified signer/approval. Inert fake predicts a commit ID for modeling only; actual GitHub generated commit OID must come from returned supported response, not presupposed. Claim receipt = prior OID, new event OID, path, digest (no authority from receipt alone). Both write attempts with same expected old head cannot be winners under intended primitive. A conflict, 403/422, non-success, timeout or ambiguous response/readback ends the attempt. No rebase/retry/alternate API. If committed before unknown response, reservation remains consumed; if no commit occurred, still no same-run replay because native attempt=1/environment/job grant and durable consumption admission must be proven (see remaining limitation). No implicit reclaim. Re-read complete active claim before each actual asset upload in later integration; a terminal/different claim/corruption => HOLD. Terminal only exact reservation and matching grant/run/draft/manifest approved digest, exact verified attachment receipt digest or uncertainty digest. Never claim rollback; crash leaves active RESERVED and blocks same draft until separately approved recovery. Distinct fresh grant/run after terminal UNCERTAIN may reconcile only already-verified exact current assets. Successful terminal does not authorize publication.

Critical residuals: the ledger protects cooperative verified writers, not arbitrary external privileged behavior; a same-token malicious actor can append structurally valid-looking records or bypass the workflow's gate; separately attested approval records and signer identity are necessary, not sufficient to prove exclusive writer. Native token repo-wide privilege means no per-branch/release token isolation. GitHub approved history docs do not establish exact time/author identity mapping without actual readback, and ephemeral job cannot rely on local state for a noncommitted uncertain reservation. To avoid same-run re-entry even if native reservation was not committed, the live bridge must establish exactly one environment job and attempt1 invocable once (including no rerun/manual same-run re-execution), or fail closed. No durable external CAS for release asset writes, only potential ledger head CAS. Neither this model nor an environment approval grants actual write authority. Existing V3 CLI remains disabled.

## Separate Neon fallback (design only)
[Neon Free](https://neon.com/docs/introduction/plans) documents no monthly fee but bounded quotas (100 CU-hours/project, 1 GB/project, 5 GB/project public network transfer monthly according to current docs). PostgreSQL [unique index checks](https://www.postgresql.org/docs/current/index-unique-checks.html) support atomic uniqueness under concurrent inserts; unique grant/run and active-draft partial index in an isolated database transaction could implement durable reservation with stronger database-side constraints. Requires separately approved provider/project/credentials, verified actual free quota, network, authorization, dedicated no-production DB, least-grant service role, and independently verified concurrent transaction and recovery receipt. It would add external provider and credential risk, and still cannot make GitHub release writes CAS. Prefer supported GitHub-only design if real protected-ref authorization and token signer proven. No Neon access, no package install, no payment.

## Required future approvals (none granted by this experiment)
1. Owner explicitly approve a separate synthetic metadata-only protected branch and exact ruleset initialization (no main/tag mutations, no broad bypass); verify current rule inheritance and no CI/CD side effects before creation. No actual release approval.
2. Independent security/source review of inactive native bridge, exact owner environment and approval mechanism, actual immutable ref and signed identity, how same-run replay is excluded even after no-side-effect timeout, job token rights and account actor expectation. Actual authorized setup must be independently read back. If unsupported, HOLD; do not route around permission refusal.
3. Separately authorized one bounded hosted synthetic ledger test: exact synthetic grant and two competing children/expected head, actual one success/one conflict, signed commit and complete exact readback; uncertain result controls using inert transport only, no release/asset operations. Verify no unexpected trigger. A test branch must not become real release authority. No repeated attempts after denial.
4. Only after separate exact owner approval and successful gate, consider real existing mutable draft upload-only. No automated publish/tag creation, no retrospective immutable release mutation, no bypass of previous denial.

## Actual offline evidence
check.py uses independent finite oracle, explicit synthetic fake transport and actual disposable local Git with sanitized environment/no remote/no signing keys. All local temporary repositories automatically cleaned. Local update-ref exact old OID tests one successful concurrent update and one conflict, sibling non-ancestry, stale old rejected, new exact successor accepted. No GitHub GraphQL/REST API execution, no native branch creation. Source omission mutants checked on inert code only. Initial checker syntax errors were fixed before final proof. Run python -I -B check.py and python -I -B -O check.py in Windows and WSL.

## Integration boundary and real hosted test location
This subdirectory is separate inactive verification source. The existing seven
V3 files (including SQLite proof, both disabled workflow jobs and hard CLI
HOLD) remain byte-for-byte unchanged. The standalone script is not imported
by runtime code or invoked from CI/CD. No provider transport implementation.

A new disposable public repository might demonstrate the generic documented
GraphQL primitive and signing behavior of that repository's own workflow
token, but it would not prove authorization under Agent Ops repository ID,
current Actions settings, exact app/signer and inherited protection rules.
Do not create a new repository merely for this experiment. For actual target
repository acceptance, prefer one separately approved **synthetic dedicated
ref and exact synthetic environment** in the same public repository, distinct
from the eventual real ledger, main and all release/tag refs. It must contain
only synthetic ledger metadata, use that repository's native scoped
GITHUB_TOKEN, and never create or touch any release. Before owner-approved
creation, verify exact current rules and narrow intended protections, workflow
trigger conditions, available runner capacity and no CI/CD side effects.
The actual hosted test must be separately scoped and source-reviewed, not
activated by this PR.

At base 1e34e22c, the registered checks workflow pushed refs main/tag only;
release workflow tag push only; OSV main workflows main push only (npm
workflow also dispatch); Dashboard benchmark PR-only; contributor and
ScanCode workflows reusable only. Read from the exact existing source;
#232 is separate Draft and no claim about its future merge behavior.
Official [GITHUB_TOKEN trigger semantics](https://docs.github.com/en/actions/concepts/security/github_token)
further describe suppressed recursive push runs, but do not rely on that
suppression alone: audit current workflows, external integration triggers and
protection on the actual intended ref before any separately approved test.
A workflow_dispatch test ordinarily needs a reviewed registered workflow on
the default branch; no such active native ledger test exists. If the required
native signer, one-use job/environment approval, expected-head behavior or
protection cannot be achieved within existing authorized boundaries, keep
HOLD. No broad bypass, alternative token or real release test.

Exact standalone proof check.py SHA256
b6c36389e1f4045beeea0511a4afb19ca82448446fd6a32bc26b80b7fe3261f0.
Previously Windows Git 2.45.2.windows.1 and WSL Git 2.34.1 passed
normal/-O: 24 worlds, 6 admitted, FP/FN0; 33 inert controls, 11 source
omission mutants, actual local race 1 winner/1 conflict, stale expected old
refused and fresh exact successor accepted. No GitHub mutation or
authorization inferred. Run the exact same script under the integrated path:

    python -I -B verification/github-releases/upload-only-preview/native-ledger-feasibility/check.py
    python -I -B -O verification/github-releases/upload-only-preview/native-ledger-feasibility/check.py
