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

## Docker image identity portability (L3 scoped runner follow-up)

Actual second ForkLens hosted [run 52319231596 / job 161809377911](https://github.com/altsun/forklens/actions/runs/52319231596/job/161809377911), source `3455c8ea344660c5cb8fc8a4faf83eb3a0df52ef`, failed closed with `ScanCode HOLD diagnostic (image:image_identity).` and exit 2. No raw pull/inspect/report metadata retained. Actual failed field and hosted daemon storage backend are **unknown**. The runner log names Ubuntu 26.04 image `ubuntu26/20261214.36`; its [official included software](https://github.com/actions/runner-images/blob/ubuntu26/20261214.36/images/ubuntu/Ubuntu2604-Readme.md) lists Docker client/server 29.4.2. Docker [containerd store policy](https://docs.docker.com/engine/storage/containerd/) describes the default for new Docker Engine 29 installations, but actual runner backend was not observed.

The old predicate required inspect `Id` equal the config digest universally. The exact official [Moby docker-v29.4.2 containerd inspect implementation](https://github.com/moby/moby/blob/d3298094ac5111e5d67517a252d291d27543e408/daemon/containerd/image_inspect.go) (source blob `9a6f3da7b10e58a1a5cc4fb661b492669cb90172`) sets target to the image index unless an explicit platform is requested, then replaces target with the selected manifest; inspect Id and Descriptor are that target, while RepoDigests come from the originally resolved index and OS/architecture/config from the selected config. The [inspect CLI](https://docs.docker.com/reference/cli/docker/image/inspect/) supports explicit platform selection. The [legacy API type](https://github.com/moby/moby/blob/d3298094ac5111e5d67517a252d291d27543e408/api/types/image/image_inspect.go) documents config-hash Id and manifest RepoDigests. This proves a portability gap, not the precise cause of the observed hosted failure.

### Public OCI digest linkage, no image layers

Separately authorized read-only anonymous official GHCR metadata retrieval verified SHA-256 of exact pinned index bytes (1,630), exact unique linux/amd64 child manifest bytes (2,781), and child config blob bytes (10,592). The index descriptor digest/size/media type identifies that child; the child config descriptor digest/size/media type matches the prior pinned config hash. Raw config SHA-256, linux/amd64 and User=app independently matched on that metadata read. Only the two public descriptor documents are versioned in `oci/`; the full public config history was not copied into Git. Existing repository LF attributes preserve exact bytes. The verifier rehashes and independently binds the exact public index/child descriptor bytes offline; the config descriptor is a pinned digest relation, not a claim that containerd inspect exposes a local config ID.

- Index `sha256:dd342bf85034c1c273ab3796de7504121ac4e6ab050059b13ef38433ab1ed024`
- linux/amd64 manifest `sha256:3713bfe86a7f0ca6c6d4d26475b30c4abe259e08cc3ea607a485126e1a6210a3`
- Config `sha256:543f82a6970dcf42dc054df5048fe4234f107e14285b3f797e680bedbc10f27a`

### Fail-closed identity modes and receipt

Legacy: require the exact config Id, exact index RepoDigest, no multi-platform Descriptor, observed linux/amd64 and Config.User=app. Containerd: require the exact index Id and Descriptor digest/media type/size, same exact index RepoDigest and observed platform/User; verify exact immutable index?unique child?config-descriptor bytes locally; then explicitly inspect linux/amd64 of that same pinned index, require exact selected child Id and Descriptor digest/media type/size, same index RepoDigest and observed linux/amd64/User=app. Unknown or conflicting shapes, any other Id, digest, platform, user, descriptor, missing binding, or unsuccessful inspect HOLD. No generic alternate acceptance. Actual container boot still uses the unchanged exact index, explicit linux/amd64, --pull never and existing offline/readonly isolation. No new acquisition or daemon setting.

New typed receipt separates `image_identity_mode` (`legacy-config-id` or `containerd-platform-manifest`), actual observed `local_image_id` (config digest or child manifest digest respectively), `pinned_config_digest`, and `config_digest_observation` (`inspect_id` or `pinned_manifest_binding`). The latter is not local config-byte inspection on containerd. All authority flags, source/report validation and previous historical receipts remain unchanged.

**No hosted activation in this PR:** the central reusable workflow at prior verified main `bb830280b037faf31b94c54a2b8bad62ab4daed9` still pins the old runner and receives old schema. A separate independently reviewed central immutable repin and typed projection update is required after this runner merges with CI. No auto scan is gained by merging this runner. Other caller rollout HOLD.

### Offline receipt

Native Windows Python 3.12.0 normal/-O exit0; WSL Ubuntu Python 3.10.12 normal/-O exit0. Existing manual and hosted verifiers pass both modes/platforms; WSL hosted Bash syntax tested. Native targeted tests/test_scancode_license.py and tests/test_scancode_hosted.py both passed (2), wrapper Ruff exit0. Existing manual 256 worlds, 29/12 controls, 10 mutants and two fake legacy scans preserved; additional 2,112 image identity worlds/2 admits, 15 descriptor, 12 inspect, 4 typed receipt controls, 11 image mutants, two fake containerd scans. Public descriptor raw tamper negatives keep lengths/relationship valid to exercise digest guards. No actual Docker inspect/container/image pull, source scan, hosted run, scanner, raw hosted report, production or deploy. Direct GHCR metadata reads only, no image layers. Actual hosted Docker backend behavior remains NOT RUN and may still HOLD. No UI change.

```json
{"actual_preview_cli_exits": [0, 0, 2], "admitted": 1, "containerd_fake_scans": 2, "fake_scans": 2, "fn": 0, "fp": 0, "image_admitted": 2, "image_descriptor_controls": 15, "image_fn": 0, "image_fp": 0, "image_inspect_controls": 12, "image_mutants": 11, "image_real_inspects": 0, "image_receipt_controls": 4, "image_worlds": 2112, "mutants": 10, "prior_synthetic_pilot_replayed": false, "real_docker_invocations": 0, "report_reason_controls": 29, "source_reason_controls": 12, "worlds": 256}
```

## Zero-discovered-package CycloneDX omission compatibility (L3)

The first Retry Policy Core [hosted run 52327796850 / job 161838716319](https://github.com/altsun/retry-policy-core/actions/runs/52327796850/job/161838716319) at source `8462c39843fddf82af436c651a74e55a3e8d1e82` used reviewed central `1f0bf2fbaf1afc81efdcac07a7946a653db6eee8`. Scope and checkouts succeeded, with sanitized `ScanCode HOLD diagnostic (receipt:sbom_components).` then `ScanCode HOLD (projection).`, exit 2. The actual failed report shape is unknown; no raw report accessed or retained. This is a narrowed exporter-compatibility hypothesis, not a confirmed diagnosis of the actual failed raw report. Actual hosted acceptance requires separately reviewed immutable runner/central/caller repins.

A separate owner-authorized real **synthetic** cached pinned image experiment produced normal successful ScanCode.io 38.6.2 scan_codebase JSON and CycloneDX exports of two disposable source trees, one plain Python file and one synthetic PEP621 project (version 0.1.0, MIT, empty declared runtime dependencies, setuptools/wheel build declaration). All four export exits were 0 and source bytes remained unchanged. Both JSON reports contain explicit empty packages and dependencies arrays, both CycloneDX 1.6 reports omit the top-level components property, have metadata.component.bom-ref, and have exactly one dependency node for that root. The PEP621 source project itself was not detected as a package by the scanner. Zero discovered evidence is emphatically not proof of no package, dependency, obligations or vulnerabilities.

### Narrow structural contract

After independently validating the ScanCode JSON packages array and every reported package as before, an **absent** CycloneDX components field is interpreted as zero reported components only when the validated package set is empty. Explicit empty array is still supported. Null, other non-array types, malformed entries, omitted array with a nonempty package set, package identity or coverage mismatch, unknown/duplicate reference, missing dependency array or absent required dependency node remain HOLD. The exact root reference and complete declared-reference set must still bind; a coherent opaque root ID rename is valid, mismatching either side is not. No new inferred packages, no synthesized report bytes or hash identity, and no changes to input, image, platform, scanner, source manifest, license classification, dependency-reference coverage, authority or raw output policy.

Zero reported packages remain **REVIEW_REQUIRED** even if no unknown file expressions or alerts, because discovery completeness is not established. The existing hosted projection independently already requires REVIEW_REQUIRED for declared_packages=0 and unchanged zero-component/count/hash equality; it is not repinned in this runner-only candidate. A later separately reviewed central immutable runner repin will exercise the end-to-end synthetic zero-count projection and caller repin before the next authorized hosted run. No live scanner or remote execution in this runner work.

### Replayed actual synthetic artifact identities (not new scans)

| Fixture | Source records | License JSON bytes/SHA-256 | CycloneDX bytes/SHA-256 | Replayed result |
|---|---:|---|---|---|
| Plain | 1 | 4940 / `a220d02cf29b9f6ea2eeca5d6882f3f505fa419284c2ddf211863e2d899ec5f6` | 1190 / `49ee8c9c14a72a2b625f0fd98f0592549c84d938828c16b74dd3629c01f56e14` | REVIEW_REQUIRED, 1/1 verified, 0 unknown file expressions, 0 reported packages/components |
| PEP621 | 4 | 12694 / `1d6b67604ba02f2bcf87252ca1b1ea2051ce4c28374cc97f3de6d5690fc1fdec` | 1190 / `8c439a927813c017bae24608c9d67c10ce320562ab8a5865a34ea43e95938184` | REVIEW_REQUIRED, 4/4 verified, 2 unknown file expressions, 0 reported packages/components |

Independent actual source manifest known answers are literal in `replay_zero_pilot()` (relative names, sizes and SHA-256). Optional local replay of those exact earlier synthetic artifacts, no scan: `python -I -B verification/scancode-license/verify.py --zero-pilot-dir <previous-synthetic-output-directory>` and corresponding `-O` mode. Expected directory has plain and pep621 subdirectories with json.json and cyclonedx.json. The raw synthetic reports and absolute scratch locations are deliberately not tracked or published. Exact source/receipt digests are checked before actual validator replay; results are scoped structural observations only. The self-contained bounded verifier below runs without any external receipt.

### Offline proof

```sh
python -I -B verification/scancode-license/verify.py
python -I -B -O verification/scancode-license/verify.py
python -I -B verification/scancode-hosted/verify.py
python -I -B -O verification/scancode-hosted/verify.py
```

Independent literal shape oracle exhausts 1536 combinations (6 JSON package shapes x 8 SBOM component shapes x 4 root states x 8 dependency graph states), 9 admissible, FP/FN 0: 6 REVIEW_REQUIRED zero-package and 3 structural validated one-package worlds, including coherent root rename and both explicit/omitted leaf edges. Non-vacuity: 20 reason-specific controls reject malformed/omitted-nonempty components and other package/root/dependency evidence; six actual mutants admit prohibited shape/coverage or incorrect status, including coupled omission+coverage bypass; one redundant omission guard reason-specific mutant changes rejection category but cannot admit nonempty omission while set coverage remains. Two fake scanner outputs exercise the real local wrapper, verify exact unchanged synthetic source and artifact hash, and assert all authority flags false. Existing independent 256-world report, 29 report/12 source controls, 10 mutants, 2112 image worlds/11 image mutants and fake scans all preserved. Existing hosted 512+512 worlds, typed stdout equality, 8192 identity worlds and 66 reason enum witnesses remain intact; no change to the central workflow or its pin in this candidate.

Native Windows CPython3.12.0 manual and hosted normal/-O exit 0, WSL Ubuntu-22.04 CPython3.10.12 manual normal/-O exit 0 with optional exact prior synthetic receipts replayed; native targeted pytest wrappers 2 passed, wrapper Ruff exit0. Final WSL manual receipt:
```json
{"actual_preview_cli_exits": [0, 0, 2], "admitted": 1, "containerd_fake_scans": 2, "fake_scans": 2, "fn": 0, "fp": 0, "image_admitted": 2, "image_descriptor_controls": 15, "image_fn": 0, "image_fp": 0, "image_inspect_controls": 12, "image_mutants": 11, "image_real_inspects": 0, "image_receipt_controls": 4, "image_worlds": 2112, "mutants": 10, "prior_synthetic_pilot_replayed": false, "real_docker_invocations": 0, "report_reason_controls": 29, "source_reason_controls": 12, "worlds": 256, "zero_pilot_replayed": [{"fixture": "plain", "status": "REVIEW_REQUIRED", "unknown_file_licenses": 0, "verified_files": 1}, {"fixture": "pep621", "status": "REVIEW_REQUIRED", "unknown_file_licenses": 2, "verified_files": 4}], "zero_shape_admitted": 9, "zero_shape_fake_scans": 2, "zero_shape_fn": 0, "zero_shape_fp": 0, "zero_shape_mutants": 6, "zero_shape_reason_controls": 20, "zero_shape_reason_mutants": 1, "zero_shape_review_required": 6, "zero_shape_validated": 3, "zero_shape_worlds": 1536}
```
Native exact result indicators differ only in optional zero_pilot_replayed=[], since actual earlier artifacts are in WSL. Exact native SHA-256: runner `b87fb63a94acd1d52a74e702e3ce7d8c7690b93682ba58cdae0e2b52f876d189`, verifier `a55bae56389857ba4924530a0dd2418b2159726e338b23062b21cb663711cef3`.

Scope/limits: no new actual image invocation, scan, pull, Docker inspect, raw hosted report access, CI dispatch, remote mutation, deployment or real source data during this correction. Prior actual synthetic exports are separate. No UI change. The actual Retry held report is unknown; no claim of project or dependency detection completeness, SPDX syntax verification, security or legal PASS. The separate central/caller immutable repins and actual hosted sanitized receipt remain necessary before wider rollout.
