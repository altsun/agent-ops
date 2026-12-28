# Agent-Ops shared verification rollout preview

For the new exact #147 revision, see [the dedicated preview and verification receipt](REVIEWER-REVISION-147.md). The historical instructions below describe the #70/#72 delivery.

Offline, preview-only for first adoption and the exact rule revision from [PR #70](https://github.com/altsun/agent-ops/pull/70) to [PR #72](https://github.com/altsun/agent-ops/pull/72).

- Previous catalog: `8120d42df5ea5e16349d58f809bfcfe329d2da34`, rule blob `d12ba2d3c6ab2b36455bc1b624b79ceec27e046b`.
- Target catalog: `4f6957050757cabefcaa8bbd474034783169bade`, rule blob `602d23439274c945c731b8397d90ca74af8e62cf`.
- References: [PR #70](https://github.com/altsun/agent-ops/pull/70), [configuration](https://github.com/altsun/agent-ops/blob/8120d42df5ea5e16349d58f809bfcfe329d2da34/docs/configuration.md), [resolver](https://github.com/altsun/agent-ops/blob/8120d42df5ea5e16349d58f809bfcfe329d2da34/src/agentops/catalog.py).

## Run on Windows

Requirements: PowerShell 7+, Git already available in PATH, a trusted local Agent-Ops checkout, and an existing trusted Python 3.12+ executable with the project's dependencies already installed (PyYAML, jsonschema, platformdirs). No installation or network fetch is performed by these files. Keep the PS1 and Python helper together, outside the catalog and project roots. Use explicitly selected personal project roots, not a parent directory that includes unrelated work/company repositories. The checkout must already be at the expected commit and clean; the script never checks out, pulls or fetches. The code/schema and verification rule must match the verified upstream blobs; newer incompatible renderer versions require deliberate revalidation.

Example paths only; adjust to your actual directories:

```powershell
$catalog = 'C:\Work\agent-ops'
$projects = @(
    'C:\Work\vibe-cards',
    'C:\Work\relationships',
    'C:\Work\cv-studio',
    'C:\Work\manga-reader'
)
$python = Join-Path $catalog '.venv\Scripts\python.exe'
.\Preview-SharedVerification.ps1 `
    -CatalogPath $catalog `
    -ExpectedCommit '4f6957050757cabefcaa8bbd474034783169bade' `
    -ProjectPath $projects `
    -PythonExe $python
```

Add `-IncludeDiff` for the actual native unified diff in the local JSON output. The default omits diff text. Report paths, slugs, rule names, and optional diff context may be private; keep the output local, sanitize before sharing. The script emits JSON to stdout and does not create report files. You may redirect output to an explicitly chosen location **outside the inspected projects and catalog**. Exit codes: `0` = all inspected projects have no blockers (not permission to apply); `2` = at least one blocked or missing manifest; `1` = global preflight failure. A healthy opted-out project is not a blocker and is not a candidate. An opt-out changes rule selection only; for a locked project, a missing or invalid snapshot still blocks and no update is proposed.

## What the report means

| Status | Meaning |
|---|---|
| `rule_update_preview` | Native preview succeeded; the only changed managed content is addition or upgrade of the exact shared rule; ownership is unchanged. |
| `revision_only_preview` | Managed outputs already match; lock/catalog metadata or explicit pin would change. |
| `already_current` | No rule or revision update indicated. |
| `opted_out` | Explicit `rules.exclude` is respected after integrity checks; no update proposed. |
| `no_manifest` | No `.agentops.yaml`; do not initialize automatically. |
| `blocked` | One or more safety gates failed; inspect `blockers`. A native diff may exist for diagnostic purposes, never for automatic application. |

The report includes manifest and lock SHA-256, profile, ref and local resolved commit where available, includes/excludes, CodeRabbit opt-in, lock revision and owned paths, native status/drift, snapshot integrity, hypothetical pin and lock/snapshot metadata, changed outputs, adoption requirements and unrelated changes. For a stale explicit ref, the script resolves a reduced temporary shadow manifest against the new local catalog, verifies actual project context path safety, and uses the native distributor against the actual project with `dry_run=True, adopt=False`. If there is no hypothetical pin change it compares the shadow resolution with actual project resolution too. No manifest is rewritten. Rule-only scope is determined by comparing the current owned section with a second native resolution that excludes only `core/verification`; differences in other skills, rules, ownership, or CodeRabbit verifier are blocked. For the #70-to-#72 upgrade only, the old rule blob must match the reproducible lock with a verified snapshot. Replacing the single exact rule block in the new render with those old bytes must reconstruct the entire currently owned section. An old manual copy outside the managed section still blocks. Missing old Git history is not fetched or accepted. Existing CRLF/manual text outside managed markers is not rewritten. A same-content unowned file still requires separate adoption. Missing snapshots and recovery journals are blockers. Explicit opt-outs stay opted out. A semantically conflicting project-local rule cannot be inferred from text hashes; human review remains necessary.

The lock metadata preview is not a lock file to copy into a project; actual lock/snapshot generation must remain the responsibility of the native distributor. No CodeRabbit executable is imported or run. No `.coderabbit.yaml`, workflow, hooks, telemetry settings, reviewer requests, or remote service are changed. Its local policy hash is reported, not a claim of hosted policy compliance.

## Approval boundary

**This package has no apply mode.** Review the exact selected project paths, catalog SHA, before manifest/lock hashes, rule-only diff, proposed pin, lock metadata, and all blockers. After explicit approval, any separate application procedure must revalidate all inputs against that preview and use the native sync ownership checks; it must not silently adopt or repair drift, change a project opt-out, overwrite private instructions, or broaden the scope. Do not push, merge, dispatch, deploy or request review under this preview authorization.

## Reproduce synthetic verification

Run with an existing Python environment. The harness copies the pinned renderer and both verified rule blobs into a disposable local Git repository, creates synthetic catalog rules/skills and disposable projects and recovery storage, then exercises the exact resolver and read-only helper. It applies the old/new catalog **only to synthetic fixture setup**. It never edits the reference checkout or real projects. No dependency installs are needed.

```powershell
& $python -I -B .\test_preview.py --reference-catalog $previousCatalog --upgrade-reference-catalog $catalog --powershell (Get-Command pwsh).Source
```

Without `--powershell`, the harness checks the Python helper and real resolver but records PowerShell native acceptance as NOT RUN. See `VERIFICATION.md` and `verification-results.txt` for executed evidence and limits.

Supplemental independent audit of PR #71: see [review follow-up](REVIEW-FOLLOWUP-71.md) and run `test_review_followup.py` with the same two catalog reference arguments.
