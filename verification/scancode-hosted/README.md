# ScanCode hosted public-default-branch receipt: initial five consumers

**L3 scoped evidence and narrow owner-approved exception.** On 28 Dec 2026 the owner explicitly requested automatic ScanCode license/SBOM checks for public personal repositories following a manual-only pilot. This reusable workflow is the isolated exception for ScanCode only. It does not change CodeRabbit/manual scanner rules, OSV/Snyk, branch protections, required merge checks, private repository access, deployment or other CI. It does not automatically enroll repositories. It is not a vulnerability scan or legal/security assurance.

## Exact scope and provenance

Reviewed Agent Ops base `3ed63a542d6690522f759a8c5f4a240a244da6f9` (#168), tree `159140151668603e3e4925e3b881efa8df07808c`, canonical verification rule blob `342cb5bcf6cf8a1dd880ba7d22f8315dfdc7f65a`. At review #151 and #156 remained open/unrelated. The **previous** [manual runner](../scancode-license/README.md) is unchanged and separately checked out at this immutable reviewed commit; exact runner blob `4c33555cb8f431cffdfe7a215ad79fc556430c65`. It retains the whole-commit/path/secret/symlink/submodule/archive and image isolation guards. Previous versioned evidence remains historical.

The initially eligible, owner-controlled public active non-fork repositories have exact default branch `main`; local PREVIEW_ONLY / source pilot evidence was collected independently by the owner workflow audit and cross-checked against current GitHub main:

| Repository | Exact observed revision | Evidence |
|---|---|---|
| altsun/cv-studio | `dc79e5f7600b94d20b9aa5d20b6f266d53b023c2` | local preview 68 files, exit 0 |
| altsun/retry-policy-core | `118a33178220d078c48a819397c4655bb21ac980` | local preview 14 files, exit 0 |
| altsun/trolailamnguoi-mirror | `044ff0a21e4d1d7bed06db380e5c4e94b53cd038` | local preview 30 files, exit 0 |
| altsun/phi-calculator | `ec96a74c6465463ff313a2a7021aa77ff68923a4` | local preview 52 files, exit 0 |
| altsun/forklens | `fff6d2f523fc1abc11ba4d690b9a5c6733629358` | local real-source pilot, 77 files; REVIEW_REQUIRED, exit 2 |

Excluded: agent-ops, relationships, manga-reader, manga-translator (current whole-tree sensitivity/path guards HOLD; manga-translator also has default fork-main and is a fork). dependency-updater preview 15 files at `8e33646b1e361046f5208022957181b3fe34543e` passed, but remains **excluded** pending shared governance and existing unfiltered Pages auto-CD disposition. Do not broaden the allowlist, suppress files, or relax any source policy. A later default-branch revision receives a fresh exact preview; earlier receipt does not grant a blanket pass.

## Workflow contract

The central `.github/workflows/scancode-license-receipt.yml` has only `workflow_call` and no inputs or secrets. A coarse job predicate excludes external owners and non-push/non-dispatch events. The strict typed Python gate is the first step before either checkout or image acquisition. It requires exact allowlisted repository/full_name/owner, explicit Boolean private/archived/disabled/fork false (missing, null, wrong type or true HOLD), visibility public if supplied, declared default main and exact branch ref. On push, the event ref, non-deletion flag and after SHA bind to GitHub's SHA; on workflow_dispatch the only acceptable default-branch ref is main or refs/heads/main, with explicit empty object or null inputs. No schedule, pull_request, pull_request_target, tag, workflow_run, arbitrary ref/repository or external fork calls. GitHub caller event/context semantics: [reusable workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations), [triggering events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows), [workflow_dispatch payload](https://docs.github.com/en/webhooks/webhook-events-and-payloads#workflow_dispatch) (inputs object or null).

The job uses the standard public-repository `ubuntu-latest` hosted runner, its ambient OS/Python/Git/Docker binaries and daemon (not separately version-pinned), `contents:read`, concurrency by exact repo/ref, cancel superseded runs, 14 minute timeout. Only the checkout action revision, prior runner source revision/blob and scanner image identity are pinned here; no separate installer or toolchain dependency is added. Both checkouts use existing immutable checkout action pin `3d3c42e5aac5ba805825da76410c181273ba90b1`, exact source SHA and exact trusted runner SHA separately, depth 1, no LFS, submodules or persisted credentials. The caller source is acquired as data and never used as executable code or as a workflow script. The pinned runner script blob and both checkout HEADs are checked before preview. No secret inheritance, no deployment environment, no settings/branch-gate mutation. The trusted GitHub event metadata is an assumption, not a new proof of remote ownership by ScanCode.

Fresh local preview must exit 0 with exact source commit/tree/snapshot manifest, zero scanner invocations and all authority flags false. Only after that may the hosted runner acquire the public, already attested pinned ScanCode index (no login, no source payload); platform linux/amd64 manifest and cached config identity remain pinned by the prior runner. Its later two containers are network-none, readonly one source mount, bounded CPU/memory/PIDs/time, no host socket or credentials. All raw files/logs, including user source-derived output, reside in an ephemeral private RUNNER_TEMP scratch outside workspace and are removed on ordinary exit; there is no artifact upload, cache, comment, remote endpoint, telemetry or deployment. Hosted runner destruction on cancellation is an infrastructure assumption. Monitor actual first hosted execution before broadening any scope.

The embedded projection checks both local receipts, same exact source commit/tree/snapshot/counts as preview, all authority flags false, pinned image/manifest/config identity, marker heuristic scope, artifact SHA-256 bindings and stdout/receipt strict typed canonical JSON equality (sorted keys, compact separators, explicit ASCII encoding, nonfinite numbers rejected; formatting differences allowed but JSON bool/int/float aliases are not). It independently rehashes the three retained-in-scratch artifacts and the receipt before projecting only the explicit summary fields (counts/hashes/status/selected false authority flags). No source paths, license expression text, PURLs, raw scanner output/stderr or other arbitrary receipt fields are published. Unexpected source change, malformed/missing/partial evidence, invalid mode, image mismatch, artifact mismatch, wrong exit/status or unknown authority flag **HOLD**, no completed projected receipt, job exit nonzero. Normal scoped structural receipt and `REVIEW_REQUIRED` are reported as distinct statuses; the latter must remain visible and actionable (review unknowns/alerts), not treated as clean. For either valid receipt the job itself succeeds only to indicate summary publication; REVIEW_REQUIRED runner exit 2 is explicitly preserved in status; the wrapper accepts it only with validated counts and complete hashes. No mandatory merge check is added. Non-ScanCode scanners remain unchanged.

The central workflow alone does not run automatically. After exact approval/merge of the central workflow, a separate consumer PR can introduce the following caller (replace placeholder with its exact reviewed immutable central commit; never a moving tag/ref and never reuse the concurrency group from the called workflow):

```yaml
name: ScanCode license receipt
on:
  push:
    branches: [main]
  workflow_dispatch:
permissions:
  contents: read
jobs:
  license:
    uses: altsun/agent-ops/.github/workflows/scancode-license-receipt.yml@EXACT_REVIEWED_CENTRAL_SHA
```

No caller has been added or dispatched in this candidate. Enrollment is limited to the five above; a consumer may have existing independent auto-CD on main, but this workflow does not invoke or alter it.

## Prior actual local source / hosted NOT RUN

The already owner-authorized local ForkLens pilot at exact `fff6d2f523fc1abc11ba4d690b9a5c6733629358`, tree `8e9e1dc4332b646517485b6847f54dfd9db8b064`, used the reviewed runner, independently compared the full set/size/SHA source manifest with actual Git source and verified no source mutation. 77/77 files, 584,919 bytes, one expected npm MIT PURL and CycloneDX component, 74 unknown file licenses (opaque marker heuristic), zero unknown package licenses, **REVIEW_REQUIRED** exit 2 expected, elapsed 76 s, independent source oracle exit 0. No network/pull during scan, no container remaining. Raw outputs were kept private and are not included here:

- manifest SHA-256 `b48d45d0efbfad69fb35c64b0ca526fd50d25d180fd178b46d4c3c1f5080ae04`
- license JSON SHA-256 `d4305c96cb2a5b9dbbfc78bf7f2e9ffd60a14a04b557a63a28f292677a6b3512`
- CycloneDX SHA-256 `1b9c3b3acc00c80f83c7f9d696b5a8494e833ac05c794d778c523e0929305740`
- receipt SHA-256 `5ae369d5d8cc3062866a5b96604fbefc568fc150fd3e15ef1c8e3884e7163bd9`

This is one real local source receipt, neither full dependency completeness nor legal/security PASS, not a hosted execution receipt. Remaining repos were only previewed. No new actual scanner run or hosted run was performed by the central workflow author.

## Offline verification

```sh
python -I -B verification/scancode-hosted/verify.py
python -I -B -O verification/scancode-hosted/verify.py
```

The verifier parses the exact workflow with the repository's existing PyYAML dependency, checks immutable pins, no extra triggers/inputs/secrets/actions, least permissions, ordered checkout/source preview/image acquisition/execute/projection and summary-only publication. It extracts the actual embedded gate and projection source and exercises it without invoking workflow shell or Docker. Independent finite gate oracle enumerates 512 worlds (2 trigger kinds × 8 Boolean axes, precisely 2 admissible); projection oracle enumerates 512 worlds (validated/review-required receipt × eight Boolean axes, precisely 2 admissible). Both have FP/FN = 0 in this bounded domain. The independent synthetic fixture controls exercise all eligible repos, exclusion, strict types, default branch, SHA/after/dispatch inputs and no authority. Actual synthetic CLI tests verify accepted gate/dispatch, invalid private field, valid receipt statuses, raw tamper, stdout mismatch and unexpected artifact. Six additional actual CLI controls reject stdout-only bool/int/float aliases in both receipt statuses. Arbitrary data marker is never published. Fifteen targeted mutants demonstrate non-vacuity (gate private/allowlist/branch/push binding, projection authority/count/status/hash and workflow trigger/ref/permissions/preview/raw publication/image pin; actual stdout typed-equality removal admits the matching Boolean/integer aliases in both statuses). WSL runs actual Bash syntax checks without executing shell. No real source fixture, Docker, network, hosted scan, artifact upload, dispatch or deployment during these tests.

Native WindowsCPython3.12.0 and WSL Ubuntu-22.04 CPython3.15.3 normal/-O each exit 0 and identical counts, differing only Bash syntax availability (Windows false/WSL true):
```json
{"actual_gate_cli_exits":[0,0,2],"actual_projection_cli_exits":[0,0,2,2,2,2,2,2,0,0,2,2,2,2,2,2],"bash_syntax_checked":true,"docker_invocations":0,"gate_admitted":2,"gate_fn":0,"gate_fp":0,"gate_reason_controls":37,"gate_worlds":512,"hosted_runs":0,"mutants":15,"projection_admitted":2,"projection_fn":0,"projection_fp":0,"projection_reason_controls":22,"projection_worlds":512,"typed_alias_cli_controls":6,"typed_alias_mutant_cli_exits":[0,0]}
```
Native targeted pytest wrapper 1 passed, Ruff wrapper exit 0, no full suite run locally. Existing ordinary pytest CI discovers the new test; existing CI workflows, OSV image fixture paths and manual ScanCode tests remain unchanged. No UI, screenshot N/A. Exact native SHA-256: workflow `b3bfd86685cb8d54aff4d9f9ef51788095a329831bde84b7377c4f40e8ad768c`, verifier `f474ece790e064cc4f2fa897999d3ff2dcc6ee32c3c368c8a3eede48ed926629` (case insensitive), pytest wrapper `1a422669d7eb6f2ed9c7bd899074fbee403adfe1419c721f1c5bc1ae49b81016`.

Limits: bounded model and exact parsed workflow, not proof of future GitHub event payload completeness, permissions/configuration state, runtime source scan success, scanner vulnerability/defect absence, SPDX expression semantics, legal compliance or complete dependency detection. Pinned image trust and prior attestation, GitHub hosted Ubuntu with ambient OS/Python/Git/Docker binaries and daemon, and checkout implementation are assumptions. If a future event lacks required metadata, HOLD rather than infer permission. Keep the first hosted consumer success/failure and evidence separate from this local specification.

## Hosted HOLD diagnostic follow-up (L3 scope, no scanner rerun)

Actual ForkLens first hosted [run 52315426580 / job 161796345236](https://github.com/altsun/forklens/actions/runs/52315426580/job/161796345236), source `76f1195cf0ae46f5828a67d283088ff9dd22463c`, used the canonical reusable workflow at `8a64412ac41cac519ae7e539f43aa3b157868b11`. Scope and both pinned checkouts succeeded. The final shell stage emitted only `ScanCode HOLD (receipt).` and exit 2. No raw stdout/stderr/report was published or retained, so the underlying cause (image identity, scan process, report validation, projection, or generic unavailable input) is **unknown**. No preceding preview/image-pull HOLD was observed. The confirmed defect is loss of diagnostic categorization: the final projection previously required the output files before inspecting runner stdout and discarded its own categorized refusals.

This change preserves the previous scope gate, pinned runner/image, scanner invocations, resource controls, success/review receipt projection, raw scratch cleanup and all authority restrictions byte-for-byte where applicable. It validates the runner HOLD envelope before requiring a completed receipt, with exactly status/reason/eight false authority flags, typed exit code 2, no extra keys, and an independently inventoried known reason enum from the immutable runner. The final path also validates the prior exact preview before attributing a runner HOLD. Reasons map to source/image/scan/receipt or generic runner; projection exceptions use a separate fixed enum, malformed/future/unexpected data stays generic. Only fixed categorical text reaches stderr and the step summary; no stdout success payload, raw error/exception text, path, filename, license/report data or authority is emitted on HOLD. Diagnostic failures still exit 2; success/review-required receipt status/identity checks remain mandatory. A category is not proof that the entire scanner ran, and the original actual failure's reason is still unknown until a separately authorized first repinned hosted run.

Evidence: existing verifier now independently inventories all 66 pinned runner reasons via AST and literal category mapping, checks 80 diagnostic worlds (5 admissible diagnostic envelopes, FP/FN 0), 32 individual authority flag controls (missing/True/0/None), 15 actual synthetic CLI stderr/summary cases, 6 additional actual diagnostic mutants (exit, exact schema, typed flags, enum, category, output whitelist). Existing 512+512 finite worlds, 37+22 reason controls, 15 mutants and 6 typed-alias CLI controls remain. Windows CPython3.12.0 normal/-O exit 0, WSL Ubuntu Python3.10.12 normal/-O exit 0 (actual Bash syntax check), native targeted pytest wrapper 1 passed before style-only formatting, exact final verifier replayed both modes/platforms, native Ruff pytest wrapper exit 0. Full legacy verifier direct Ruff is not a project CI path (CI lints src/tests); baseline 124 diagnostics, candidate 122, zero in new diagnostic block. No broad style changes.

Final native receipt:
```json
{"actual_gate_cli_exits": [0, 0, 2], "actual_projection_cli_exits": [0, 0, 2, 2, 2, 2, 2, 2, 0, 0, 2, 2, 2, 2, 2, 2], "bash_syntax_checked": false, "diagnostic_actual_cli_controls": 15, "diagnostic_admitted": 5, "diagnostic_enum_witnesses": 66, "diagnostic_flag_controls": 32, "diagnostic_fn": 0, "diagnostic_fp": 0, "diagnostic_mutants": 6, "diagnostic_worlds": 80, "docker_invocations": 0, "gate_admitted": 2, "gate_fn": 0, "gate_fp": 0, "gate_reason_controls": 37, "gate_worlds": 512, "hosted_runs": 0, "mutants": 15, "projection_admitted": 2, "projection_fn": 0, "projection_fp": 0, "projection_reason_controls": 22, "projection_worlds": 512, "typed_alias_cli_controls": 6, "typed_alias_mutant_cli_exits": [0, 0]}
```

No Docker, real source scan, live provider, re-run, hosted workflow, raw report access, dispatch, remote mutation or deploy during this diagnostic work. No UI change. Existing historical receipts above preserved. Scope is safe categorization/unchanged fail-closed behavior only, not a diagnosis of the original actual underlying failure.

## Separately reviewed runner identity repin (L3 hosted projection)

The second ForkLens hosted [run 52319231596 / job 161809377911](https://github.com/altsun/forklens/actions/runs/52319231596/job/161809377911) at source `3455c8ea344660c5cb8fc8a4faf83eb3a0df52ef` used central `bb830280b037faf31b94c54a2b8bad62ab4daed9`; it emitted the fixed categorical HOLD `image:image_identity`, exit 2. The specific actual inspect response/storage backend was not observed. The separately merged runner change [#171](https://github.com/altsun/agent-ops/pull/171), immutable commit `37162b00c425261c62000aae24c06e09e8f5e149` (also this central candidate base), tree `a8baee502e0dab475a6c4aa2323fc0ddeb3314d2`, establishes exact Docker legacy/config and containerd/platform manifest identity semantics and frozen raw public OCI descriptor bindings. See the reviewed [runner verification](../scancode-license/README.md) for official sources, metadata-only observations, scope and remaining hosted uncertainty. No new image or change to scanner invocation, platform, user, image/index/manifest/config digests, resource constraints, source policy or authority is made here.

The central immutable checkout now pins that merged commit and exact runner blob `abaf72e400c070408762cadac2d33c926f54c30f`. Before preview, the exact OCI index Git blob `f01bfe36e8249c95b3cca463101006009c5b42d0` and amd64 manifest blob `558578e51bca341a0afa0075f192e8dab258d099` must also match; the runner independently checks raw descriptor SHA-256 and platform-to-config binding under its reviewed containerd mode. There is no new metadata/layer/image acquisition path. The strict preview and HOLD schemas are unchanged: preview has zero scanner invocations and no image observation tuple, and HOLD reason mapping remains the same 66 fixed categories.

Final projection requires manual-local plus exactly one complete typed observation row:

| image_identity_mode | local_image_id (observed) | pinned_config_digest | config_digest_observation |
|---|---|---|---|
| legacy-config-id | fixed config digest | same fixed config digest | inspect_id |
| containerd-platform-manifest | fixed amd64 manifest digest | fixed config digest | pinned_manifest_binding |

The fixed config digest is `sha256:543f82a6970dcf42dc054df5048fe4234f107e14285b3f797e680bedbc10f27a`; fixed amd64 manifest digest is `sha256:3713bfe86a7f0ca6c6d4d26475b30c4abe259e08cc3ea607a485126e1a6210a3`. All four fields must be strings; missing, mixed, obsolete or unknown combinations HOLD with fixed `scan_identity`. The four validated values alone extend the previous sanitized result whitelist, with containerd explicitly reporting pinned manifest binding, not a direct observation of local config bytes. The projection still requires all previous exact source/hash/status/authority and typed stdout/receipt equality checks, retains both REVIEW_REQUIRED and scoped validated outcomes, and never publishes arbitrary output. Current caller enrollment/event rules, permissions, prior receipts, diagnostic schema, preview, raw scratch privacy, scanner command and image acquisition are unchanged.

Offline commands: `python -I -B verification/scancode-hosted/verify.py` and `python -I -B -O verification/scancode-hosted/verify.py`. Independent literal oracle exhausts 8^4 identity tuples x 2 receipt statuses (including absent, null, Boolean, integer, array, unknown and mismatched known strings): 8192 worlds, 4 admitted, FP/FN 0. Seven actual semantic guard mutants admit prohibited identity combinations when weakened. Actual synthetic inline CLI proves all four valid status/identity cases and 36 negatives (observation mismatch, malformed/missing fields, or valid-but-different stdout/receipt) with no success stdout on HOLD. Four additional wiring mutations reject stale/moving runner ref, wrong runner blob or either wrong descriptor blob. Prior 512+512 worlds, 37+22 reason controls, 15 original mutants, 6 typed alias actual CLI controls and 80 diagnostic worlds/66 enum witnesses/32 flag controls/15 diagnostic CLI/6 diagnostic mutants remain.

Native Windows CPython3.12.0 and WSL Ubuntu-22.04 CPython3.10.12 normal/-O each exited 0; identical counts except Bash syntax availability (Windows false, WSL true). Exact native receipt:
```json
{"actual_gate_cli_exits": [0, 0, 2], "actual_projection_cli_exits": [0, 0, 2, 2, 2, 2, 2, 2, 0, 0, 2, 2, 2, 2, 2, 2], "bash_syntax_checked": false, "diagnostic_actual_cli_controls": 15, "diagnostic_admitted": 5, "diagnostic_enum_witnesses": 66, "diagnostic_flag_controls": 32, "diagnostic_fn": 0, "diagnostic_fp": 0, "diagnostic_mutants": 6, "diagnostic_worlds": 80, "docker_invocations": 0, "gate_admitted": 2, "gate_fn": 0, "gate_fp": 0, "gate_reason_controls": 37, "gate_worlds": 512, "hosted_runs": 0, "image_identity_admitted": 4, "image_identity_cli_negative": 36, "image_identity_cli_positive": 4, "image_identity_fn": 0, "image_identity_fp": 0, "image_identity_mutants": 7, "image_identity_worlds": 8192, "mutants": 19, "projection_admitted": 2, "projection_fn": 0, "projection_fp": 0, "projection_reason_controls": 22, "projection_worlds": 512, "typed_alias_cli_controls": 6, "typed_alias_mutant_cli_exits": [0, 0]}
```
Exact native SHA-256: workflow `20a134628b93b299f8fd531484016fbfc3a8e2bc074216feca610d65822b42f9`, verifier `eab7744afe1afaf8fe1edfaf6c9b5210a08c2608e5cbf3ecbdd6f7b2515437ee`.

No actual Docker inspect/image pull/layer download, source scan, hosted runtime, runner rerun, source deployment or workflow dispatch in this central candidate. Synthetic receipt projection is not evidence of actual hosted Docker storage backend, image identity response, image acquisition, successful ScanCode execution, SPDX semantics, complete dependencies, legal or security PASS. Historical receipts above remain byte-identical. Keep first consumer repin/run separately reviewed; do not extend rollout to the other callers until an actual verified hosted receipt exists.


Native targeted pytest wrappers (tests/test_scancode_hosted.py and tests/test_scancode_license.py): 2 passed, exit 0; Ruff on the same wrappers: exit 0. No full suite run locally.
