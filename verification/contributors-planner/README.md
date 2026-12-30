# Contributor README read-only planner — offline prototype (L3)

## Decision and limitations

Separate the observation/planning role from any write-capable contributor PR
publisher. The current V4 reusable workflow is not a least-privilege planner:
it grants contents and pull-requests write access at workflow scope even when
its input disables PR creation. Do not call it in dry-run mode as a substitute
for a separately permissioned reader. Preserve that existing workflow and all
one-time pilot receipts; this change installs no workflow or schedule.

The new script accepts an explicitly synthetic JSON GET observation transcript
from stdin, not a live API payload. It compiles only explicitly allowlisted
pure definitions/constants from the exact reviewed V4 embedded source (raw
SHA-256 a36d264a58cfb8f33610bed376a641c63ffcecb1789e3692036e12f7f6b16799,
Git blob 86653ca430f0d792d247169bb8cb61863900aadd). Source hash checked
before parsing; unknown or changed source HOLD. No writer/client/reconcile,
GraphQL, network, credential, subprocess, user repository checkout, or
secret is included in this planner. The actual stdin entry point runs only
that disconnected synthetic replay.

## Future scheduler design (NOT INSTALLED or authorized here)

Use a separate per-repository reusable workflow with permissions only
`contents: read` and `pull-requests: read`; all unspecified permissions none.
An owner-reviewed caller pins the exact immutable central revision and all
external action revisions, runs only on the actual public owned default branch
with authenticated repository ID/owner/ref/SHA; no fork PRs, pull_request_target,
secrets inheritance, arbitrary repository inputs, PAT, app key, global
allow-create/approve-PR setting, or write-capable job. No production/paid API.
Start with manual observation after separate permission, then consider a
weekly staggered schedule with one concurrent run per repo, explicit owner
budget, bounded timeout, and no automatic rerun; never activate from this PR.
Schedule may be delayed or skipped, so freshness is observed rather than
assumed. A per-repository caller's read token must access only that repository;
central cross-repo authenticated transport and actual token permission
enforcement are intentionally NOT RUN. Future real reader transport separate
review: fixed same-origin HTTPS GET only, explicit status and exact identity,
bounded body/timeout, deny redirects/foreign pagination and retry ambiguity,
no raw API responses, credential logging, or persistent data collection.
Use the existing V4 bounded pagination and author/marker functions, not a
writer or mutable remote import. Return fixed digest/count summary; no
artifact upload, infinite log history, author telemetry, raw author identity,
README text or diff log. Normal GitHub log-retention policy is external.
Only synthetic verifier receives literal candidate bytes for exact comparison.
A nonzero or unavailable receipt is HOLD, not a clean security result.

A later writer is not part of this design. If the owner explicitly chooses
one, consider a new narrowly selected-repository GitHub App, separate
registration/installation/settings/credential consent and short-lived token.
Read-only planner should not hold its private key, signing credential, write
token or permission. App issuance, identity, permissions and GitHub event
behavior require independent evidence; Contents/Pull requests write is not
create-only authority and cannot enforce a ref/operation-only scope by itself.
No bypass actor, no branch protection weakening or auto merge. Writer must
independently repeat exact base, stable author/closed PR census, existing
markers, complete competing open scopes and branch absence at time of action,
render fresh identical candidate blob digests, then use separately authorized
ordinary creation; expected-head checks, verified signature, readback, no
retry on ambiguity. No authority transferred by plan receipt, no hard CAS
across GitHub API operations, no approval of unsupported workflow run. Existing
owner-approved same-repo one ordinary free pending CI rule is a separate gate;
no creation/approval setting changes. Normal reviewer/CI/merge/cleanup
remains required. Never claim a no-change or proposal receipt means a PR was
created.

Official sources reviewed 2026-12-30:
- [GitHub Actions workflow permissions](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#permissions)
- [GitHub Actions schedule event](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
- [GitHub App installation access tokens](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app)
- [REST pull requests](https://docs.github.com/en/rest/pulls/pulls)

## Dormant candidate scope (not adopted)

Four public owner repositories, stable IDs and current default main branch
observed; quick open-PR path metadata showed no README overlaps:
- ForkLens 1513733717, main fac055f2c4bb67682c15f6e088ad24f2d6e756b7, one open PR.
- Manga Reader 1390065465, main a4edfb8984e37d56b32fb0dc814dac851291c1db, one open PR; both README.md and README.vi.md.
- Relationships 1234370048, main da05df55be09b4e6ca0c3d971b632c784a30bfb2, three open PRs.
- Dependency Updater 1385635242, main 05f7f0bdc614514b548f8f27340d51ec53c5e87a, zero open PRs.

This is a preliminary metadata-only scope check, not the complete competing
rename/file census required before a real writer. Historical acknowledgments
previously verified by the owner workstream must remain untouched; no new
real contributor census here. Do not repeat Phi Calculator/CV Studio/Manga
Translator pilots or modify Agent Ops, whose #156 overlaps README. Candidate
script allowlist only these four and excludes other repos. Any future adoption
requires separate exact base, marker, complete census, owner authority,
ordinary CI, review and privacy checks. Existing V4 writer remains unchanged.

## Formalizable bounded invariants and tests

- All observations are consumed in exact ordered GET-only route scope; missing,
  extra, malformed, foreign-link, unverified-full-terminal observations HOLD.
  A non-GET method/body cannot consume a transcript observation.
- Two complete closed PR censuses must have exactly equal stable records; no
  absent identities or selected arbitrary authors. Respect historic IDs and
  smallest actual merged PR number; exclude owner, bot, and unmerged rows.
- All required README blobs must be ordinary mode 100644 and exactly match
  same base tree. Literal generated output and bytes outside markers preserved
  with uniform LF or CRLF. Check exact base before/after render and again
  following complete competing open PR scope and branch absence when changed.
- A proposal is non-authoritative; no-change is non-authoritative. Summary
  receipt binds normalized census digest, base, exact old/new SHA-1 Git blobs
  and SHA-256 bytes, ordered files, and exact generator blob, never author names
  or actual README text. The actual literal intended marker diff remains in
  independent synthetic known-answer comparisons.

Independent oracle: literal expected synthetic Alice/Bob lines and preserved
prefix/suffix are authored separately; product of four repos, current marker
state, historical acknowledgment, line ending, and page count (64 worlds)
compares actual planner output. No real author IDs fetched. Actual CLI and
negative controls include incomplete/duplicate census, author unknown,
pagination, base drift, branch/overlap and rename, source digest, non-GET and
unexpected observation count. Seven actual source mutations demonstrate
non-vacuity, including omitted base/census/branch/extra/read-only gates.
Bounded checks do not establish live API transport, provider ordering,
signature, any future scheduler or cross-repo token capability. The selected
V4 pure logic may share existing assumptions; this oracle uses literal
expected bytes, not V4 output. No new dependency or provider call.

```text
python -B verification/contributors-planner/check.py
python -O -B verification/contributors-planner/check.py
```

Native Windows Python 3.12.0 and existing WSL Python 3.10.12, normal and
optimized, all four runs exit 0, identical results: 64 worlds FP/FN 0,
41 negative controls, seven actual source mutants killed/zero survivors,
one positive and one negative actual CLI execution per run. See evidence.json.
No hosted CI, real provider read, schedule, application installation,
permission changes, or writer executed. This is offline preparation only.


## Current-base integration receipt

Reapplied the exact offline candidate on signed main 79aa5beb6588a4d45da170fc4c8fc94d9f3923ed after #198.
The previous base 2651b5e5a634947c759a4534d78b4f9a7813f5cb differed only by the four independent
Grok compatibility additions. Exact V4 workflow pin unchanged. Planner and
checker bytes unchanged; native Windows and WSL normal/optimized checks
reran four times with identical exit-0 64-world/27-negative/5-mutant results.
Previous candidate evidence retained, current-base evidence recorded separately.
No remote mutation or activation.


## V2 independent-review correction

Previous current-base tree 8f2c872c038ec549cf38ae0bf51429781e49b8b8 retained.
The initial planner's open list/detail validation insufficiently checked only
number/state/file count; stable PR identity could change, and Python numeric
equality admitted a floating PR number. V2 requires exact positive integer
PR database ID and number, exact head repo ID/ref/SHA, base repo ID/ref/SHA
matching the current base, and open state, with distinct database IDs and
numbers. The competing PR detail must match the complete list identity before
file pages and again after all pages, with an unchanged strictly integer
changed_files count. Missing/changed fields and float/bool numeric aliases HOLD.
The read count remains hard bounded, so incomplete or excessively large
competing scope holds rather than claiming an eligible proposal. This does not
prove cross-PR atomicity or deny all future changes to a live GitHub surface.

Actual independent defect witnesses modeled: conflicting PR999 list/detail
stable IDs, foreign head/base/ref/repo, float number, commit SHA drift, missing
identity, post-file identity/count drift, missing final detail observation.
Unrelated exact stable open PR remains a positive control. Two additional
actual source omitted-identity-check mutants killed. Native Windows 3.12.0 and
WSL Python 3.10.12 normal/optimized all four exit 0 with identical 64 worlds,
FP/FN 0, 41 negatives, seven killed mutants, zero survivors; exact CLI controls
remain. The historical V1 current-base rerun (27 negatives/five mutants) above
is not substituted for this corrected proof. No actual provider calls or writes.

## V2 final current-base integration receipt

Reapplied the exact V2 candidate tree b75ec16a3a985826d7959bcd4cd4d593748ff9c0
from base 79aa5beb6588a4d45da170fc4c8fc94d9f3923ed on signed main
7fb965c7f614732eb986d2c99002981cbe9601b6 following #189. The base delta
is uv.lock only (python-dotenv 1.2.4 to 1.2.5); the planner/checker blobs
and V4 pinned source remain byte-identical. Repeated existing verifier on
Windows Python 3.12.0 and WSL Python 3.10.12, normal and optimized runs,
all four exit 0 with identical receipt: 64 worlds FP/FN 0, 41 negative
controls, seven actual source mutants killed, zero survivors, actual CLI
positive/negative. No hosted CI or actual provider/activation claimed.
