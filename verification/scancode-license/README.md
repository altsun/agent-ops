# Manual local ScanCode.io license and SBOM receipts

> **28 Dec 2026 follow-up scope:** the owner explicitly authorized a narrowly bounded automatic ScanCode-only exception for five eligible public personal repositories on their default branch. See [hosted scope and receipt verification](../scancode-hosted/README.md). The local runner, guards, default-preview contract, and original #168 verification below remain unchanged and historical. The new reusable workflow is not a direct trigger or blanket scan authorization; excluded/private/fork/PR repositories and other scanners remain outside this exception. No uploaded raw reports, deployment, or mandatory merge check is authorized.

**L3 scoped verification; manual only.** This is a local license-evidence and CycloneDX receipt runner for one exactly identified, separately authorized personal source commit. It is not a vulnerability scan, security/legal pass, automatic scanner, scheduled workflow, hosted service, or dependency-completeness attestation. OSV remains separate; no CodeRabbit/Snyk/OSV workflow is changed.

## Source and image identity

Reviewed Agent Ops base `28ce57b54b022b04572abd018be936395418f13a` (tree `5485a5c634f21a5e781a00ec632e147e1e9abc1a`); shared verification rule blob `342cb5bcf6cf8a1dd880ba7d22f8315dfdc7f65a`. Existing unrelated open PRs were #151 and #156. This adds a new runner, verifier, documentation and a test using the existing offline ordinary pytest job only. No new workflow or scanner trigger, no production enablement.

Upstream [ScanCode.io v38.6.2](https://github.com/aboutcode-org/scancode.io/releases/tag/v38.6.2), architecture [quickstart](https://scancodeio.readthedocs.io/en/latest/quickstart.html), [output files](https://scancodeio.readthedocs.io/en/latest/output-files.html). The previously authorized 28 Dec 2026 local synthetic pilot verified the official GHCR image provenance using `gh attestation verify oci://ghcr.io/aboutcode-org/scancode.io@sha256:dd342bf85034c1c273ab3796de7504121ac4e6ab050059b13ef38433ab1ed024 --repo aboutcode-org/scancode.io --format json` (exit 0, signed tagged workflow `publish-docker-image.yml@refs/tags/v38.6.2`, upstream source `d388aac674c05f44ddc96b4c70c40b5e15fc0f730`). Pinned index `sha256:dd342bf85034c1c273ab3796de7504121ac4e6ab050059b13ef38433ab1ed024`, platform linux/amd64 manifest `sha256:3713bfe86a7f0ca6c6d4d26475b30c4abe259e08cc3ea607a485126e1a6210a3`, local pinned image config ID `sha256:543f82a6970dcf42dc054df5048fe4234f107e14285b3f797e680bedbc10f27a`. Read-only local image inspection on WSL confirmed digest, config, linux/amd64 and the non-root image user `app`. Image identity is checked locally before any execution; the prior attestation is a dated receipt, not re-fetched or re-verified online by the runner. No automatic pull.

## Manual contract and commands

Default preview validates the complete tracked commit without executing Docker or writing output. Use an existing local checkout of an **owned and separately authorized** `altsun/<repo>`, exact 40-hex commit ID and an explicit repository declaration. No branch name, arbitrary external URL, fetch, clone, checkout, untracked/working-tree bytes, Git archive filtering, or recursive repository sweep. The local origin URL must exactly match that declaration, but local metadata is not remote ownership/authentication; the operator must confirm the ownership and authorization. The Git object format is SHA-1; the runner independently hashes the raw commit, recursively traverses and hashes the raw tree objects, and verifies every tracked regular blob's Git object identity and SHA-256. Missing objects HOLD; Git transport and lazy fetch are disabled. Paths/modes/blob IDs/sizes/SHA-256s create a canonical sorted source manifest, separately SHA-256 bound.

```sh
# Preview only, after authorization for local source access.
python -I -B scripts/report-scancode-license.py --repository altsun/REPO \
  --checkout /absolute/local/checkout --sha EXACT_40_HEX_COMMIT

# Separate genuinely authorized on-device Linux/WSL scan, only if needed later:
# no such real-repository scan is authorized or executed by this PR.
python -I -B scripts/report-scancode-license.py --repository altsun/REPO \
  --checkout /absolute/local/checkout --sha EXACT_40_HEX_COMMIT \
  --execute-local --confirm-sha EXACT_40_HEX_COMMIT --output-dir /absolute/new/private-local-dir
```

The source must be an exact whole-tree snapshot. Symlinks, gitlinks/submodules, case collisions, unsafe/reserved/ambiguous paths, known archive paths/magic, secret-looking paths (including .env, SSH keys and credential folders), empty trees, or limits (2,000 files/trees, depth 16, 8 MiB/file, 64 MiB total) HOLD the whole run; they are not silently filtered. The path policy is intentionally conservative; it cannot prove a harmless-looking file contains no secrets or every archive encoding is detected. Use only reviewed source with permission; do not include confidential versus public content merely because it has a permitted filename. Trusted local Python, Git, Docker binary and Unix daemon are assumptions. No network authorization is gained by a local origin label.

Only explicit execution requires Linux and the local Unix socket, cached exact pinned image + config, private ephemeral snapshot with full byte manifest, and a new private local destination outside checkout. The runner uses isolated container flags (`--pull never`, linux/amd64, `--network none`, no capabilities, no-new-privileges, 3 GiB / 2 CPUs / 256 PIDs, readonly single source bind, no credentials/host socket or ports). Two bounded processes produce JSON and CycloneDX independently, each 180 s timeout and 48 MiB file limit; cleanup is scoped to its own unique container on failure. Input hashes must remain unchanged after both. Docker daemon and container image are trusted local components, not a hardened multi-tenant sandbox guarantee.

Strict report validation requires exact version and successful full scan_codebase run, no header messages, exact path/size/SHA-256 coverage of tracked files and permissible file statuses, no archive/error/unknown filesystem entry, unique, conservatively structured versioned package purls with matching declared manifest paths, and CycloneDX 1.6 component/purl/name/version/license identity and dependency-reference integrity. The purl structural subset requires a type, nonempty name/path segments, a version bound to the exact declared version, well-formed percent escapes and unambiguous ASCII decoded path/version; qualifiers/subpaths and unsupported encodings HOLD rather than guess. Exact raw purl equality across reports is not ecosystem-specific semantic validation or canonicalization. The receipt labels this `purl_structure_scope=conservative_versioned_subset`. A missing leaf `dependsOn` means only no declared outgoing edges; no inference about completeness. Unknown or blank scanner license expressions, license alerts, absent package evidence or absent SBOM license yield `REVIEW_REQUIRED`, nonzero exit 2; a nonempty reported expression without the unknown/noassertion/license-ref/none markers is only an opaque scanner observation. The receipt explicitly labels `license_expression_classification=opaque_marker_heuristic` and `spdx_syntax_verified=false`; it does not parse or validate SPDX expression syntax, catalog membership, obligations, or legal acceptance. Unexpected missing/partial/malformed/conflicting evidence yields `HOLD` (2), no complete receipt. `SCOPED_RECEIPT_VALIDATED` (0) is only the specified structural/identity receipt property. Unknown third-party packages or incomplete discovery cannot be ruled out.

After validation, raw local license.json and cyclonedx.json, source-manifest.json, and sanitized receipt.json (published last by rename; failures may leave partial files without a completed receipt) are written only in the new private directory. Raw reports may contain source-identifying data, package metadata, email/URL references; do not put these into Git, telemetry, chat, hosted artifacts or synced folders. The runner prints only summary counts/hashes/booleans or categorical HOLD; no raw scanner stdout/stderr or source paths. All status envelopes retain security_pass, legal_compliance_pass, dependency_completeness_verified, vulnerabilities_scanned, spdx_syntax_verified, remote_source_authenticated, upload_performed and actual_repo_scan_authorized_by_receipt false. Preview and all test paths create no Docker process.

## Independent verification evidence (offline)

```sh
python -I -B verification/scancode-license/verify.py
python -I -B -O verification/scancode-license/verify.py
# Optional only: re-use exact prior approved synthetic pilot outputs, no new scan.
python -I -B verification/scancode-license/verify.py --pilot-dir /path/to/prior/synthetic-pilot
python -I -B -O verification/scancode-license/verify.py --pilot-dir /path/to/prior/synthetic-pilot
```

Native Windows CPython 3.12.0 and WSL Ubuntu-22.04 Python 3.15.3 normal/optimized exact synthetic model replay both exited 0. With the previous exact synthetic receipt replay:

```json
{"actual_preview_cli_exits":[0,0,2],"admitted":1,"fake_scans":2,"fn":0,"fp":0,"mutants":10,"prior_synthetic_pilot_replayed":true,"real_docker_invocations":0,"report_reason_controls":29,"source_reason_controls":12,"worlds":256}
```

The bounded plan uses eight independent binary evidence dimensions, direct expected outcomes from the finite model, exactly one valid positive and 255 negatives, FP/FN=0 in this scope. Additional actual source controls use disposable Git repos; independent literal expected blobs/manifest from git ls-tree and fixture bytes demonstrate working/untracked bytes excluded, exact commit/tree/blob and local origin identity, refusals for unsupported modes/sensitive paths/missing commit, and preview no scan. Twenty-nine report-specific checks include coverage, digest, status, unknown/partial data, package/SBOM identity, malformed JSON and graph references (eight matching-both-report malformed or unsupported purl controls, plus a valid scoped npm positive); twelve source reason controls include scope, mode/path and collisions. Ten actual source mutations target coverage, file hash, status, SBOM format, reference integrity, exact object digest, secret paths, symlink mode, purl structural gate and authority output. Positive fake execution validates both artifacts, command isolation, no input changes, and no overwrite; failure/mutated input gets no receipt. Explicit raise/check keeps tests effective under -O.

Previous real isolated synthetic image receipt (already authorized and executed separately, **not repeated here**): 4 files, all unchanged, outer process exit 0, JSON 13,086 bytes SHA-256 `9ada0e2e087eb7287e19a0ae37002b1576290aa37d467248d8d089acfc2b6c89`; CycloneDX 1.6 2,271 bytes SHA-256 `bed938c2c87d28d355624b0a77862ad4aeaab4bfd2624dd501c90b8ec8c70f69`; the new receipt parser independently replayed these exact bytes, matching all four file hashes, MIT and Apache-2.0 observed licenses, one exact npm purl/declared MIT, two unknown file licenses including the package manifest, hence REVIEW_REQUIRED. This is not a new run through the full actual Docker wrapper.

Ordinary existing CI pytest discovers `tests/test_scancode_license.py`, calls the verifier without pilot-dir (all synthetic, zero Docker invocations). Native/WSL no-pilot mode passed with identical counts except prior_synthetic_pilot_replayed=false. WSL pytest wrapper targeted run: 1 passed; native existing Agent Ops Ruff targeted check exit0. No full local suite, hosted CI, real repo scan, additional Docker scanner run, online lookup/attestation, paid API, deployment, or broad security/legal assessment was performed. No runtime or user configuration changes. No screenshot required (no UI).

Exact native source SHA-256:
- runner `c7bc9caefff73ed6960ca4e7035d84eb7783844550a9ca59d90ac514adf6108e`
- verifier `c7838ee136118cd41e2c300b6f284236b6a1583f39a746d5c7193f62d0e8b12a`
- pytest wrapper `5194a2da75c596bcc4f3308188afa57b2a299442d56e8366e66a252e51f1d66d`

Review remains per exact HEAD, not security certification. The manual real-repository scan and any upload or hosted service require separate owner authorization.
