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
  not exist. Failures exit nonzero with a specific reason and leave no output.
- The verified directory carries `.agentops-release.json` (archive/manifest
  digests, version, tag, commit, tag object, repository, CI/provenance
  references, per-file list). `sync` requires that record, re-verifies all
  extracted files and `manifest.json` against it, rejects extra/missing files
  and symlinks/junctions, uses the recorded commit, and accepts `catalog.ref`
  only when it equals that commit or the exact tag. The git-checkout path is
  unchanged and takes no network access.

## Independent oracle

`check.py` builds a literal synthetic package (11 allowlisted files including
`catalog/agents.yaml`, a manifest and a deterministic tar.gz) directly from the
documented release format in `docs/github-releases.md`, using only Python
`hashlib`, `tarfile`, `gzip` and `json`. It does not call production package
builders. `oracle_valid()` independently re-derives the expected allowlist,
required paths/groups, digests, archive membership/order/metadata and manifest
bindings and returns its own validity verdict. For every package-level control
the oracle verdict is compared with the production verdict (32 compared,
FP=0, FN=0). For the accepted package, production output bytes and recorded
digests are also compared directly with the oracle's raw fixture bytes and
independently computed SHA-256 values.

Shared assumptions / common error sources: both implementations follow the same
documented format and use the same Python stdlib `tarfile`/`gzip`; a specification
error would affect both. Determinism is scoped to this fixture, not an unbounded
proof of Git or GitHub behavior.

## Controls

- 3 positive controls: verified fetch + extracted byte/digest equality; offline
  `sync` resolving the verified directory with recorded commit/tag; same-origin
  redirect followed to the asset.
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

## Targeted mutants

Mutant source copies are made in a temporary directory from
`src/agentops/catalog_release.py` via exact single-site replacements; no
repository file is modified. A mutant is killed when the matching negative
control (which checks the specific rejection reason) no longer sees the
intended production rejection, either because the invalid package is accepted
or because the rejection reason changes. The layered checks mean several
mutants fall through to a different safeguard rather than being accepted; the
reason-specific controls still detect them (defense in depth).

| Mutant | Production reason | Mutant observation |
| --- | --- | --- |
| `hash-pin-binding` | `archive_sha256_mismatch` | `manifest_archive_pin_mismatch` |
| `version-binding` | `manifest_version_mismatch` | `manifest_inner_mismatch` |
| `tag-binding` | `manifest_tag_mismatch` | `manifest_inner_mismatch` |
| `commit-binding` | `manifest_commit_invalid` | `archive_inner_manifest_size_mismatch` |
| `allowlist-binding` | `allowlist_violation:evil.txt` | `archive_missing_member:agent-ops-0.1.0/evil.txt` |
| `path-safety-binding` | `unsafe_member_path:agent-ops-0.1.0/../evil` | `archive_extra_member:agent-ops-0.1.0/../evil` |

Result: 6/6 killed, 0 surviving.

## Reproduce

```powershell
uv run python -B verification/catalog-fetch/check.py --evidence-out verification/catalog-fetch/evidence.json
uv run python -m pytest -q tests/test_catalog_fetch_verification.py tests/test_catalog_release.py
```

Expected stdout lines: `PASS controls: 3 positive, 48 negative`,
`PASS oracle: 32 compared, FP=0 FN=0`,
`PASS mutants: 6/6 killed, 0 surviving`. The pytest suite byte-compares
[`evidence.json`](evidence.json) with a fresh deterministic run.

## NOT RUN / limits

- No live GitHub host, release asset CDN redirect, tag, API, token or
  production data was used; the default `https://github.com` path and its
  `objects.githubusercontent.com` / `release-assets.githubusercontent.com`
  redirect hosts are only covered by host-policy reasoning, not a live request.
- Signature/timestamp verification beyond the manifest's recorded CI/provenance
  references is out of scope; the local verification record is a trusted local
  record like the lock/snapshot, not a signature.
- Filesystem mode/executable-bit fidelity on Windows is not asserted; the
  archive/manifest modes are verified in the archive, and the write attempt is
  best effort.
- `sync` cannot re-hash the original archive after fetch (only the extracted
  files, inner manifest and record fields); record tampering is detected only
  insofar as it disagrees with extracted content/manifest structure. This is the
  same local-trust boundary as `.agentops.lock.json` and snapshots.
- No unbounded proof; finite bounded synthetic controls only.
