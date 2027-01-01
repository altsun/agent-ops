# GitHub Releases runbook (local implementation, for review)

## Current takeover status and activation boundary

The isolated release candidate integrates the exact census correction
onto GitHub Verified main f93706ff16f9ff17c75b8f52ac932454884c2ba9.
The two earlier frozen candidates remain preserved. The original uncommitted DeepSeek
worktree and historical evidence are preserved. The previous runbook below
is the handoff record; current correction, evidence and constraints are
in [verification](../verification/github-releases/README.md).

**Do not activate or tag.** The workflow condition additionally requires
`vars.AGENT_OPS_RELEASE_ENABLED == 'true'`, and an actual exact-value
shell gate before checkout refuses unset, false, case variants and
incorrect push/tag contexts. No repository variable was queried or changed.
Separate owner approval and verified live protections/provenance/CI/API
semantics are needed before enabling. CI evidence binds exact committed
reviewed checks workflow bytes (any future checks revision must be
re-reviewed). Publication verifies exact remote signed annotated tag object
identity, restrictive upload URL, complete observed pagination, valid
identity discriminators on every release/CI census row before filtering,
and stable release ID before prospective writes. Any observed race aborts;
do not confuse fresh reads with a conditional atomic API transaction.
Do not silently adopt a replacement draft, rewrite history, remove a tag,
or recreate an overwritten asset. A failed write may leave a partial
draft, never auto-delete. The live GitHub response/target_commitish echo,
actual tag-CI metadata, auth/protective configuration and read/write races
remain unknown, requiring separately authorized acceptance. No real
release or activation was performed.

## Historical handoff runbook

Status: **prepared patch for review**. No push, pull request, real tag, GitHub
Release, deployment, production access, secret or paid API was used. The
implementation base checked clean at
`6b3aadd0c2c99d7173fb1f7425945b78a44f36b4`; nothing was committed or published.
This runbook describes the intended operator flow and the remaining review and
authorization gates.

Base-branch note: the uncommitted patch sits on unrelated feature branch
`feat/codex-otlp-authoritative-source-20261227` at that base. Observed local
refs (no fetch performed) show `6b3aadd...` is already an ancestor of
`origin/main` `541a2d9d4a090a0fa4af7036d06978830b5f764d` via PR #151, while
local `main` is stale at `cf45125c85b0ed0639bea990ed99b67ebdc015d8`. Before any
commit or PR is authorized, carry this reviewed patch onto a fresh branch from
the then-current trusted main; do not commit it to the unrelated branch or
rewrite/force-push existing refs. No Git metadata was written by this patch
work.

## What the implementation does

- Adds `.github/workflows/release.yml` triggered only by `v*` tag pushes. It
  reuses the existing `checks` workflow (`.github/workflows/ci.yml`) as tag CI
  evidence and invokes the existing `verification/provenance/check.py` instead of
  reimplementing signature verification.
- Adds `scripts/fetch_ci_evidence.py` to wait with a bounded timeout for a
  completed successful `checks` run for the exact repository, tag-push event, tag
  name and full commit. Missing or pending runs are polled until the bounded
  timeout; failed, cancelled, malformed, branch-only or timed-out runs fail
  closed.
- Adds `scripts/release_package.py` to read committed blobs at the exact commit
  (never the working tree), enforce a fixed allowlist and required asset groups,
  bind exact version/commit/direct annotated-tag header, verify package member
  order/modes/manifest identity, and write a deterministic `.tar.gz` plus
  SHA-256 manifest and checksum sidecars.
- Adds `scripts/release_gate.py` to verify checkout identity, version/tag
  binding, CI evidence, provenance inputs and the existing provenance checker,
  build/verify the package, and emit a deterministic release plan. It never
  publishes or contacts GitHub.
- Adds `scripts/release_publication.py` for idempotent, non-destructive GitHub
  Release publication through the REST API using the built-in `GITHUB_TOKEN`.
  It discovers drafts and published releases through the bounded paginated
  `/releases` list endpoint (since GitHub's `/releases/tags/{tag}` endpoint is
  published-only), rejects ambiguous duplicate tag matches, validates the plan
  repository/schema before API access, rejects redirects and restricts upload
  URLs to the trusted GitHub/upload host.
- Adds `scripts/prepare_provenance_inputs.py` to decode trusted provenance inputs
  supplied out-of-band through repository variables.
- Adds offline formal verification, independent oracles, positive/negative
  controls, mutation controls and deterministic evidence under
  `verification/github-releases/`.

## Consumer fetch/verify (opt-in)

Issue #204 adds an explicit consumer command that fetches a pinned release
package and verifies it before extraction:

```powershell
uv run agentops catalog fetch --release v<next-version> --sha256 <64-hex> --output C:/Work/agent-ops-release
```

The example targets the first release produced with the current allowlist
(including `catalog/agents.yaml`); the immutable historical `v0.1.0` package
predates that allowlist and its real release artifact is not verified here.

The operator supplies the exact release tag and a trusted archive SHA-256 pin.
The command never resolves `latest` or follows a moving tag, talks only over
HTTPS to the trusted release host (the default is `github.com` for
`altsun/agent-ops`), rejects redirects that leave that host, bounds response
size and time, and sends no token, credential, proxy or telemetry. Verification
is fail closed and covers the archive pin, manifest schema version and bindings
(version/tag/commit/repository/tag object/CI/provenance), per-file
path/role/mode/size/SHA-256 and the documented allowlist, including rejection
of extra/missing members, absolute paths, traversal, links, duplicates and
unknown schema versions. The downloaded `.sha256` sidecar is not trusted or
needed; it only detects corruption and is not an independent signature. The
expected digest must come from the trusted consumer pin. Successful output is
materialized into a temporary directory, atomically renamed, and carries a
local `.agentops-release.json` verification record that `sync` requires and
re-verifies offline. The destination and release source root follow the
no-symlink/junction policy; on POSIX exact 0644/0755 modes are applied and read
back during materialization and re-verified by `sync`, while on Windows NTFS
mode bits are not representable and files must be writable with the
manifest/record mode kept as authoritative metadata (no asserted executable
bit). See [configuration](configuration.md#opt-in-verified-release-package-fetch)
for usage, pinning guidance and failure modes. Signature/timestamp verification
beyond the manifest's recorded provenance references and automatic updates
remain out of scope; `.agentops.yaml` cannot choose a URL or remote source and
the default git-checkout `sync` path is unchanged.

## Allowlisted package contents

The package is built from `git ls-tree` and `git cat-file` at the exact commit.
Guarded roots are checked in full: any tracked path there that is not allowlisted
fails the build rather than being silently omitted or included. Guarded roots are
`catalog/rules/`, `catalog/skills/`, `catalog/profiles/`,
`catalog/verification/` and `.githooks/`. Other tracked paths outside the table
(for example `.codex/config.toml`, pricing config entries and unrelated
schemas) are intentionally excluded rather than packaged.

| Role | Allowlisted source paths |
| --- | --- |
| `rules` | `catalog/rules/<category>/<name>.md` |
| `skills` | `catalog/skills/<name>/SKILL.md`, `agents/*.yaml`, `references/*.md` |
| `hooks` | `.codex/hooks.json`, `.githooks/pre-push` |
| `catalog` | `catalog/agents.yaml`, `catalog/profiles/*.yaml`, `catalog/verification/coderabbit/check_policy.py`, `config/defaults.yaml` |
| `manifest` | `schemas/project-manifest.v1.schema.json` |
| `license` | Exact root `LICENSE` (regular committed blob, mode 100644) |

Required paths (`LICENSE`, `.codex/hooks.json`, `.githooks/pre-push`,
`config/defaults.yaml`, `schemas/project-manifest.v1.schema.json`) and all five
other role groups must be present. The exact legal notice cannot be replaced
by an alias, omitted, duplicated, re-licensed or read from the working tree.
The archive and both manifest views must carry it exactly once, with role
`license`, mode 0644 and committed bytes/size/SHA-256. The package readback
rejects missing/duplicate notices and wrong metadata even when an archive
and both manifest hashes are re-sealed consistently. Current exact parent
projection yields 28 files: 8 rules, 10 skills, 2 hooks, 6 catalog files,
1 manifest contract and 1 license; no other paths expanded. `catalog/agents.yaml`
is included so a fetched release package can resolve the reviewer designation
registry that the default `core/verification` rule requires.

`agent-ops-<version>.tar.gz` contains `agent-ops-<version>/` with those files plus
`manifest.json`. Fixed mtimes (0), uid/gid (0), empty owner names, sorted member
order and fixed modes make repeated builds byte-identical. The sidecar
`agent-ops-<version>.manifest.json` adds the archive filename, size and SHA-256;
`agent-ops-<version>.tar.gz.sha256` is the standard checksum line.

The manifest records `schema_version`, package name, exact version (equal in
`pyproject.toml` and `package.json`), exact tag `v<version>`, annotated tag
object, full commit, repository, every file's role/path/mode/SHA-256/size, and
the accepted CI run plus provenance tag-object/source/evidence/record SHA-256
values. No absolute path or timestamp is recorded.

## Trusted inputs and release prerequisites

Before a tag push is authorized, the owner must provide independently trusted
material outside the candidate tree, following
[`verification/provenance/README.md`](../verification/provenance/README.md):

1. A clean trusted checkout at the exact reviewed commit with an approved SSH
   signing key, a signed commit and a signed annotated tag named `v<version>`.
   Version must match `pyproject.toml` and `package.json`.
2. An external OpenSSH `allowed_signers` file restricted to currently approved
   public keys (no private key is ever placed in the repository or workflow).
3. Formal verification evidence for that commit. Generate it with the offline
   verifier; the checked-in [`evidence.json`](../verification/github-releases/evidence.json)
   is deterministic and byte-compared by the test suite:

   ```powershell
   python -B verification/github-releases/check.py --evidence-out $env:TEMP\evidence.json
   ```

4. The exact source archive exported with the documented provenance exporter
   from the exact commit, and the authenticated provenance record matching
   repository, tag, commit, annotated tag object, source SHA-256 and evidence
   SHA-256. Authenticate the record bytes and timestamp separately as described
   in the provenance README; this implementation selects and contacts no
   timestamp service.
5. Repository variables (not secrets; public keys and record bytes only):
   - `RELEASE_ALLOWED_SIGNERS_B64`: base64 of the exact allowed-signers file.
   - `RELEASE_PROVENANCE_RECORD_B64`: base64 of the exact authenticated record
     bytes (including final newline if present in the authenticated bytes).

If either variable is missing, empty or invalid base64, the workflow stops before
the gate. If the workspace checkout is dirty, commits/tags do not bind, tag CI is
missing/failed, provenance comparison fails or any allowlisted package check
fails, the gate exits nonzero and nothing is published.

## Intended operator flow (not executed by this patch)

1. Review the patch and the formal evidence in
   [`verification/github-releases/README.md`](../verification/github-releases/README.md).
2. Create and sign the release commit/tag locally in an isolated trusted
   checkout; run the offline verifier and existing provenance checks; obtain the
   independently authenticated provenance record and allowed signers; set the two
   repository variables after review.
3. Only with explicit release authorization, push the signed tag. The tag push
   starts the existing `checks` workflow and the new `release` workflow.
4. Observe the release workflow: CI evidence wait, provenance input decode,
   offline formal evidence generation, source archive export, release gate,
   package verification, idempotent publication. Any failure leaves the release
   unpublished or in a resumable draft; do not bypass the gate.

The workflow's source archive export uses the exact documented environment
sanitization from the provenance README (no inherited `GIT_*`, system/global
config disabled, no lazy fetch, no replace objects, no prompts) so the archive
fed to the existing checker matches its independent `git archive` recomputation.

## Publication idempotency and failure handling

`release_publication.py` reads only the release plan produced by the verified
gate and verifies local asset names, sizes and SHA-256 before contacting the API.
It then applies this state machine using a bounded paginated release-list scan
that includes drafts. A missing release is `None`; more than one release for the
same tag is rejected. The adapter never calls a destructive or overwrite method:

| Existing remote state | Action | Writes |
| --- | --- | --- |
| No release for tag | Create draft, upload all expected assets, re-fetch and verify exact digests/metadata, publish draft, re-fetch and verify published exact | One release create, one upload per asset, one publish |
| Matching draft (some assets missing) | Upload only missing expected assets, re-fetch/verify exact state, publish draft, re-fetch/verify | Only uploads for missing assets plus publish |
| Matching draft (all assets present) | Re-fetch/verify, publish draft, re-fetch/verify | Publish only |
| Published exact match | No-op | None (zero non-GET requests; verified by control) |
| Any mismatch: duplicate tag releases, tag/target/name/body/prerelease, digest/size mismatch, extra asset, missing published asset | Reject with a specific reason | None; state must remain byte-identical |
| Local asset missing/tampered/wrong size/digest, missing token | Reject before any API request | None |
| Invalid plan schema/repository, HTTP redirect, or untrusted upload URL host | Reject before writes | None |

The publisher never deletes, replaces or clobbers an asset or release. A failed
mid-upload leaves a draft that a later run can resume only if every existing
asset matches exactly; a conflicting asset blocks for manual review. Existing
published releases are never mutated. The workflow concurrency group serializes
runs per repository/tag with `cancel-in-progress: false`.

## Workflow security controls

- Trigger: only `push` tags matching `v*`; job guard also requires repository
  `altsun/agent-ops`, event `push`, and a safe tag name.
- Least privilege: top-level `permissions: contents: read`; only the single
  release job grants `contents: write` (Release publication) and `actions: read`
  (tag-CI run lookup). No `write-all`, package, pull-request or OIDC permission.
- Pinned action: only
  `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1`, with
  `persist-credentials: false`, full history and tags fetched, checked out at the
  exact `github.sha`. No mutable tag or other unpinned action is used.
- No repository secrets: only the built-in `GITHUB_TOKEN` is passed in the
  environment of the CI-fetch and publication steps; the checkout does not
  persist it. Provenance public inputs use non-secret repository variables.
- No `git push`, force flag, release deletion, deployment, production endpoint or
  paid API call in the workflow or scripts.
- HTTP clients reject redirects, disable proxies, validate repository names and
  API URLs, and permit uploads only to loopback (offline controls) or the
  expected GitHub/upload host for the configured API URL.
- Concurrency is serialized per tag and the job is bounded to 35 minutes (CI
  wait bounded to 20 minutes, gate subprocesses have timeouts).

## Local verification evidence

Risk level **L3**. Executed locally on Python 3.12.0 / Windows against the patch
working tree on base `6b3aadd0c2c99d7173fb1f7425945b78a44f36b4`:

- `python -B verification/github-releases/check.py`: PASS, 177,147 gate states
  (1 accepted, 22 omitted-gate counterexamples), 2,049 publication states
  (create=1, resume=4, noop=1, reject=2,043), 14 positive and 106 negative
  controls, 18/18 targeted source mutants killed (15 workflow/gate/model plus 3
  regression mutants for tag bindings, upload-host validation and missing-CI
  polling), 0 surviving, oracle false positives/negatives 0/0. Loopback HTTP
  controls are 4 positive / 14 negative.
- `python -m pytest -q tests/test_github_releases.py`: PASS (1 passed; regenerates
  and byte-compares `verification/github-releases/evidence.json`, SHA-256
  `9992067673b6e131891add4acf3e8a8448e83c021c01c0547193d99393a6d2e9`, 4,174 bytes).
- Additional relevant local checks are recorded in
  [`docs/validation.md`](validation.md).

**NOT RUN / limits:** hosted GitHub Actions tag CI and the release workflow, the
actual GitHub release publication API, and any production/deployment check. The
existing Linux-only positive provenance fixture
`verification/provenance/test_offline.py` remains **NOT RUN** here: it needs
GNU `sha256sum`/`bash`; WSL is unavailable (`E_ACCESSDENIED`) and bundled Git
Bash/MSYS fails under this workspace sandbox with `BaseNamedObjects`
permission denied before the test runs. A native Windows signing probe was not
counted as provenance evidence because the production checker invokes Git's
`ssh-keygen` resolution. The gate positive control therefore uses a synthetic
checker in a disposable fixture repo; the production provenance checker is
exercised only in a negative unsigned-tag control until the Linux positive run
is completed. Formal models are bounded finite models plus synthetic/loopback
controls, not an unbounded proof or a production attestation.

## Exact acceptance checklist (not yet complete)

- [ ] Move the reviewed patch from the unrelated base branch onto a fresh branch
  from the then-current trusted main; preserve unrelated work and write no Git
  metadata/tags/refs without separate authorization.
- [ ] Re-run `python -B verification/github-releases/check.py --evidence-out
  $env:TEMP\evidence.json` and compare the output byte-for-byte with
  `verification/github-releases/evidence.json`.
- [ ] Run `python -B -m pytest -q tests/test_github_releases.py
  -p no:cacheprovider` and the relevant repository offline checks (Python
  non-e2e suite, project lint/type checks available offline, workflow YAML
  parse, existing shared-rule/node-types checks).
- [ ] On a trusted Linux environment with GNU `sha256sum`, `bash` and OpenSSH,
  run `python verification/provenance/test_offline.py` and a positive
  real-signed-tag run through `verification/provenance/check.py` and the gate;
  record exact commands/results. The Windows provenance-positive blocker above
  must be cleared or explicitly excepted by the owner before release.
- [ ] Complete an independent exact-HEAD L3 review by the designated reviewer
  (`gpt-6.2-astra`, not the patch author) covering the final commit SHA, base
  SHA, changed paths, callers, invariants, oracles, controls, mutants, evidence
  paths and limits; record the exact-HEAD APPROVE/BLOCK comment on the PR. This
  review has **not** been performed by this local work.
- [ ] Obtain owner authorization for any commit/push/PR/tag. Prepare and verify
  a signed release commit and signed annotated tag binding `v<version>`, an
  independently trusted allowed-signers file, formal evidence for that exact
  SHA, the exact source archive, and an independently authenticated provenance
  record plus timestamp receipt stored outside the repository. Verify the
  configured repository variables contain only those public inputs.
- [ ] Verify repository protections/audit state (signed commits, protected
  default branch and tags, force-push/deletion/bypass rights), retain an
  independent backup of refs/evidence, and test offline restoration before
  relying on them. Unknown/stale controls block release.
- [ ] Only after explicit approval, push the signed tag and observe the hosted
  `checks` tag CI and `release` workflow. Confirm live GitHub response semantics
  not provable offline: draft visibility via `/releases` list,
  `target_commitish` echo, draft/published asset `digest` metadata, upload URL
  and redirect behavior, exact body matching, and final asset bytes/digests.
- [ ] Keep manga work artifact-first: no rebuild/re-sign of `manga-static.tar`;
  keep its staged GitHub Releases workflow outside `.github/workflows` and
  disabled until separate owner approval. Do not use real manga data or
  secrets. This patch makes no manga changes.

## Safe rollback plan (not executed)

- **Uncommitted local patch:** before discarding anything, record hashes/copies
  of the modified `docs/validation.md` and the new `.github/workflows/release.yml`,
  `docs/github-releases.md`, `scripts/fetch_ci_evidence.py`,
  `scripts/prepare_provenance_inputs.py`, `scripts/release_gate.py`,
  `scripts/release_package.py`, `scripts/release_publication.py`,
  `tests/test_github_releases.py` and `verification/github-releases/` files.
  Roll back only those files (restore `docs/validation.md` to its reviewed
  base, remove only the listed new files) and confirm unrelated work remains
  untouched; never use destructive reset/clean commands against the shared
  worktree or rewrite Git metadata.
- **Before commit/push/activation:** there are no remote effects to undo; the
  workflow file is a new local file and has not been committed or activated by
  a tag. Preserve the patch/evidence copies and revert the listed files if the
  review rejects the patch.
- **After an authorized tag push but before publication:** any gate failure
  stops the workflow before publication. If a draft release was created and a
  later upload failed, do not delete/overwrite automatically: inspect the draft
  and either let an authorized rerun resume it idempotently or obtain explicit
  owner authorization for a separate manual cleanup. Do not delete, move or
  force-update tags/refs without explicit authorization and protection checks.
- **Wrong published release:** the adapter never overwrites or deletes it.
  Preserve logs/evidence/refs, hold further automation, and only with explicit
  owner authorization use a normal (non-forced) superseding signed tag/release
  or separately audited ordinary deletion; never rewrite published history.

## Review gates before any live use

- Independent exact-HEAD review at L3 (required by the shared verification rule;
  reviewer must not be the patch author).
- Verify the action pin, workflow permissions, trigger, provenance variable names
  and selected source archive command against repository policy.
- Verify the signed release commit/tag, trusted allowed signers, authenticated
  provenance record/timestamp evidence and review of the allowlisted package
  manifest; missing keys/records block attestation.
- Explicit owner authorization for tag push, GitHub Release publication and any
  later deployment or production action. This patch grants none.
