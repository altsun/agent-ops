# Catalog release fetch verification (L3, offline)

Scope: issue #204 opt-in `agentops catalog fetch` plus offline `sync` support
for an extracted, verified release directory. Risk is **L3** (supply-chain /
trust path): the command accepts operator-supplied pins, downloads untrusted
bytes over HTTP(S), verifies an archive/manifest binding and materializes files
that a later offline `sync` consumes.

## Invariants checked

- Only an exact pinned `v<semver>` release tag is accepted; `latest`, bare
  versions, branches and URLs are rejected. The archive SHA-256 must equal the
  caller's trusted `--sha256` pin, not a downloaded sidecar.
- Downloads use HTTPS on the trusted release host (default `github.com` for
  `altsun/agent-ops`); loopback HTTP is allowed only with the explicit
  `--allow-loopback-http` test flag. Redirects that leave the trusted host,
  missing locations, redirect loops, non-200 statuses, oversized responses and
  read timeouts fail closed. No token, credential, proxy environment or
  telemetry is used.
- The manifest `schema_version` is supported (1); package, `version` == tag
  version, exact tag, full commit, repository, annotated tag object and
  CI/provenance references are bound; manifest archive filename/hash/size match
  the downloaded archive.
- File entries must match the documented allowlist path/role, be sorted,
  unique, safe relative paths with valid mode/size/SHA-256; required paths,
  role groups and exactly one 0644 `LICENSE` are required.
- Archive members must be regular files only, exactly the manifest files plus
  `manifest.json`, safe under the package root, duplicate-free and in the
  documented order, with deterministic metadata (mtime/uid/gid 0, empty names).
  Per-member mode/size/SHA-256 must match; the inner `manifest.json` must equal
  the canonical manifest data bound to the archive.
- Verification completes before materialization. Output is written to a
  temporary directory beside `--output` and atomically renamed; `--output` must
  not exist. The destination path itself (including a dangling link) and its
  parent directory must not be a symlink or junction
  (`output_symlink_not_allowed`, `output_parent_symlink_not_allowed`). Failures
  exit nonzero with a specific reason and leave no output.
- Materialization mode contract: on POSIX each extracted file is chmod-ed to its
  recorded `0644`/`0755` mode, permission bits are read back on the temporary
  files, and `sync` re-verifies the same exact bits
  (`materialize_mode_failed:<path>`, `materialize_mode_mismatch:<path>`,
  `release_mode_mismatch:<path>`). On Windows/NTFS POSIX mode bits are not
  representable: `os.chmod` only toggles the read-only attribute, so files must
  be writable and the manifest/record mode remains authoritative metadata
  without an asserted executable bit.
- The verified directory carries `.agentops-release.json` (archive/manifest
  digests, version, tag, commit, tag object, repository, CI/provenance
  references, per-file list). `sync` requires that record, re-verifies all
  extracted files and `manifest.json` against it, rejects extra/missing files
  and symlinks/junctions, uses the recorded commit, and accepts `catalog.ref`
  only when it equals that commit or the exact tag. The release source root
  itself must not be a symlink or junction
  (`release_source_symlink_not_allowed`). A normal Git checkout or worktree
  (a source with `.git`) keeps the existing Git resolution path even when an
  incidental `manifest.json` or `.agentops-release.json` exists at its root; a
  non-Git directory with `manifest.json` but no record fails with
  `release_record_missing`. The git-checkout path takes no network access.

## Independent oracle

`check.py` builds a literal synthetic package (11 allowlisted files including
`catalog/agents.yaml`, a manifest and a deterministic tar.gz) directly from the
documented release format in `docs/github-releases.md`, using only Python
`hashlib`, `tarfile`, `gzip` and `json`. It does not call production package
builders. `oracle_valid()` independently re-derives the expected allowlist,
required paths/groups, digests, archive membership/order/metadata and manifest
bindings and returns its own validity verdict. For every package-level control
the oracle verdict is compared with the production verdict (33 compared,
FP=0, FN=0). For the accepted package, production output bytes and recorded
digests are also compared directly with the oracle's raw fixture bytes and
independently computed SHA-256 values.

Shared assumptions / common error sources: both implementations follow the same
documented format and use the same Python stdlib `tarfile`/`gzip`; a specification
error would affect both. Determinism is scoped to this fixture, not an unbounded
proof of Git or GitHub behavior.

## Controls

- 5 positive controls: verified fetch plus extracted byte/digest and
  platform-mode equality; offline `sync` resolving the verified directory with
  recorded commit/tag; same-origin redirect followed to the asset; historical
  v0.1.0-format package fetch; historical-format offline `sync`.
- 48 negative controls: invalid arguments/tag/pin/repository/timeout/base URL,
  pre-existing output, HTTP 404/500, redirect without location/off-host/loop,
  declared and streamed response size bounds, read timeout, blocked output
  parent, invalid manifest JSON/fields/schema/version/tag/commit/repository/
  archive pin/size/evidence/provenance, allowlist violation, traversal and
  duplicate manifest paths, missing LICENSE, invalid modes/license mode,
  archive missing/extra/duplicate/symlink/traversal/absolute/order/mode/size/
  hash/inner-manifest/inner-manifest-size/non-deterministic-metadata variants,
  pin mismatch, and sync rejection of tampered extracted content.

Loopback servers bind `127.0.0.1` on an ephemeral port; all traffic is loopback
and nothing contacts GitHub or any external host. The off-host redirect target
is another loopback address (`127.0.0.9`) and is rejected before any request is
made to it.

## Historical v0.1.0-format compatibility

The immutable `v0.1.0` producer allowlist had no `catalog/agents.yaml` entry and
its historical verification rule has no generated Reviewer designations
section. A synthetic package built offline from that exact allowlist shape
(without `catalog/agents.yaml`) is fetched and then resolved by offline
`sync`; both are accepted. This is a **format-level receipt only**: no actual
released `v0.1.0` archive/manifest bytes were downloaded or used, and the real
immutable artifact's compatibility remains NOT RUN. The current consumer
requires the next release produced with the current allowlist for a verified
release; see `docs/configuration.md`.

## Mutation evidence (two separate families)

Mutant source copies are made in a temporary directory from
`src/agentops/catalog_release.py`; no repository file is modified. Evidence
schema 2 separates genuine behavioral mutations from rejection-reason
diagnostics.

### Acceptance-invariant mutants (verdict flips)

Each mutant changes production so a known-invalid package is **accepted** or a
known-valid package is **rejected**. A case is killed only when the verdict
actually flips and the opposite control still keeps its baseline outcome
(specificity). Result: **8/8 killed, 0 surviving**.

| Mutant | Direction | Baseline | Mutant | Specificity |
| --- | --- | --- | --- | --- |
| `pin-binding-removed` | accepts-invalid | `archive_sha256_mismatch` | accepted | valid-still-accepted |
| `tag-binding-removed` | accepts-invalid | `manifest_tag_mismatch` | accepted | valid-still-accepted |
| `commit-format-binding-removed` | accepts-invalid | `manifest_commit_invalid` | accepted | valid-still-accepted |
| `allowlist-binding-removed` | accepts-invalid | `allowlist_violation:evil.txt` | accepted | valid-still-accepted |
| `archive-mode-binding-removed` | accepts-invalid | `archive_member_mode_mismatch:LICENSE` | accepted | valid-still-accepted |
| `path-safety-and-allowlist-removed` | accepts-invalid | `unsafe_path:../evil` | accepted | valid-still-accepted |
| `archive-and-materialize-hash-binding-removed` | accepts-invalid | `archive_member_hash_mismatch:catalog/rules/core/coding.md` | accepted | valid-still-accepted |
| `overstrict-version-check` | rejects-valid | accepted | `manifest_version_mismatch` | invalid-still-rejected |

Some acceptance flips require removing two layers (for example the explicit
pin check and the manifest pin check, or archive-member hash and materialization
readback). Single-layer removals that still refuse are recorded below as
diagnostics, not as kills.

### Diagnostic single-guard removals (not kills)

These mutants still reject the invalid package because another layer holds;
they record whether the rejection reason changed. Result: **6/6 still rejected,
6 reason changed**.

| Mutant | Baseline | Mutant |
| --- | --- | --- |
| `hash-pin-diagnostic` | `archive_sha256_mismatch` | `manifest_archive_pin_mismatch` |
| `version-diagnostic` | `manifest_version_mismatch` | `manifest_inner_mismatch` |
| `tag-diagnostic` | `manifest_tag_mismatch` | `manifest_inner_mismatch` |
| `commit-diagnostic` | `manifest_commit_invalid` | `archive_inner_manifest_size_mismatch` |
| `allowlist-diagnostic` | `allowlist_violation:evil.txt` | `archive_missing_member:agent-ops-0.1.0/evil.txt` |
| `path-safety-diagnostic` | `unsafe_member_path:agent-ops-0.1.0/../evil` | `archive_extra_member:agent-ops-0.1.0/../evil` |

## Reproduce

```powershell
uv run python -B verification/catalog-fetch/check.py --evidence-out verification/catalog-fetch/evidence.json
uv run python -m pytest -q tests/test_catalog_fetch_verification.py tests/test_catalog_release.py
```

Expected stdout lines: `PASS controls: 5 positive, 48 negative`,
`PASS oracle: 33 compared, FP=0 FN=0`, and
`PASS mutants: acceptance 8/8 killed, 0 surviving; diagnostic 6 still rejected, 6 reason changed`.
The pytest suite byte-compares [`evidence.json`](evidence.json) with a fresh
deterministic run. Platform-specific mode/link controls (POSIX exact mode bits
and symlinks; Windows writable-only mode, junction rejection) live in
`tests/test_catalog_release.py` and run on the respective CI platform.

## NOT RUN / limits

- No live GitHub host, release asset CDN redirect, tag, API, token or
  production data was used; the default `https://github.com` path and its
  `objects.githubusercontent.com` / `release-assets.githubusercontent.com`
  redirect hosts are only covered by host-policy reasoning, not a live request.
- Signature/timestamp verification beyond the manifest's recorded CI/provenance
  references is out of scope; the local verification record is a trusted local
  record like the lock/snapshot, not a signature.
- Windows NTFS has no POSIX mode bits: executable 0755 fidelity is verified in
  the archive/manifest/record and is not asserted on disk; Windows filesystem
  checks cover the writable attribute and read-only rejection. POSIX mode
  checks are in `tests/test_catalog_release.py` and run on the Linux CI
  platform; this authoring session ran on Windows and the POSIX-only readback
  test was skipped there.
- The actual immutable `v0.1.0` release artifact was not downloaded or
  verified; only the synthetic historical-format receipt above was run.
- `sync` cannot re-hash the original archive after fetch (only the extracted
  files, inner manifest and record fields); record tampering is detected only
  insofar as it disagrees with extracted content/manifest structure. This is the
  same local-trust boundary as `.agentops.lock.json` and snapshots.
- No unbounded proof; finite bounded synthetic controls only.
