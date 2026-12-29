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

## Repin to zero-discovered-package runner (L3 receipt compatibility)

The prior actual Retry Policy Core [run 52327796850 / job 161838716319](https://github.com/altsun/retry-policy-core/actions/runs/52327796850/job/161838716319), source `8462c39843fddf82af436c651a74e55a3e8d1e82`, emitted the sanitized categorical HOLD `receipt:sbom_components` and exit 2. Its actual raw report shape is unknown; it has not been accessed or retained. The separately approved and merged [runner #173](https://github.com/altsun/agent-ops/pull/173) at Verified commit `4815ee9aa1ed0d7c1b6cecdd100fc98b9023c751` (this candidate base), tree `0a3142d9d695a452128e697a99fc5203efbd4d46`, runner blob `c78e85a3eff12d3ffea49d249aa96d3a29d8f2fe` accepts only omitted top-level CycloneDX components when the independently validated JSON reported package set is empty. Explicit empty remains supported, malformed or missing-nonempty evidence still HOLD. See the [runner's exact synthetic shape and prior actual artifact replay evidence](../scancode-license/README.md): both owner-authorized synthetic plain and PEP621 exports omitted the array; the expected PEP621 project was not detected. Replay was REVIEW_REQUIRED (one and four verified source files respectively, zero discovered packages/components). This is an exporter-compatibility finding only, not proof of the actual hosted failure's raw shape or of absence of packages/dependencies.

The reusable workflow changes only its immutable checkout and runner script blob pin to the exact reviewed runner above. Previous OCI descriptor blob checks, event allowlist/permissions/source/preview/hash/output/authority gates, image identity mode tuples, scanner command and fixed diagnostic whitelist are unchanged byte-for-byte. The existing projection already requires exact typed counts, matched declared_packages/sbom_components, independently rehashed artifacts and receipt, typed stdout/receipt equality, and REVIEW_REQUIRED/runner exit 2 whenever declared_packages=0 even when every observed file license is known. Its semantics are unchanged; a successfully published REVIEW_REQUIRED receipt returns success solely to acknowledge publication, not license/security clearance. Absence of package evidence is visible via zero reported counts and is not completeness. Ordinary [runner main CI 52334686084](https://github.com/altsun/agent-ops/actions/runs/52334686084) in progress at preparation; publication requires the exact runner's green main CI, independent review and owner scope.

### Offline direct projection proof

```sh
python -I -B verification/scancode-hosted/verify.py
python -I -B -O verification/scancode-hosted/verify.py
```

The existing literal known-answer oracle and all previous controls are preserved. New independent labelled typed count oracle exhausts 20,736 worlds across two identity modes, two file-license unknown states, six distinct values (exact zero/one, bool, float, null, missing) for each of four package/component/unknown count fields, and both statuses and exits. Exactly 20 worlds admitted, FP/FN 0: four all-zero reported-package worlds are exclusively REVIEW_REQUIRED/2 and 16 valid matched one-package observations with their independent statuses. Five actual source mutants demonstrate non-vacuity for count matching, both unknown-count bounds, bool/int type distinction, and REVIEW_REQUIRED for zero reports. Direct actual inline CLI with synthetic raw bytes and receipts: four zero-count positive publications (both image modes, with/without unknown file expressions) preserve REVIEW_REQUIRED and all authority flags false; 44 negatives reject mismatched counts, over-bound unknowns, typed/missing/null fields, wrong status/exit and stdout-only false/int alias, with fixed HOLD diagnostics and no success stdout. Previous 512+512 finite gate/projection worlds, 8192 image identity worlds, typed-alias controls and 66-reason diagnostic inventory all pass.

Windows CPython3.12.0 and WSL Ubuntu-22.04 CPython3.10.12 normal/-O each exit 0 (Bash syntax check in WSL). Existing targeted pytest wrappers 2 passed, wrapper Ruff exit 0; no full local suite. Final native receipt:
```json
{"actual_gate_cli_exits": [0, 0, 2], "actual_projection_cli_exits": [0, 0, 2, 2, 2, 2, 2, 2, 0, 0, 2, 2, 2, 2, 2, 2], "bash_syntax_checked": false, "diagnostic_actual_cli_controls": 15, "diagnostic_admitted": 5, "diagnostic_enum_witnesses": 66, "diagnostic_flag_controls": 32, "diagnostic_fn": 0, "diagnostic_fp": 0, "diagnostic_mutants": 6, "diagnostic_worlds": 80, "docker_invocations": 0, "gate_admitted": 2, "gate_fn": 0, "gate_fp": 0, "gate_reason_controls": 37, "gate_worlds": 512, "hosted_runs": 0, "image_identity_admitted": 4, "image_identity_cli_negative": 36, "image_identity_cli_positive": 4, "image_identity_fn": 0, "image_identity_fp": 0, "image_identity_mutants": 7, "image_identity_worlds": 8192, "mutants": 19, "projection_admitted": 2, "projection_fn": 0, "projection_fp": 0, "projection_reason_controls": 22, "projection_worlds": 512, "typed_alias_cli_controls": 6, "typed_alias_mutant_cli_exits": [0, 0], "zero_projection_admitted": 20, "zero_projection_cli_negative": 44, "zero_projection_cli_positive": 4, "zero_projection_fn": 0, "zero_projection_fp": 0, "zero_projection_mutants": 5, "zero_projection_one_admits": 16, "zero_projection_worlds": 20736, "zero_projection_zero_admits": 4}
```
Native exact SHA-256: workflow `67510221c17b07d9b05ce2e59fabd06e6b47c663a09115f231747ca5e7e3cd9e`, verifier `c76dcbc951421a6406cda9547810a245eb721f2293c82f82491b8064b7f0f4a2`.

No new real raw report, image pull, Docker invocation, actual scanner, hosted workflow, dispatch, deployment or scope extension. Historical receipts above remain byte-identical. This is bounded structural receipt projection proof only, not a guarantee of hosted success, actual exporter discovery completeness, legal or security PASS. Only the separately reviewed Retry caller repin and next actual sanitized default-main receipt may establish hosted acceptance; additional rollout remains HOLD until that result.

## Repin to source-bound unversioned private root (L3 projection compatibility)

The separately reviewed [runner #175](https://github.com/altsun/agent-ops/pull/175) merged at Verified immutable main commit `7f4c027c10718603a95916fe509a1752e96f482a` (this central candidate base), with signed source HEAD `8cdb8002c1cfc26da6935b709aaaf10023e11a53`, identical tree `2e208184aa471894de919ec4f91ce9031dd9ef27` and exact runner blob `f604864cfea6f68d99033714b171cb79aad164f5`. The central checkout now pins this actual merged revision, and retains the exact OCI descriptor blob bindings. The runner's ordinary [main CI 52346668543](https://github.com/altsun/agent-ops/actions/runs/52346668543) was queued at preparation; central publication requires its green result, exact independent review and owner-approved scope. This is not a hosted or merge receipt.

The final projection now requires `unversioned_first_party_roots` as an exact JSON integer 0 or 1, bounded by the independently required `declared_packages`. The old versioned-subset scope is accepted iff the count is zero; the extended `conservative_versioned_subset_plus_unversioned_private_root` scope is accepted iff count is one. A count of one requires **REVIEW_REQUIRED** and runner exit 2 even when every other observed license counter is known. Count zero retains all previous behavior, including REVIEW_REQUIRED for zero reported packages, unknown licenses and alerts. Typed count/scope/status inconsistency is HOLD with existing categorical reasons, not inferred identity or a successful scoped receipt. Only the sanitized count and the validated scope join the explicit projection; no root identifier, PURL, raw field/report or additional authority is published. Exact preview/source/hash/manifest/image identity/typed stdout and receipt equality/fixed diagnostic/zero-count/authority checks, scanner invocations, scope allowlist and OCI blobs remain otherwise unchanged.

The independent literal labelled oracle traverses both image identity observations, both file-license conditions, 0/1/2 package observations, 12 distinct typed root count labels (exact 0/1/2, negative, bools, floats, strings, null, missing), six scope labels, both statuses and exit codes. Exactly 20/3456 bounded observations admitted, FP/FN 0; 8 with a root count of one, all REVIEW_REQUIRED/2, and 12 with root count zero. Reason partitions: 2976 `scan_counts`, 400 `receipt_scope`, 60 `scan_status`, and 20 valid. Five actual source mutants demonstrate non-vacuity of typed count, domain, bound, scope iff and status. Actual extracted inline CLI on synthetic raw bytes: 8 positive, 28 negative controls covering both identity observations, including count-one with all other known licenses, absent/malformed/aliased/over-bound count, inconsistent scope, wrong status/exit, differing stdout-only boolean/integer/float types, and absence of a deliberately supplied untrusted root identity from all success output. All prior 512+512, 8192, 20736 worlds, diagnostic inventory, gate/wiring/typed-alias controls remain passing.

Native Windows CPython 3.12.0 normal `python -I -B verification/scancode-hosted/verify.py` and optimized `python -I -B -O verification/scancode-hosted/verify.py` both exit 0 on the provisional same-tree candidate (13.42 s and 12.70 s respectively) and on this final exact merged-commit repin (25.14 s combined), with identical outputs; actual extracted gate and scan shell separately pass WSL `bash -n` (exit 0, no shell execution). No Docker, scanner, hosted execution, actual raw report, upload, deployment or remote mutation. Prior receipts above preserved byte-identically. The synthetic count projection cannot establish license validity, complete dependencies, source ownership, legal/security PASS or actual hosted behavior. No consumer caller repin/run or new enrollment may happen until the final merged-runner pin and independently reviewed central gate are accepted.

## Repin to empty-source sentinel runner (L3 receipt compatibility)

The separately reviewed runner PR [#178](https://github.com/altsun/agent-ops/pull/178)
merged at Verified immutable main commit `65797e03608c7ef683b011ec53a7c518fb664721` (this candidate base),
signed source HEAD `a045f9593e53b1bff0123ce697795c678a4928da`, identical tree
`869d7d488e6d6bceaebfc654a53836d2ff19c7ba` and exact runner blob
`8d2efefa57822e68af43d6f0f3b5a274f6b09d3e`. Central checkout and verifier
now pin the actual merged commit. Both previous OCI descriptor blob
identities remain unchanged. Ordinary runner [main CI 52431006628](https://github.com/altsun/agent-ops/actions/runs/52431006628)
was in progress during preparation; publication requires its green result,
exact independent review and owner-approved scope.

The runner's separately approved, single synthetic cached-image experiment is
recorded in its [versioned receipt](https://github.com/altsun/agent-ops/blob/a045f9593e53b1bff0123ce697795c678a4928da/verification/scancode-license/README.md).
The observed 6,628-byte license JSON SHA256
`71241322dce74c5e3f91062db381bc488e4c1dac29d640f1f3ffd20808cb4bcb`
was validated with a **synthetic literal CycloneDX companion** SHA256
`cfab71f3f004190891760d90d142c1315f45a806de849ac32dc413763bbd559f`.
The recorded aggregate result was 2 total files, 1 measured report digest,
1 source-only ignored empty file, 1 unknown file license, zero packages and
components, REVIEW_REQUIRED, all authority flags false. Its actual raw
reports are not available for repeat replay; actual CycloneDX was not run.
This verifies the observed aggregate shape only, not raw provenance,
actual Phi report shape, or hosted end-to-end acceptance.

The new central projection requires both
`report_digest_verified_files` and `source_only_ignored_empty_files` as exact
nonnegative JSON integer counts, independently bounded by the existing count
validator. The legacy `verified_files` total remains the source coverage
count: it must equal `files` and the sum of the two new counters.
Source-only count <= unknown file licenses <= verified files. Hence any
nonzero source-only count forces REVIEW_REQUIRED with runner exit 2 through
the required unknown-license condition; no redundant, vacuous separate OR
is introduced. No source-only file is represented as report-digest measured
or license-known. Both numeric counters only join the explicit sanitized
whitelist. Exact source/preview/manifest, typed stdout/receipt equality,
digests, image/OCI, existing package/root/scope/unknown/zero-package logic,
fixed diagnostics, authority flags and allowlist/permissions remain unchanged.
No filename, identifier, license expression, raw artifact or additional
authority is published. This is a receipt contract, not completeness,
legal compliance or security PASS.

Independent typed literal oracle exhausts 11,616 worlds: both image modes,
total inventories of two/four files, 11 distinct measured and source-only
labels each (0..5, negative, bool, float, null, missing), unknown counts
0..5, both status and exit choices. Exactly 42 admit, FP/FN 0, 26 source-only
admissions all REVIEW_REQUIRED, 4 scoped-valid admissions, 11,448
`scan_counts` and 126 `scan_status` rejects. Six source mutants independently
exercise bool and float aliasing, nonnegative domain, count partition,
source-only/unknown bound and unknown/total bound. Actual extracted CLI:
10 positive publications including the full synthetic pilot aggregate
shape in both image modes, 40 negatives with exact categorical HOLD and no
success stdout (typed/missing/null/negative, partition and count bounds,
wrong status/exit, stdout-only int aliases). Deliberately supplied synthetic
path marker does not cross the whitelist; all eight authority flags stay
false. The existing 512+512, 8192, 20736 and 3456 worlds, zero-package,
first-party-root, diagnostic and typed-alias controls are retained; the
previous total/source mutant remains independently exercised with consistent
split counters.

Replay:
```sh
python -I -B verification/scancode-hosted/verify.py
python -I -B -O verification/scancode-hosted/verify.py
```
Native Windows CPython3.12.0 normal and optimized both exit0 on the provisional
same-tree candidate (34.81 s combined) and again on this final merged-source
repin (33.71 s combined); outputs identical. Actual extracted gate/scan shell
pass WSL Ubuntu-22.04 `bash -n` each exit0
(no workflow shell execution). No new image pull, scanner invocation, raw
report, hosted execution, dispatch, upload or deploy. Prior receipts above
remain byte-identical. Independent central review and green exact CI are required before any caller change.

Final native exact staged workflow SHA256 `d961d3d76e01c548f248bea8c0ccbc547224ab604afa76c07fb6e388340f13d8`, verifier SHA256 `d935cda3acb69e3c26fd5dc75f89ddd032a1c57620dc4a8f1920b8942ada8d5c`. Staged diff check exit0. Full app CI not executed locally; ordinary central PR CI remains required.
