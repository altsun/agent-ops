# Public community contributor README reconciliation (L3, dormant)

This reusable workflow proposes a **signed draft PR**, never a direct base
update, force-push, merge, deployment or settings change. Merely merging this
central file does not schedule anything. The caller must explicitly adopt each
repository and pin this reusable workflow to its reviewed immutable commit.
No action checkout, external script download, PAT, GitHub App credential or
secret inheritance is used. The embedded script is the reviewed generator;
ordinary `ubuntu-latest` Python and GitHub API availability are runtime
assumptions, not pinned environment certifications.

## Scope and invariants

- Only explicitly listed owned active public repositories with exact stable
  repository/owner IDs and expected default branch. Manga Translator is scoped
  to `fork-main` and its fork-specific README.md/README.vi.md, never upstream
  `main` or README.en.md. Schedule/default-branch manual-dispatch only; trusted
  runner event/ref/SHA plus exact API repository metadata and fresh base ref.
  No fork PR event, `pull_request_target`, private repository or arbitrary path.
- Bounded two identical closed PR censuses (`created asc`, exact base and
  repository, actual REST link identity, <=20 pages x100); validate every
  next/prev/first/last relation's exact authority, path (including the exact
  numeric repository alias), query and canonical positive page number. Reject
  duplicate relations, impossible page position, missing previous witness
  after page 1, inconsistent reported last or a terminal/next contradiction.
  A nonempty short page with valid next is admissible; a full final page with
  no next Link is conservatively HOLD (even exactly 100/200 valid records).
  Reject duplicate PR IDs/numbers, ambiguous author, conflicting login-to-ID
  identity or a changing census. Incomplete observations never claim success. Public user accounts with an
  actual merged PR are eligible; owner immutable ID, GitHub Bot account type,
  `[bot]` suffix and unmerged PRs are excluded. Imported upstream commits are
  not local merged PRs. Account type User does not prove a human rather than
  human-like automation; deleted/unknown account or inconsistent identity HOLD.
- Historical manually written acknowledgement and descriptions stay byte-for-byte.
  An adoption PR must independently verify stable author IDs against the exact
  existing linked merged PR and current eligible author census; add a single
  reviewed historical marker outside the generated marker pair, e.g.
  `<!-- agent-ops:contributors:acknowledged-ids=123,456 -->` (ascending IDs,
  empty value if none). Existing prose is never interpreted to infer IDs.
  Add the two full-line markers separately, initially adjacent (empty):

  ```markdown
  <!-- agent-ops:contributors:start -->
  <!-- agent-ops:contributors:end -->
  ```

  Generate only not-yet-historically-acknowledged external contributors, one
  stable ID per line, sorted by lowercase login then ID, linked to the first
  (lowest numbered) actual merged PR. Hidden generated `contributor-id` keeps
  identity across rename; malformed, unknown or disappeared prior ID is HOLD,
  not erased. Historical acknowledged IDs must all be present in the complete
  current census. No empty-census write or redundant no-change PR. All files
  must be ordinary mode 100644 blobs from the same exact base tree, checked
  against Git blob SHA; both EN/VI must validate before proposing one atomic
  commit. Only the bytes between unique exact markers may change. All original
  manual notes, dynamic graphs, headers and unrelated text remain. Uniform LF
  or uniform CRLF is preserved; a mixed LF/CRLF or bare CR file is HOLD rather
  than treating a partial line as an opted-in marker.
- Fixed automation branch is a lock; existing branch or matching PR means HOLD,
  no overwrite, force, rename, deletion or retry after a potentially committed
  operation. Before writing, inspect bounded current open PRs and file scopes;
  overlapping README or unreadable metadata HOLD. Exact file count must match
  unique case-folded file paths; duplicated non-README names cannot satisfy
  the census. Rename/copy status must identify a valid distinct previous path;
  malformed/missing previous path and unexpected previous filename on other
  statuses are HOLD. Both current and former README paths are overlap checks.
  Re-read exact base before
  branch creation, before commit and before PR. GraphQL `createCommitOnBranch`
  uses expectedHeadOid, only approved README additions, no deletions. Read back
  exact one-parent commit, verified valid signature, exact changed paths and
  exact Git blob SHAs before opening a draft PR. Unverified/unsigned commit or
  race leaves the isolated branch on HOLD, never creates a PR. A failed/ambiguous
  branch/commit/PR response can leave durable remote state; report and inspect,
  do not retry or delete automatically. No atomic cross-ref/PR transaction is
  claimed; a base or contributor can change immediately after rechecks, and
  humans must still review exact HEAD/base and CI before normal merge. Normal
  user-approved merged branch cleanup permits subsequent updates. Deterministic
  GitHub Actions automation is not a named AI agent; no invented agent labels.

## Permission and rollout gate (not enabled)

Official GitHub [REST pull API](https://docs.github.com/en/rest/pulls/pulls),
[GraphQL createCommitOnBranch](https://docs.github.com/en/graphql/reference/commits#createcommitonbranch),
[Actions repository settings](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository),
and [GITHUB_TOKEN behavior](https://docs.github.com/en/actions/concepts/security/github_token)
were checked on 2026-12-30. The REST header pins `2022-11-28` (official
[version support](https://docs.github.com/en/rest/about-the-rest-api/api-versions)
through March 10, 2028). GraphQL signs commits if supported; the actual
readback must confirm verified valid, otherwise HOLD. A GitHub token-generated
pull request can leave ordinary `pull_request` CI in approval-required state;
write-access human approval is separately required. No unattended CI/merge or
credential workaround is promised. GitHub repository setting **Allow GitHub
Actions to create and approve pull requests** was observed false for all eight
below via the owner-authorized read-only workflow permissions endpoint. No
setting was changed. Enabling it is a consequential permission and requires
individual owner approval. Public hosted standard runner usage only; no
private repo rollout or paid service. A central `workflow_call` has no trigger
on its own; explicit caller pin/permission/marker adoption via ordinary PR is
separate. Central token permissions limited to `contents` and `pull-requests`
write because these are necessary for the opted-in writer. Preview mode has no
write calls but uses the same permission declaration; use the offline verifier
without credentials for read-only evaluation.

Proposed first pilot **Phi Calculator**, because this exact missing contributor
is a genuine positive case, no historic contributor prose is rewritten. After
independent canonical review and merge, seek separate approval for one ordinary
consumer adoption PR (add section and empty markers, immutable central SHA
caller), narrow repository writer permission, and one actual hosted test/CI
approval only. Before activation verify latest base, no overlapping PR and
actual no-cost scope. Proposed caller (replace `REVIEWED_CENTRAL_SHA` with a
40-character verified commit from the separately reviewed merge; example only):

```yaml
name: Refresh README contributors
on:
  schedule:
    - cron: '23 4 * * 1'
  workflow_dispatch:
permissions:
  contents: write
  pull-requests: write
jobs:
  propose:
    uses: altsun/agent-ops/.github/workflows/contributors-readme.yml@REVIEWED_CENTRAL_SHA
    with:
      write_pr: true
```

The initial central candidate has no consumer, trigger, permission mutation or
release workflow change. A caller exists only after a separately approved merge.
After pilot actual acceptance, review whether to expand one repository at a time.
No auto-CD, Vercel/Pages setting change, release/tag, manual scanner or force.

## Actual read-only public rollout preview (not a hosted run)

Public owner list 35 repositories matched public profile count, 2 archived.
Known maintained/fork-specific candidates inspected using the exact owner REST
closed PR census and selected README files only; archived/unmanaged upstream
fork branches and private records not inspected. Eight repositories contain
external merged author account IDs. A second read yielded complete page lengths
AO 100+84 (one additional owner merge), CV 41, ForkLens 31, MR 81, MT 100+9
(one additional owner merge), Relationships 100+38, Phi 20, Dependency 6.
Actual public next-link shape used exact numeric repository endpoint. Public
historical review matched the linked PR number and login to immutable ID.
Read-only receipt `public-rollout-preview.json` preserves exact pinned commit,
original/adopted/generated SHA-256, acknowledged public IDs and added lines.
Actual in-memory marker-only proposal on all 11 READMEs preserved every byte
of prior content; generated diff removed zero lines. Only these three repos
would receive additions after empty marker adoption:

| Repository | Branch | External authors | Expected first proposal |
|---|---|---:|---|
| Agent Ops | main | 1 | no-op |
| CV Studio | main | 4 | Yheo-Nr1 #32 in EN and VI |
| ForkLens | main | 3 | no-op |
| Manga Reader | main | 2 | no-op EN and VI |
| Manga Translator | fork-main | 3 | ziYou-cc #117 in fork EN and VI |
| Relationships | main | 3 | no-op |
| Phi Calculator | main | 1 | hamitarsln #24 |
| Dependency Updater | main | 1 | no-op (anushkasingh-commits #5 already recognized) |

The preview was run against historical V1 before independent review and is
retained unchanged as a dated public source observation, not V2 live proof,
hosted CI, current state, token permission, verified GraphQL signature or actual
writer. Corrected V2 preserves rendering but additionally validates pagination,
file census and uniform line endings; these must be checked again at the pilot.
Do not run live API collection in ordinary verification. To reproduce from
separately authorized exact pinned source bytes, compare the stored original
SHA-256, insert the three markers before the next same-level heading/at section
end (Phi has no section, append English Contributors section), preserving all
source bytes, and invoke the embedded `acknowledged`, `prior_generated`,
`render`, `update` functions with the reviewed merged-author ID map.

## Formal verification

Risk L3: permissioned Git branch/PR mutation, concurrent stale source and
contributor identity preservation. Specification: no write unless known
scope, complete/deduplicated contributor census, existing opted-in marker/tree,
changed bytes, explicit writer mode, branch absence and exact fresh base.
The only permissible write sequence is new owned branch -> one expected-head
commit -> verified exact readback -> draft PR. A failed readback or race never
opens the PR. The model's independent 8-bit truth table derives the expected
status and write count from literal necessary prerequisites; reachability is
witnessed by distinct no-op, preview, full proposal and refused states. Actual
embedded YAML script is compiled and exercised against a deterministic offline
REST/GraphQL transport fixture, not an alternative copied decision algorithm.

```sh
python -I -B verification/contributors-readme/check.py
python -I -B -O verification/contributors-readme/check.py
```

Historical V1 native and WSL normal/optimized evidence: 256 worlds, FP/FN 0,
6 source mutants, before independent Astra BLOCK on terminal Link contradictions
and duplicated non-README filenames/rename ambiguity. V2 corrects those actual
source findings and also rejects mixed line endings. Exact V2 native Windows
and WSL normal/optimized each: 256 worlds, FP/FN 0 for PR classification,
243 HOLD, 8 NO_CHANGE, 4 PREVIEW, 1 PR_CREATED; two worlds reached writes (one
signed, one signature HOLD). Prior 16 reason-specific fault/partial-write,
3 caller-, 3 marker-, 6 historical ID-, 3 prior ID- controls and positive
witnesses preserved. New 12 pagination negatives, 5 file/rename negatives,
1 mixed-line-ending negative, known short+next and non-README rename positives,
5 new actual source omission mutants (11 total). Native 0.283/0.268 s; WSL
0.471/0.393 s, all exit 0; native YAML parse passed. Final targeted ordinary
pytest wrapper passed 1 test in 6.41 s and verified both exact modes against
retained receipts; targeted test and embedded/proof F/E9 Ruff passed.
Initial synthetic reversed-marker
fixture accidentally recreated original valid bytes; corrected literal reversal
and reran rather than count a failed assertion as proof. Evidence file records
machine results; ordinary existing full suite/hosted writer/approval-required
CI/real signature acceptance NOT RUN. Synthetic model does not establish
external service correctness, complete future visibility, user humanity,
cryptographic security or a cross-ref atomic transaction. No production,
paid API, credential access, actual GitHub write, PR or hosted run occurred.

## V3 GraphQL schema correction and pre-write diagnostic

Historical Phi writer attempt 1, run [52687456377](https://github.com/altsun/phi-calculator/actions/runs/52687456377), returned the old generic `commit_unverified` reason after creating the fixed automation branch. The branch was observed at the unchanged base and no PR/commit mutation was confirmed. The provider response was deliberately suppressed; its actual error remains UNKNOWN. This correction does not retry the writer or delete the orphan.

The official [CommittableBranch input reference](https://docs.github.com/en/graphql/reference/git#committablebranch) documents `branchName`, `id` and `repositoryNameWithOwner`; the previous `refName` input is not in that field set. The [createCommitOnBranch prose](https://docs.github.com/en/graphql/reference/commits#createcommitonbranch) inconsistently mentions the old name. The authoritative [input type](https://docs.github.com/en/graphql/reference/commits#createcommitonbranchinput) and [Git inputs](https://docs.github.com/en/graphql/reference/git#fileaddition) specify the required field shapes. V3 sends the unqualified fixed `branchName` with unchanged `expectedHeadOid`, exact additions and signed readback. No fallback to an unsigned REST commit.

Before any branch creation, only in changed/explicit writer mode with fixed branch absent, one fixed GraphQL query (HTTP POST, no mutation) reads the exact repository numeric ID/name/default ref/oid and introspects the documented input field sets/types for CommittableBranch, CreateCommitOnBranchInput, FileChanges, FileAddition and CommitMessage. Unknown/partial/mismatched schema, refused introspection, stale ref or error all HOLD before writes. The schema fixture derives its literal field/type notation separately from the runtime schema representation. Introspection availability or correctness does not prove mutation authorization or signing capability. The [official public schema guide](https://docs.github.com/en/graphql/overview/public-schema) documents introspection.

GraphQL diagnostics now expose only fixed operation-phase and allowlisted observed type/code or HTTP categories, never arbitrary server message/path/content, token, README, payload or raw response. Unknown/mixed/malformed and partial-data errors HOLD, even when a commit OID is present. A failed/uncertain mutation can still leave a branch/commit and requires fresh authorized observation, not retry or automatic repair. Error tokens are indicative categories, not proof of root cause.

Rerun the same commands above. Native Windows normal/-O V3: 256 retained worlds FP/FN 0, 18 actual source mutation controls (7 new), 17 preflight zero-write negatives, 9 commit diagnostic prefix-two negatives, 4 actual inert HTTP wrapper negatives, 3 no-preflight controls, one literal named-branch positive; prior V2 controls remain. The old refName mutation is refused by the independent literal mock schema after branch+commit request attempts, without opening a PR. Exact partial/failure prefixes and the absence of a preflight read for preview/no-change/existing lock are verified. WSL attempted normal and optimized but the native session returned logon session unavailable before Python started; V3 WSL NOT RUN, retained V2 WSL receipts are historical. Full hosted CI, actual GraphQL introspection, token authority, GitHub signing and live writer acceptance NOT RUN. No remote write, settings changes, credentials or real writer retry.

Native targeted ordinary pytest wrapper: 1 passed (0.87 s); exact YAML parsing and existing Ruff E9/F checks on embedded source/verifier/test passed. Full unrelated regression suite not rerun.

## V4 separated GraphQL preflight (offline candidate, 2026-12-30)

Risk L3: all seven read-only observations must succeed, in order, before the
first existing branch-create call. V3 actual writer preflight returned
`preflight_error_unknown` and issued no writer requests; its specific cause
remains **UNKNOWN**. The separate Phi owner-approved read-only diagnostic
[run 52714803145](https://github.com/altsun/phi-calculator/actions/runs/52714803145),
attempt 1, job 163145639508, head
`de995ab54ddda5af98ea3cead489dd55ecdd65d9`, workflow blob
`e7f9c397f8d04740c08ae6209c648c5c8aa24c43`, reported all seven reads OK.
Its ordinary hosted run/job conclusion and exact workflow were re-read.
This is historical evidence under the diagnostic's contents-read token,
not a V4 actual writer receipt, proof of the combined-query root cause,
or evidence that an elevated writer would pass.

The V4 candidate isolates the successful diagnostic query shape: a root-only
query, literal repository query derived solely from the existing fixed
managed repository allowlist, then five individually named input type
queries. No aliases, caller-supplied query, variables, or generic
REST-media/API-version headers for these reads. Dedicated token client uses
Accept application/json, explicit central diagnostic User-Agent, no proxy,
no redirect, exactly HTTP 200 and JSON content type, one attempt, 15-second
socket timeout, 262,144-byte response limit, strict UTF-8 JSON and unique
keys. The existing hosted timeout remains an overall bound. Known exact
error type/code, bounded path class, stage and count (or UNKNOWN) are
sanitized; no raw provider text, response, arbitrary path, query variable or
token is logged. Partial data alongside any errors never passes. Stop at
first failure, unlike the independently scoped diagnostic which can continue
distinct schema probes. All five exact documented nested field identities
remain required. Scope includes repository stable ID, exact owner/name,
default branch (main or fork-main), Commit type and expected full SHA. See
[GraphQL queries](https://docs.github.com/en/graphql/guides/forming-calls-with-graphql),
[Git input reference](https://docs.github.com/en/graphql/reference/git), and
[Commit input reference](https://docs.github.com/en/graphql/reference/commits).
Provider schema/permission availability under the V4 caller is not verified.

The REST repository metadata, contributor census, marker/README scope,
existing branch/open PR safeguards, writer authorization/permissions,
commit operation with branchName + expectedHeadOid, signed exact readback
and draft PR remain unchanged. In particular, re-read exact current main
after all seven preflight observations and immediately before first branch
create, then retain existing later ref rechecks. A main change during the
schema reads produces HOLD with zero writes. Removing that post-preflight
guard permits an orphan branch attempt (one mock write) in the negative
witness; expectedHeadOid on the separate automation branch cannot replace
the main check. These checks do not establish atomic cross-ref CAS or
global writer exclusivity.

Existing V1–V3 evidence.json remains byte-identical historical evidence.
V4 `check.py` and `v4-evidence.json` are a new offline actual embedded
source proof, not a replay of V3 conclusions. Normal and optimized cloud
Linux Python 3.12.16:

- Previous 256-world writer decision model retained (243 HOLD, 8 NO_CHANGE,
  4 PREVIEW, 1 PR_CREATED, FP/FN 0; two modeled write worlds).
- 128 first-failure preflight worlds (127 stop at first absent/failed gate
  with zero writes, one complete exact seven-read prefix permits existing
  three mock writes; FP/FN 0). Ordinary replay adds zero writes and reads.
- 19 reason-specific preflight controls, 17 dedicated transport negatives,
  7 literal request positives, 8 managed-repository literal query checks,
  4 cross-scope refusals, 5 sanitized error controls, one mid-preflight
  main-drift refusal. Existing pagination, open-file, marker, byte
  preservation, commit diagnostic and generic HTTP wrapper cases retained.
- 26 actual source mutations detected across previous and new scope:
  removal of schema/reference/partial-error conditions, omitted root or
  reordered/missing stage trace, altered endpoint/size/redaction/scope,
  post-preflight ref-guard omission. Relevant mutants admit the intended
  invalid or disordered trace, expose the synthetic marker, or cause the
  otherwise refused orphan-branch mock attempt; this is not merely a crash.

Reproduce using the existing normal/optimized commands and the existing
pytest proof entrypoint. The cloud source-only environment lacked pytest, so
the actual test function was independently invoked in a temporary directory
and exited 0, comparing both subprocess receipts; this is not a pytest run.
Scope: synthetic bounded model and actual source
with inert transports; no live provider calls, credentials, Git mutations,
permission changes, dispatch, scanner, deploy or actual data. Native Windows,
full repository dependency suite and hosted CI are NOT RUN in this source-only
preview. A full exact local checkout must materialize and revalidate the
candidate before any normal push. Separate owner approval for the central
PR/ordinary free CI, merge gates, later consumer repin and any actual writer
authorization is mandatory; no automatic retry of the failed V3 writer.
