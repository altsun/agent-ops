# Verification evidence (L3, ownership and configuration integrity)

**Scope:** preview wrapper and its approval gate, not application, agent compliance, CodeRabbit service behavior, or the entire upstream repository. Risk L3 was chosen conservatively because an incorrect eligibility decision could lead to a later ownership or configuration overwrite.

## Exact reference

GitHub catalog references read: `8120d42df5ea5e16349d58f809bfcfe329d2da34` (prior) and `4f6957050757cabefcaa8bbd474034783169bade` (upgrade target). The current offline test starts from exact PR #71 HEAD `e52e7082140b1e485a4c70c5f4d43d2cdb242dea` plus this patch, not a hosted CI run. Current main `0044c0f1457eaf9113c54bbddd299eb3337e0c14` uses the exact pinned target-rule blob and unchanged renderer, contract and defaults.
The test reference files were reconstructed from the connected GitHub file reads and checked against their Git blob IDs. Synthetic catalog commit IDs differ from the actual catalog commit by design. Catalog rules/skills other than `core/verification` are synthetic.

| Source | Git blob SHA-1 |
|---|---|
| `src/agentops/catalog.py` | `fec87af371591956482aaab415c9beabdf72445b` |
| `src/agentops/contract.py` | `bd3151a5211d25ba53fa785f0f94158c210140dd` |
| `src/agentops/__init__.py` | `55db7677943e2922ba7d7b9501a1656183dcaddd` |
| `schemas/project-manifest.v1.schema.json` | `710af0be7292ff4a2130acf8c6268dbdaec85340` |
| `catalog/rules/core/verification.md` (prior) | `d12ba2d3c6ab2b36455bc1b624b79ceec27e046b` |
| `catalog/rules/core/verification.md` (target) | `602d23439274c945c731b8397d90ca74af8e62cf` |

## Evidence map

| ID | Invariant | Method/result |
|---|---|---|
| E1 | Preview must use expected catalog and verified rule/renderer, reject dirty sources. | Integration: pinned source and rule blob checks, wrong HEAD and dirty catalog controls PASS. |
| E2 | Preserve real manifest, lock, snapshot, outputs, manual text, manual CodeRabbit config, recovery journal; no apply or adoption. | Real native resolver/distributor with synthetic projects; before/after complete file-tree SHA-256 comparison PASS. CRLF manual prefixes and manifests present. Synthetic CodeRabbit script raises if executed; preview succeeds without executing it. |
| E3 | Respect pins and opt-out, no duplicate rule, report target lock and revision. | Known-answer fixture cases for explicit SHA, symbolic ref, unpinned, explicit include, include+exclude, missing pin resolution, current and revision-only PASS. Independent diff oracle requires exact rule addition and no removed lines; unchanged non-AGENTS ownership hashes verified. |
| E4 | Fail closed on drift, recovery, corrupt/missing lock or snapshot, adoption, local verifier conflict, extra changes and duplicates. | Known-answer fixture cases PASS, including native status and native preview conflict paths. |
| E5 | No eligible candidate may bypass any scope gate. | Exhaustive bounded Boolean model of actual `scope_blockers`, independent singleton-vector oracle, six targeted mutations rejected. PASS. |
| E7 | Clean installed prior section can upgrade, but unrelated managed drift and a prior manual duplicate cannot. | Exact prior/target native rule fixture, three negative cases, independent render-parts oracle and unchanged fixture trees: PASS. |
| E6 | PowerShell invocation and Windows-native filesystem behavior. | PASS on native Windows with PowerShell 7.7.1 and Python 3.12.16 for the preceding `facfb75` preview helper and both harnesses: preview fixtures with the PowerShell entrypoint, unchanged SDDL, synthetic junction rejection, the 87,380-case line oracle, and seven real Git history fixtures. The follow-up harness first hit a read-only `.git` object on Windows in its test-only fault injector; `remove_object` now makes only its temporary object writable before unlinking, then both harnesses exited 0. Real-project inventory: NOT RUN. |

## Executed commands

Linux, Python 3.13.5, existing PyYAML/jsonschema/platformdirs. No dependency installation and no paid API or production calls. The reference source was supplied under a temporary local path.

```text
python -B test_preview.py --reference-catalog /path/to/pr70-catalog --upgrade-reference-catalog /path/to/pr72-catalog
exit 0
```

The harness deliberately runs a mixed-result preview process and requires exit 2; wrong HEAD and dirty catalog controls must return exit 1. All 20 original project classifications and seven target-upgrade classifications matched. `verification-results.txt` preserves the earlier Windows output and appends the current Linux output. SHA256SUMS.txt identifies the delivered artifacts.

Native Windows (PowerShell 7.7.1, Python 3.12.16) also ran the PowerShell entrypoint and both harnesses against local read-only copies of the pinned catalogs:

```powershell
python -I -B .\test_preview.py --reference-catalog <prior> --upgrade-reference-catalog <target> --powershell <pwsh>
python -I -B .\test_review_followup.py --reference-catalog <prior> --upgrade-reference-catalog <target>
```

Both exited 0 on the current preview helper; their output is appended to `verification-results.txt` and `review-followup-71-results.txt`. The first follow-up run on Windows raised `PermissionError` in `remove_object` because Git marks loose objects read-only; the harness now changes only its own temporary fixture file's mode before unlinking. The production helper was unchanged.

## Formal specification and bound

Let the six Boolean inputs to the actual scope gate be `(has_lock, adoption, unrelated, snapshot_missing, manual_duplicate, ownership_changed)`. Under the assumptions that preceding native resolution, drift/recovery checks and path/identity guards have succeeded, a **candidate for human review only** is allowed exactly when the vector is `(True, False, False, False, False, False)`. All other 63 vectors must produce at least one blocker. The actual function was evaluated over all 64 vectors and compared with an independent equality oracle. A mutant ignoring any one guard produces exactly one counterexample, and all six were rejected. This is a finite exhaustive result for the gate, not a proof of the complete script, race-free filesystem behavior or upstream renderer. It does not authorize applying changes.

For the upgrade comparator, assume a validated renderer, verified prior snapshot and exact prior blob, and model the complete section as a before-frame, a rule region and an after-frame. Exhaust the 24 combinations of equality at each frame, prior-rule provenance, and target occurrence count in {zero, one, two}. The only accepting class requires both frames equal, trusted prior bytes and exactly one target occurrence. Includes a positive reachable witness, and mutants skipping frame, provenance, or uniqueness checks have 3, 1, and 1 counterexamples respectively. The separate integration fixture builds both revisions with the native renderer and compares the two frame parts obtained by splitting on the checked-in rule literals. These controls do not prove arbitrary string inputs, Git integrity, concurrency or Windows-native behavior.

## Limits and deferred acceptance

- Windows checks use disposable fixtures. The pinned renderer and distributor bytes are unchanged. Only the data-directory locator is isolated in the synthetic catalog; this does not verify the Windows Known Folder provider, all reparse-point kinds, or real project ACLs. The ASCII harness message also works when stdout uses a legacy Windows code page.
- No full checkout or upstream test suite run. The integration uses four verified renderer/schema blobs and two verified rule blobs, real resolver and contract behavior with a synthetic catalog; it does not establish all real catalog output differences. No real personal project manifests, lock files or local recovery journals were inspected.
- No OS-level network or filesystem sandbox is established by this wrapper. The source, Git, Python and installed packages must be trusted. Run disconnected or in an appropriate sandbox if hard offline enforcement is required. Git network protocols and optional index writes are disabled for preview; the script has no fetch or install command.
- Lock/snapshot hashes are local integrity records, not signed attestations. The wrapper checks observed input/output hashes again and rejects drift, but does not lock editors or promise protection against concurrent adversarial modifications. Do not use concurrently edited project trees for approval.
- Detection of manual duplication is exact-text only, not a semantic assessment of policy conflicts. Native hosted CodeRabbit settings and manual-only behavior are not independently verified; the wrapper never modifies or invokes them.
- Temporary shadow manifests omit project identity, telemetry and agent labels; rules, skills and project reference paths necessary for rendering remain local and are removed with the temporary directory on normal exit. A hard process termination may leave temporary files. Keep optional diff output private.

**Gate:** Synthetic verification passed on native Windows (PowerShell 7.7.1, Python 3.12.16) on this patch, including the PowerShell entrypoint and both follow-up harnesses. The earlier Linux run predates the CodeRabbit follow-up fixes below (current Linux rerun: NOT RUN). Real-project inventory remains NOT RUN. No real synchronization, adoption, rollout, or deployment is authorized.

## Review follow-up

- Exact text compares LF, CRLF and bare CR separators equally, without rewriting manual text. The finite oracle crosses three separators, four text classes and two trust states (24 total); only exact target text or trusted exact prior text is a duplicate. A real preview-entrypoint fixture blocks a bare-CR manual duplicate.
- Verified locked history is modeled in four classes: readable pre-rule tree without the path, exact prior rule blob, different/target rule blob, and unavailable commit. The local Git fixture answers respectively no prior rule, prior text, no prior rule, and a provenance blocker. An unavailable commit with a verified snapshot blocks even when the managed section already equals the baseline; a readable pre-rule tree remains eligible. No Git fetching or application is permitted. This is bounded synthetic evidence for those history classes, not proof of Git integrity or all host/filesystem states.
- Removing bare-CR normalization or collapsing unavailable history into absent rule independently fails the intended fixture assertion. Existing bounded scope and upgrade model controls still pass. The actual Python CLI is exercised with `-I` and without `-B` in the original first-adoption suite, so unchanged fixture trees cover ignored bytecode too.
- Native PowerShell passed on this revision (PowerShell 7.7.1); no real projects, hosted CI, reviewer calls, rollout or deployment were involved.

## CodeRabbit follow-up (2026-12-20)

- `UniqueLoader.flatten_mapping` now validates duplicate explicit keys before PyYAML expands YAML merge keys. A single merge mapping and a merge sequence keep SafeLoader precedence; explicit keys may override a merged key. Duplicate explicit keys (including inside a merged anchor) and non-string keys remain blocked with `duplicate_or_invalid_yaml_key`.
- `digest(path, limit)` reads at most `limit + 1` bytes and returns None when oversized. Manifest and lock hashes use the same 65,536-byte and 16 MiB bounds as `load_manifest`/`read_json`, so hashing cannot read an unbounded file first; the oversized manifest still reaches `configuration_too_large` without being parsed.
- `test_review_followup.py` adds these known-answer checks. On native Windows (Python 3.12.16) it exits 0 with zero line/history mismatches and zero manifest/digest failures; `test_preview.py --powershell` also exits 0 with the PowerShell entrypoint and all fixtures. The previous Linux evidence predates these fixes; Linux was not rerun for this revision.

## Snapshot, PowerShell and legacy replay follow-up

Base: `facfb75bd3d467789f1d74e4b2dcfac6ca42e88e`. Both current harnesses ran on Linux against the pinned fixture catalogs. Native PowerShell for this patch is NOT RUN; preceding Windows receipts remain historical evidence.

- Opt-out removes update intent, not integrity validation. The actual Python CLI matches six independent known-answer rows crossing rule selection and verified, missing or not-applicable snapshot status. Missing locked snapshot blocks even when the rule is explicitly excluded. Healthy and uninitialized opt-outs produce no update/diff. All tests use temporary fixture inputs and keep before/after byte inventories.
- The wrapper sets the native-command preference only in its script scope; Python result codes 0/1/2 remain explicit. The optional native harness crosses these three statuses with both caller preference values, verifies the caller preference after return, and checks actual JSON reports. Without native PowerShell this is an unexecuted regression test, not an acceptance claim.
- Default follow-up checks line/history, YAML and digests. Explicit `--line-history-only` runs exactly the historical line/history clauses and reports the newer checks NOT RUN. The documented exact e52e708 replay must exit 1 for line/history mismatches (not an unrelated API error), while the same selective mode on the current helper exits 0. This is bounded fixture evidence; no user configuration, workflows or production were used.

## Opt-out input recheck follow-up (2026-12-20)

The opted-out branch now calls the same `inputs_unchanged()` check as the normal path before returning `opted_out`: bounded manifest and lock digests, the policy digest and `catalog.config_status(project) == state`. A change after the initial digests therefore blocks with `project_changed_during_preview` instead of returning a stale `opted_out` report. Native Windows rerun on this revision (PowerShell 7.7.1, Python 3.12.16): `test_preview.py --powershell` exit 0 (including the three exit codes with both caller preferences and the opt-out fixture) and `test_review_followup.py` exit 0; Linux was not rerun for this revision.
