# Local GitHub Releases verification (L3)

## Codex P1 legal-notice correction (2026-12-30, L4, offline)

Review against signed PR #191 HEAD
`b9f9d296136d779b7cc5685f265b4ed563f74755` identified that the MIT
notice was excluded from its allowlisted substantial source package.
The exact committed root `LICENSE` is now one required regular blob
(mode 100644), assigned role `license`, with unchanged bytes in the
archive and both manifests. Independent direct Git read at the exact
parent: blob `638b3203e975cb552b6924954dccd11078060878`, 1,063 bytes,
SHA-256 `71b002e637e5e4cecc0cad3e2582217cf3f584135d1507b89dcb78e254531d28`.
The package readback requires exactly one LICENSE record with role and
mode, validates existing member uniqueness/hashes/order, rejects
self-consistent re-sealed no-license, duplicate-license or wrong
license metadata; the build never reads an uncommitted notice or a
substitute `LICENSE.txt`. This is a scope-preservation check, not a
legal or security assessment of all bundled content. No license text
or other allowlist path was changed.

Actual read-only projection at the exact parent: 27 files, 76,035 bytes,
8 rules/10 skills/2 hooks/5 catalog/1 manifest/1 license; only +1 file and
1,063 bytes relative to 26-file prior scope. Projection of collected
public paths/modes/hashes/sizes/roles excluding contents SHA-256
`a80bb308f9ea2696b0ed13181289e2baeb4ae7a2cf92c7db471901b6e2de405f`.
No actual release package/tag produced from the repository.

**Independent oracle:** literal eight-path fixture set, direct committed
Git notice bytes, independent SHA-256 and tar readback, exact role/0644,
dirty notice and alias isolation. Two positive / ten reason-specific
negative license controls: missing exact notice even with alias, empty,
executable Git mode; independently re-sealed omitted notice, duplicate
manifest notice, wrong role, manifest+archive wrong mode, archive-only
mode mismatch, same-size byte mismatch and duplicate archive member.
The re-seal oracle uses independent tarfile/JSON/hash generation, not the
production package serializer, and exercises actual package readback.
Five actual source mutants: remove allowlist (reject legitimate package);
remove required path (admit missing notice); omit source mode check
(admit executable notice); remove count guard (admit self-consistent
omitted/duplicate notice); omit metadata guard (admit wrong role/mode).
All killed by these specific counterexamples.

Actual full native Windows ordinary non-E2E pytest exit0: 838 passed,
21 skipped, 3 deselected, 72 subtests passed, one existing warning,
241.63s (wrapper 242.586s), durable log SHA-256
`540808172882b28a9416f1721010d8b4bbfedc4bbb7b825b1e3cf963e5e3ef03`.
Initial disconnected attempt had no terminal receipt and is UNVERIFIED,
not PASS; native process inventory showed no Python process before this
fresh rerun. First local harness command hit a generated string-literal
escaping syntax error; corrected and reran successfully. Native
Windows normal/-O (optimized 50.521s) and WSL Ubuntu22.04 Python3.15.3
normal/-O (14.772/13.081s) exit0, byte-identical deterministic
`evidence.json` SHA-256
`e7a9e816156bfecaf545112dad5bd8c905ec8f63b8bdf4c257dc386dd3e07ccf`.
Totals 23 positive, 188 negative, 32/32 mutants killed, 0 survivors;
unchanged 177,147 + 2,049 bounded model worlds, FP/FN 0/0.
Native Ruff src/tests, changed release F,E9 and mypy25 source files PASS.

Actual WSL signed synthetic gate normal/-O exit0 (1.046/1.033s), ephemeral
fixture keys, eight exact paths including sha256-bound LICENSE and
committed bytes in archive, three assets and independent GNU digest,
same-input deterministic package, signed negative controls and unchanged
Bash preflight proof. New versioned exact stdout receipts
[`license-signed-linux-normal.json`](license-signed-linux-normal.json)
SHA-256 `ae3bf275ecac46a93e364c3dad22477bd2bac1ca1604c660da1cb15996749781`
and [`license-signed-linux-optimized.json`](license-signed-linux-optimized.json)
SHA-256 `f19e74ec33b8e1c23737aa056e9eb08f15aab5c67ced7c2055895237494a0210`.
The prior signed receipts below are immutable historical evidence.
Exact locked Node suite and full ordinary Linux suite remain NOT RUN
(existing missing dependencies, no install). No actual hosted tag,
release, activation, publication, production or remote mutation in this
correction; independent exact revision approval and live acceptance
remain HOLD.

## Historical pre-license current-base integrated correction (2026-12-30, L4, offline)

Exact GitHub Verified main `f93706ff16f9ff17c75b8f52ac932454884c2ba9`
(tree `a025e8c966cc565c7e51a738c3feac6fe4ed3451`) was fetched normally
into a new isolated checkout. Its only delta from the previous frozen
base is `package.json` and `package-lock.json` (AJV 8.21.0). The exact
frozen census correction applied without conflict, all implementation and
harness bytes unchanged. Prior independent-review block and historical
receipts below are preserved. No change to the existing CI, lockfile or
runtime files is included in this release candidate.

Full native Windows Python regression on the exact integrated candidate,
`python -B -m pytest -q -m "not e2e" -p no:cacheprovider`: exit0,
838 passed, 21 skipped, 3 deselected, 72 subtests passed, one existing
PytestRemovedIn10Warning, 265.13s (wrapper 265.904s); the existing test
regenerates and compares exact release formal evidence. Local durable log
SHA-256 `0b36064027b2ae93d58bf92cc1cffc8592b0630e99c166d16ec0bcdec181c667`.
Native -O verifier exit0 (46.680s), WSL Ubuntu-22.04 Python3.15.3
normal/-O exit0 (11.609/10.979s), exact deterministic evidence SHA-256
`6718bdbf3382ec5784c60d11103333d688fb9af419a6f8627c31f6bcd431b78c`.
21 positive, 178 negative, 27/27 actual mutants, 0 survivors, unchanged
177,147 + 2,049 bounded states FP/FN 0/0.

Same current-base WSL signed synthetic proof reran in normal/-O (exit0,
1.352/1.049s), with ephemeral-key fixture commit/tag respectively
`38fa0ebdf6d23a0f7226e9eae3b9fa303af3a9e8` /
`cdaf654fa658926adf025bbc1030de52fdfdec8d` and
`2e02e54f28a8c821e4771c65a8ae9279b326b56c` /
`6edc52bfa12f15edb70211b8de3db33e8e9a67d9`. Each produced seven
fixture paths, three assets, deterministic same-input pack, two
reason-specific signed rejection controls, and Bash preflight 1 positive /
7 negative / 1 omitted-gate mutant. The script prints JSON to stdout;
the unused wrapper evidence-output argument did not create a new file.
Earlier versioned signed receipts below remain original byte records.

Native Ruff src/tests and new release F,E9, mypy 25 source files, static
node-types and shared-rule proofs exit0. Current lockfile Node suite
NOT RUN: existing local AJV is 8.20.0, exact 8.21.0 tarball was not observed
in a read-only `npm cache ls ajv@8.21.0` (packument only), no package
installation. Full ordinary Linux suite also NOT RUN due existing missing
dependencies. No hosted CI/tag workflow, actual API release, user
credentials, paid call, protected-state change or publication performed.
Actual independent exact revision review and live owner acceptance remain
separate HOLD.

## Independent-review census correction (2026-12-30, offline, L4)

The initial staged tree `b5415fecfaba7ed41c57a4a0841d20b581bfb5fa`
was blocked on two P2 discriminator defects. Its exact frozen patch and
receipt are preserved privately. This separate correction on the same
pre-integration base rejects malformed rows across complete paginated
censuses *before* classifying a row as unrelated:

- Release discovery requires each row's strictly typed positive unique ID,
  nonempty valid tag/ref discriminator and exact boolean draft status.
  A malformed row cannot authorize absent/create classification. Literal
  unrelated valid release including a non-v tag remains non-blocking.
- CI discovery requires a valid nonempty name, syntactically recognized
  workflow path (and valid ref if supplied), valid head branch, exact
  queried push event and commit, repository and head-repository names
  and strict positive numeric IDs (bound to the known public Agent Ops
  ID 1450053763), and strictly positive immutable run ID/attempt. Duplicate
  run/attempt across all rows is rejected. A genuinely unrelated complete
  workflow/branch may be ignored; unknown/malformed rows cannot hide a
  later pending/failed matching run. This is a conservative metadata
  boundary, not proof of server snapshot isolation or API completeness.

Actual loopback executor/submission oracle: fixed old green run 4242 and
newer pending 4243 with a missing discriminator, and a hidden exact
existing release with an incomplete census row. 2 positive and 36
reason-specific negative census controls pass, no writes on rejected
publication, no CI evidence accepted on incomplete identity. Loaded
source omissions reproduce both false-positive witnesses: one attempts
a duplicate draft creation (mock 422), the other accepts the old green
run with a missing newer path. The independent bounded gate/publication
oracles remain 177,147 + 2,049 states, FP/FN 0/0; totals 21 positive,
178 negative, 27/27 source/workflow mutants killed, zero survivors.
Current deterministic `evidence.json` SHA-256
`6718bdbf3382ec5784c60d11103333d688fb9af419a6f8627c31f6bcd431b78c`.
Windows Python 3.12 native normal and -O exit0 (-O 44.521s);
WSL Ubuntu-22.04 Python3.15.3 normal/-O exit0 (11.057/9.637s),
all receipt bytes equal.

The initial exact 838-test native regression and signed Linux proof below
are historical first-candidate receipts; this correction does not alter
the package, workflow, provenance or gate implementation. Full regression
on the final integration base remains required; no live API, network
release, tag, push, activation, production or hosted workflow occurred.

## Historical first takeover verification on base 7e09dc4 (2026-12-30, offline)

The isolated implementation was based on exact trusted main
`7e09dc4bd365c5458d2f67d030ce18ddcf50ebda`, not the old unrelated feature
branch. Original 12 handoff file hashes were stable across copy; the original
checkout/branch and unrelated work were not reset, stashed, committed or
deleted. The original deterministic evidence is preserved as
`handoff.evidence.json` (SHA-256
`9992067673b6e131891add4acf3e8a8448e83c021c01c0547193d99393a6d2e9`).
The prior handoff report below is historical, not current verification.

**Risk L3**, supply-chain release integrity. The workflow is dormant unless
the separately approved repository variable `AGENT_OPS_RELEASE_ENABLED`
equals true; the actual first Bash step requires an exact lowercase true
before checkout, followed by exact repository, event and tag-ref validation.
No variable was read or changed, no real tag or release was created or
published, no push/PR/CI dispatch/deployment occurred.

### Corrections and formal boundary

- CI evidence only accepts exact repository and head-repository identity,
  exact push event, tag name, commit, workflow name/path and successful
  attempt. Path may be bare, or include the exact short/full tag suffix;
  branch suffixes and unrelated refs are rejected. The gate binds
  the committed checks workflow bytes to SHA-256
  `1161528b252654d4755e9ae1cdc477eff0ffaff10ecd9df51b575ca360d5ccf3`
  (push branches exactly main, tags all). A v-tag is therefore not a
  branch trigger under that reviewed workflow. A new workflow byte revision
  requires re-review rather than silent acceptance. The current exact
  production provenance checker bytes must equal the committed checker;
  execute with isolated Python, explicit no-bytecode and inherited
  optimized-mode guard. No actual hosted run metadata was observed.
- API destinations restricted to official HTTPS GitHub API with exact
  expected upload host/repository/release-ID path, or loopback synthetic
  token fixture only. HTTP redirects rejected; no arbitrary host/token
  transfer. Accept only exact three release assets with local byte/size
  digest checks, regular local files, complete remote uploaded-state
  digest and size. The release plan binds the exact annotated tag object.
- Read the exact remote annotated tag ref before every prospective
  write (and after publication), checking object type and SHA, and
  re-read exact draft identity, metadata, and asset set before each
  upload and before publish. Changed tag, draft identity, metadata or
  conflicting asset stops further writes. No deletion, overwrite or
  clobber. If creation or a prior upload already occurred, failing an
  observed race is not a rollback or a claim of zero earlier writes.
  GitHub writes are not implemented as an atomic conditional transaction;
  no CAS behavior is asserted. A concurrent mutation between an observed
  read and the next write remains unverified. Existing workflow
  concurrency controls only this workflow. Before live activation,
  owner must verify tag/ref/signature/protection and publication
  authorities, independent provenance and timestamp, and absence of
  conflicting writers; actual hosted acceptance is separate.
- CI run and release list pagination uses observed Link continuation,
  strict same origin/endpoint/query and consecutive page binding. A
  documented numeric repository URL is accepted only for the exact public
  repository ID 1450053763. Never follow the returned URL; the client
  constructs the known approved endpoint. Reject malformed/duplicate
  relations, loop, scope drift, empty nonterminal, repeated release/run ID,
  inconsistent CI totals and incomplete bounded list; only terminal
  absence of next is considered complete under the documented response
  contract. No inference from short page length. Requires actual GitHub
  permissions/visibility and API behavior to be verified before use.

Official API contracts reviewed (not live calls):
[workflow runs](https://docs.github.com/en/rest/actions/workflow-runs),
[Git references](https://docs.github.com/en/rest/git/refs#get-a-reference),
[releases](https://docs.github.com/en/rest/releases/releases),
[assets](https://docs.github.com/en/rest/releases/assets),
[pagination](https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api).
GitHub's documented target_commitish can be ignored when a tag exists;
the strict exact echo requirement may HOLD in hosted acceptance, and is
not relaxed by guessing. API examples describe tag refs and asset digests,
not proof of this account's actual response or a publication CAS contract.

### Current exact synthetic evidence

`evidence.json` SHA-256
`e19752d28a77c2f42e7f26a410d6417d2a43c32855ce852e4446886e4ff37ab5`.
Actual standard-library harness retains the independent 177,147 ternary
gate states and 2,049 publication worlds (same one accepted gate and
1 create/4 resume/1 noop/2,043 reject), 19 positive, 142 negative,
25/25 actual-source/workflow mutants, no survivors, bounded oracle
FP/FN 0/0; 3 positive/18 negative actual pagination controls and
Link-omission mutant in addition to the old 18 mutants. Original models
do not include arbitrary HTTP timing, Git internals, OS or API behavior.
The new read/identity/activation guards have reason-specific actual
synthetic controls rather than a claim of unbounded proof.

Native Windows 3.12 normal and optimized (optimized 37.859s, byte-identical) and Ubuntu-22.04 WSL Python 3.15.3 normal and
optimized passed; WSL regenerated byte-identical evidence (9.071/7.516s).
The separate actual signed Linux fixture in `check-signed.py` uses only
two ephemeral temporary ed25519 keys, a newly signed synthetic commit
and annotated tag, actual committed existing production provenance
checker in expected-record mode, independently derived GNU SHA-256 and
literal allowlisted seven-file oracle. Both normal and optimized
receipts `signed-linux-normal.json` and
`signed-linux-optimized.json` pass: three assets, deterministic
same-input rerun, wrong signer and altered archive rejected, no live
API. Actual extracted first Bash preflight accepted one valid context,
refused seven unset/false/case/repo/event/branch/ref contexts and
omitted exact opt-in mutation admitted unset. No signing key retained
or original signer used. Prior existing `verification/provenance/test_offline.py`
also passed on Linux (6,561+32+3 model states, actual signed fixture,
18 expected rejections including archive isolation). First attempts
failed for missing process PATH python alias and quoting, corrected only
process-local existing venv PATH. No system config/permissions altered.

Read-only current main allowlist (not a real release package): version
0.1.0, 26 committed files, 74,972 bytes, 8 rules/10 skills/2 hooks/
5 catalog/1 manifest, manifest projection SHA-256
`90921f2cc84a9ba3782babd7329c8b93680de341a41f9756857afabe06486679`.
New repository-size rule included. No raw public repository content
exported as an actual release. Determinism means same exact inputs and
environment in fixture, not all possible zlib or Git versions.

Run from checkout root (trusted local environment only):

    python -I -B verification/github-releases/check.py --evidence-out /tmp/evidence.json
    python -I -B -O verification/github-releases/check.py
    python -I -B verification/github-releases/check-signed.py
    python -I -B -O verification/github-releases/check-signed.py

The latter two require Linux GNU tools/OpenSSH. Native full
regression receipt and source/patch exact identity are recorded in
`docs/validation.md`. Full ordinary Linux suite NOT RUN because the
existing offline WSL venv lacks jsonschema, psycopg, fastapi, mypy,
ruff; no dependencies installed. UI evidence NOT APPLICABLE. Actual
hosted CI/tag release workflow, live publication, actual runtime permissions,
trusted timestamp/protection state and independent exact-HEAD review are
NOT RUN / HOLD pending explicit approval. No operational release PASS.

## Historical handoff report

Risk: **L3** (supply-chain release integrity, fail-closed gate, idempotent
publication). Scope is the local release workflow, allowlisted deterministic
package builder, CI-evidence fetcher, gate, idempotent publisher and their offline
verification. This patch creates no real tag, release, deployment, push or PR and
uses no GitHub API, production data, credential or paid service.

The uncommitted patch is on unrelated feature branch
`feat/codex-otlp-authoritative-source-20261227` at base
`6b3aadd0c2c99d7173fb1f7425945b78a44f36b4`; observed local refs (no fetch) show
that base is already an ancestor of `origin/main`
`541a2d9d4a090a0fa4af7036d06978830b5f764d` via PR #151 while local `main` is
stale. Carry it onto a fresh branch from current trusted main before any
authorized commit/PR; no Git metadata was written here.

## Intended behavior and invariants

A release is accepted and published only when all of these hold:

1. The repository is exactly `altsun/agent-ops`, dispatch is a `push` of a `v*`
   tag, checkout HEAD is the exact full commit and the working tree is clean.
2. `pyproject.toml` and `package.json` versions are identical and exact; the
   annotated tag is exactly `v<version>` and resolves to that commit.
3. Tag CI evidence is present as a completed `success` run of workflow `checks`
   (`.github/workflows/ci.yml`), event `push`, exact tag name and exact commit.
   Missing or pending runs are polled with bounded waiting; failed, cancelled,
   malformed, branch-only, stale or timed-out runs fail closed.
4. Provenance inputs are present; the expected record binds repository, tag,
   commit, annotated tag object, source-archive SHA-256 and evidence SHA-256; and
   the existing `verification/provenance/check.py` accepts the exact candidate
   bytes in `--expected` mode (reusing the existing checker, not a copy).
5. The package contains only allowlisted committed blobs from the exact commit:
   rules, skills, hooks, catalog assets and manifest contract. Guarded roots
   reject unallowlisted tracked files; required paths and role groups are
   mandatory. The tag object must directly bind the exact tag name and commit;
   member order, manifest mode and manifest identity are verified. Working-tree
   edits never enter the package.
6. Package, manifest and checksum files carry matching SHA-256 values, exact
   version/commit/tag/annotated-tag-object/repository and CI/provenance evidence.
7. Publication is idempotent and non-destructive: absent -> draft + upload +
   verify + publish; matching partial draft -> upload only missing assets +
   verify + publish; exact published release -> no-op; any extra, mismatched,
   missing-published, metadata-different or unprovable remote state -> reject with
   zero write requests. Draft discovery uses a bounded paginated `/releases`
   list scan (GitHub's `/releases/tags/{tag}` is published-only); duplicate
   releases for one tag, invalid plan schema/repository, redirects and untrusted
   upload hosts reject before writes. No delete, overwrite or clobber operation
   exists.

## Bounded formal models and independent oracles

`check.py` uses explicit failure checks (`require`, no assertions), so it remains
active under `python -O`.

### Release-gate decision model

Specification: 11 independent mandatory observations
(`repository_exact`, `checkout_exact`, `version_exact`, `tag_exact`,
`ci_present`, `ci_identity`, `ci_success`, `provenance_present`,
`provenance_binding`, `provenance_verified`, `package_verified`). Each is
three-valued (`True`, `False`, `None`/unknown). Acceptance requires every
observation to be exactly `True`.

Oracle derivation: an independent mandatory-witness table in `check.py` derives
acceptance by exact dictionary equality against the all-`True` witness map; it
does not call the production decision helper. The verifier also checks that the
production witness list equals the independent table. Exhaustive enumeration:
`3^11 = 177,147` states. Result: 1 accepted state (the all-`True` witness), 22
single-omitted-gate counterexamples (`False` and unknown for each of 11 gates),
oracle false positives = 0, oracle false negatives = 0.

Non-vacuity: all-`True` is an explicit reachable accepting witness; every gate
removed alone admits both a false and an unknown counterexample. This models the
decision rule only, not arbitrary Python/YAML/OS behavior.

### Publication state-machine model

Specification: expected release metadata (tag, commit, name, body), two expected
assets (missing, matching, mismatched or missing-digest) and extra-asset presence
over absent, draft and published releases; 2,049 states total. The production
planner is compared with a separately written set/digest oracle. Accepted
transitions must leave a published release with exactly matching assets; a
second publication must be `noop` with no state change; rejected transitions must
not mutate state; accepted plans may upload only missing expected assets (never
overwrite).

Oracle derivation: the oracle recomputes expected action and upload set from
independent set differences and digest checks rather than calling the production
planner. Results: classes create=1, resume=4, noop=1, reject=2,043; oracle false
positives = 0, false negatives = 0; every rejection state is non-mutating and
every accepted transition is idempotent under a second application. Reachable
witnesses cover create, partial-draft resume, published no-op and every rejection
class (tag/target/name/body/prerelease mismatch, extra asset, mismatch/missing
digest, published missing asset).

Limits: finite abstract state; it does not model all GitHub API races or server
behavior. The loopback HTTP controls exercise the actual client/executor and a
separate server implementation, including explicit no-write assertions on
rejects and reruns.

## Controls and mutation results

Executed locally with Python 3.12.0 on Windows; exact output:

```text
PASS digest known answer: SHA-256('abc') matches published vector
PASS workflow policy: pinned actions, least privilege, no secrets/push; 7/7 mutants killed
PASS gate model: 177147 ternary states, 1 accepted, oracle FP=0 FN=0, 4/4 mutants killed
PASS publication model: 2049 states, classes create=1 resume=4 noop=1 reject=2043, oracle FP=0 FN=0, 4/4 mutants killed
PASS controls: 14 positive, 106 negative, 18/18 source mutants killed, 0 surviving, oracle FP=0 FN=0
```

- **Positive controls:** known SHA-256 vector; actual workflow policy; package
  build/verification/determinism/dirty-worktree isolation; exact CI evidence
  selection and fetch success including a delayed-run sequence; provenance input
  materialization; gate end-to-end with synthetic checker; create, draft resume,
  idempotent rerun and published no-op over loopback HTTP with a server that
  models published-only tag lookup by returning 404 for drafts.
- **Negative controls (106):** missing/wrong repo, stale HEAD, dirty checkout,
  missing/invalid/failed/pending/mismatched CI evidence, missing/tampered/
  mismatched provenance inputs, unallowlisted/missing package paths and groups,
  lightweight/deleted/mismatched tags, mismatched/nested tag headers, malformed
  commit/repository/versions, tampered manifest identity,
  tampered package archive/manifest/checksum, invalid provenance encoding, local
  asset digest mismatch, missing token, extra/mismatched/missing remote assets,
  body mismatch, duplicate tag release, invalid upload host, cross-host
  redirect rejection, invalid plan schema/repository, invalid API URLs, fetch
  redirect rejection, and actual unsigned synthetic tag rejection by the
  production provenance checker. Each rejection is checked for the intended
  reason code; loopback HTTP sub-controls are 4 positive / 14 negative.
- **Source mutations (15/15 model/workflow mutants + 3/3 regression mutants =
  18/18 killed, 0 surviving):**
  - workflow policy (7): write-all permissions, mutable checkout tag, removed
    `actions: read`, persisted checkout credentials, repository secret reference,
    broad tag trigger, removed gate step.
  - gate (4): accept unknown, always accept, skip last gate, skip CI success;
    oracle false positives 2047/177146/2/2, false negatives 0.
  - publication (4): ignore unexpected asset (FP 5), ignore asset mismatch
    (FP 20), allow upload to published release (FP 3), draft treated as no-op
    (4 mismatches/4 transition violations).
  - regression (3): package direct tag-header binding, publisher upload-host
    allowlist, and CI missing-run polling retry are each disabled in a loaded
    source mutant and rejected by their respective controls.
- **False positive / false negative reporting:** oracle FP/FN are 0 for both
  models across all enumerated states. Negative controls pass only when the
  verifier rejects the known-invalid case for the intended code; mutation FP/FN
  above are the mutant's mismatches against the independent oracle, not verifier
  crashes.

Deterministic formal evidence is recorded in
[`handoff.evidence.json`](handoff.evidence.json) (`SHA-256
9992067673b6e131891add4acf3e8a8448e83c021c01c0547193d99393a6d2e9`, 4,174 bytes).
`tests/test_github_releases.py` regenerates and byte-compares it.

Reproduce offline:

```powershell
python -B verification/github-releases/check.py
python -B verification/github-releases/check.py --evidence-out evidence.json
python -m pytest -q tests/test_github_releases.py
```

## Shared assumptions, gaps and NOT RUN

- The models share Python, Git object/blob reading, JSON and SHA-256 primitives
  with the implementation; the known-answer vector validates the digest primitive
  independently. Oracles do not copy decision logic, but they share the written
  specification and allowlist.
- The loopback mock server is synthetic and not proof of GitHub API behavior,
  rate limits, upload semantics or hosted workflow context.
- The existing positive signed-SSH provenance integration
  `verification/provenance/test_offline.py` (Linux/GNU `sha256sum` + `bash`) was
  **NOT RUN** in this local Windows environment: WSL is unavailable
  (`E_ACCESSDENIED`) and bundled Git Bash/MSYS fails under the workspace sandbox
  with `BaseNamedObjects` permission denied before the test runs. A native
  System32 `ssh-keygen` signing probe was not counted because the production
  checker invokes Git's `ssh-keygen` resolution. Our local controls run the
  production provenance checker in a negative unsigned-tag control, and the
  gate orchestration positive control uses a synthetic checker committed only
  in a disposable fixture repo. Clearing this positive-provenance blocker on a
  trusted Linux environment is an explicit acceptance item.
- Hosted `checks` tag CI and the release workflow were **NOT RUN**; no
  tag/release/push was created. Live GitHub response semantics
  (draft-list pagination, `target_commitish` echo, draft/published asset
  `digest`, upload redirect/host, body exactness) remain explicit acceptance
  items. Manga remains untouched, artifact-first, with its staged workflow
  outside `.github/workflows` and disabled until separate approval.
