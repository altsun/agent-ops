# Verification evidence (L3, ownership and configuration integrity)

**Scope:** preview wrapper and its approval gate, not application, agent compliance, CodeRabbit service behavior, or the entire upstream repository. Risk L3 was chosen conservatively because an incorrect eligibility decision could lead to a later ownership or configuration overwrite.

## Exact reference

GitHub catalog HEAD read: `8120d42df5ea5e16349d58f809bfcfe329d2da34`.
The test reference files were reconstructed from the connected GitHub file reads and checked against their Git blob IDs. Synthetic catalog commit IDs differ from the actual catalog commit by design. Catalog rules/skills other than `core/verification` are synthetic.

| Source | Git blob SHA-1 |
|---|---|
| `src/agentops/catalog.py` | `fec87af371591956482aaab415c9beabdf72445b` |
| `src/agentops/contract.py` | `bd3151a5211d25ba53fa785f0f94158c210140dd` |
| `src/agentops/__init__.py` | `55db7677943e2922ba7d7b9501a1656183dcaddd` |
| `schemas/project-manifest.v1.schema.json` | `710af0be7292ff4a2130acf8c6268dbdaec85340` |
| `catalog/rules/core/verification.md` | `d12ba2d3c6ab2b36455bc1b624b79ceec27e046b` |

## Evidence map

| ID | Invariant | Method/result |
|---|---|---|
| E1 | Preview must use expected catalog and verified rule/renderer, reject dirty sources. | Integration: five blob checks, wrong HEAD and dirty catalog controls PASS. |
| E2 | Preserve real manifest, lock, snapshot, outputs, manual text, manual CodeRabbit config, recovery journal; no apply or adoption. | Real native resolver/distributor with synthetic projects; before/after complete file-tree SHA-256 comparison PASS. CRLF manual prefixes and manifests present. Synthetic CodeRabbit script raises if executed; preview succeeds without executing it. |
| E3 | Respect pins and opt-out, no duplicate rule, report target lock and revision. | Known-answer fixture cases for explicit SHA, symbolic ref, unpinned, explicit include, include+exclude, missing pin resolution, current and revision-only PASS. Independent diff oracle requires exact rule addition and no removed lines; unchanged non-AGENTS ownership hashes verified. |
| E4 | Fail closed on drift, recovery, corrupt/missing lock or snapshot, adoption, local verifier conflict, extra changes and duplicates. | Known-answer fixture cases PASS, including native status and native preview conflict paths. |
| E5 | No eligible candidate may bypass any scope gate. | Exhaustive bounded Boolean model of actual `scope_blockers`, independent singleton-vector oracle, six targeted mutations rejected. PASS. |
| E6 | PowerShell invocation and Windows-native filesystem behavior. | NOT RUN: no pwsh in execution environment. Native Windows ACL, junction/reparse and symlink handling remain unaccepted. The harness supports PowerShell entrypoint testing with `--powershell`. |

## Executed commands

Linux, Python 3.13.5, existing PyYAML/jsonschema/platformdirs. No dependency installation and no paid API or production calls. The reference source was supplied under a temporary local path.

```text
python -I -B test_preview.py --reference-catalog /tmp/ao-fixture-source
exit 0
```

The harness deliberately runs a mixed-result preview process and requires exit 2; wrong HEAD and dirty catalog controls must return exit 1. All 20 expected project classifications matched. `verification-results.txt` is the actual stdout of the final test invocation, not a prediction. SHA256SUMS.txt identifies the delivered artifacts.

## Formal specification and bound

Let the six Boolean inputs to the actual scope gate be `(has_lock, adoption, unrelated, snapshot_missing, manual_duplicate, ownership_changed)`. Under the assumptions that preceding native resolution, drift/recovery checks and path/identity guards have succeeded, a **candidate for human review only** is allowed exactly when the vector is `(True, False, False, False, False, False)`. All other 63 vectors must produce at least one blocker. The actual function was evaluated over all 64 vectors and compared with an independent equality oracle. A mutant ignoring any one guard produces exactly one counterexample, and all six were rejected. This is a finite exhaustive result for the gate, not a proof of the complete script, race-free filesystem behavior or upstream renderer. It does not authorize applying changes.

## Limits and deferred acceptance

- No native PowerShell/Windows runtime in this environment. Windows-specific reparse point and ACL behavior, invocation from PowerShell 7, and real project paths are not verified.
- No full checkout or upstream test suite run. The integration uses five verified upstream blobs, real resolver and contract behavior with a synthetic catalog; it does not establish all real catalog output differences. No real personal project manifests, lock files or local recovery journals were inspected.
- No OS-level network or filesystem sandbox is established by this wrapper. The source, Git, Python and installed packages must be trusted. Run disconnected or in an appropriate sandbox if hard offline enforcement is required. Git network protocols and optional index writes are disabled for preview; the script has no fetch or install command.
- Lock/snapshot hashes are local integrity records, not signed attestations. The wrapper checks observed input/output hashes again and rejects drift, but does not lock editors or promise protection against concurrent adversarial modifications. Do not use concurrently edited project trees for approval.
- Detection of manual duplication is exact-text only, not a semantic assessment of policy conflicts. Native hosted CodeRabbit settings and manual-only behavior are not independently verified; the wrapper never modifies or invokes them.
- Temporary shadow manifests omit project identity, telemetry and agent labels; rules, skills and project reference paths necessary for rendering remain local and are removed with the temporary directory on normal exit. A hard process termination may leave temporary files. Keep optional diff output private.

**Gate:** Native PowerShell and real-project inventory remain NOT RUN. No apply readiness is asserted, no application/push/merge/deploy was performed.
