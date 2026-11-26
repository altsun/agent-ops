# Multi-device configuration evidence (roadmap PR 3)

This is an offline test/probe, not telemetry, a production rollout, or proof of
physical device identity. There are three distinct evidence levels:

| Level | What is established | What is not established |
|---|---|---|
| Pytest | Independent local Git clones, forced LF/CRLF input, deterministic managed outputs and safety regressions | Windows runtime or installed Codex behavior |
| Distribution probe | The pinned local catalog is rendered and checked on the runtime executing the probe | Codex loading instructions, or two physical devices merely because UUIDs differ |
| Native CLI probe | A trusted installed Codex binary serialized a known instruction chain to a synthetic loopback endpoint | A paid model's compliance, skill invocation, VS Code extension/TUI behavior or live user configuration |

No model inference, API credentials, production database, scheduler, actual user
instructions, or telemetry transport are needed. No Git push or remote clone.

## Run the two-device workflow

Use the same agent-ops script version and a trusted catalog commit reachable from
a local ref in both clones. Use an existing Python 3.12+ environment with
agent-ops installed and Git on PATH. These commands use the activated environment.
With uv, prefix `python` with `uv run --offline --no-sync`.

Prepare once on machine A. Run from the agent-ops checkout. To test the current
local catalog commit, use one of these commands.

**PowerShell**

```powershell
$commit = git rev-parse HEAD
python scripts/probe-multi-device.py prepare --catalog . --commit $commit --plan probe-plan.json
```

**Linux terminal**

```bash
commit=$(git rev-parse HEAD)
python scripts/probe-multi-device.py prepare --catalog . --commit "$commit" --plan probe-plan.json
```

Copy `probe-plan.json` to machine B. The plan pins the full catalog commit
and assigns one synthetic UUID per slot. Both shells use the same collection syntax.

```text
# Machine A
python scripts/probe-multi-device.py collect --plan probe-plan.json --slot a --output probe-a.json

# Machine B
python scripts/probe-multi-device.py collect --plan probe-plan.json --slot b --output probe-b.json
```

Use `--catalog PATH` if the catalog lives outside the current directory. Each
collection verifies that the pinned commit is available locally before running
the distribution probe. Transfer the two bundles and plan to one review machine.

```text
python scripts/probe-multi-device.py compare --plan probe-plan.json probe-a.json probe-b.json
```

By default the bundles record the native step as skipped. For native evidence,
first block external egress at the OS level while keeping loopback enabled.
Then rerun collection on each machine with a new output filename under the
same plan and add both flags. Example executable paths follow.

- PowerShell: `--codex 'C:\path\to\codex.exe' --offline-confirmed`
- Linux: `--codex /path/to/codex --offline-confirmed`

Use a trusted, preinstalled native binary. The flag records the operator's
confirmation. It does not inspect network isolation. The native probe uses
synthetic instructions and loopback responses with hooks and analytics disabled.
It needs no paid inference, real agent configuration changes or production
telemetry. If isolation is unavailable, collect distribution evidence only.

Compare the new bundles when native collection is complete. A skipped step
can coexist with exit 0 for distribution evidence. Require both a successful
comparison and `native_complete: true` for full native acceptance. A failed
native observation or distribution mismatch returns exit 1. Keep failed bundles
for review and use a fresh filename for retries. Record which independently
operated device produced each bundle. Synthetic UUIDs do not verify identity.

The Windows and Ubuntu jobs in [run 45416132690][ci] passed pytest, Ruff and
mypy for PR #8 at `20b5509`. That run predates the orchestration script.
Two independently collected physical-device reports and five observed native
CLI cases on each device remain to be collected.

[ci]: https://github.com/altsun/agent-ops/actions/runs/45416132690

The sections below describe the underlying probes and their evidence contracts.

## 1. Run the offline regression tests

Use an existing Python 3.12+ environment with the repository dependencies installed.
If using uv, use `--offline --no-sync` so the commands do not download dependencies.

```text
uv run --offline --no-sync pytest -q tests/test_catalog.py tests/test_probe_codex_instructions.py tests/test_probe_multi_device.py
```

The existing catalog tests are parametrized across LF and CRLF source checkouts.
A separate test creates two independent Git clones from one synthetic commit,
with distinct filesystem paths and test device UUIDs, isolated recovery roots,
and the same pinned manifest (different input EOL bytes). It compares the complete
resolved snapshot, lock, managed content, actual per-file and per-skill hashes,
manual prefix preservation, no-op resync, and isolation after drift.

The repository's `.gitattributes` already pins LF. The fixture deliberately uses
`* text` without `eol=lf` and configures `core.eol=lf` / `core.eol=crlf` **only in
its temporary Git repositories**. Actual generated managed content stays LF.
Manual prefixes may be CRLF; changing a managed file's newline bytes after sync
is drift under the existing ownership contract. Do not silently normalize it or
adopt it to bypass drift. The existing rollback/recovery tests run with both
source EOL variants, including interruption at the lock write.

CI already has Windows and Ubuntu Python 3.12 jobs. Running the tests in a Linux
container does not constitute evidence that those jobs passed.

## 2. Collect a distribution report on each machine

Use the same version of this patch and the same **full 40-character trusted local
catalog commit SHA** on both machines. Ensure that commit is already present in
both local repositories. The source must be a trusted local Git repository, not
an arbitrary URL. Do not fetch while offline. Give each test machine its own
stable synthetic UUID (not a production device ID). `python -c "import uuid;
print(uuid.uuid4())"` can generate it. Use the same UUID for that machine's native
CLI probe. Keep the IDs separate from real registered devices.

From the patched agent-ops checkout, run on each machine (replace placeholders;
use an existing interpreter with the project installed):

```text
uv run --offline --no-sync python scripts/probe-config-distribution.py probe --catalog . --commit <same-full-sha> --device-id <unique-test-uuid> > distribution.json
```

By default manual instructions use CRLF on Windows and LF elsewhere; optionally
pass `--manual-eol lf` or `--manual-eol crlf`. The probe creates a fresh local Git
clone and a new synthetic project with a fixed project UUID, backend-python
profile, pinned manifest, and isolated test device config/recovery directory.
It re-hashes actual managed content, compares it against the lock and snapshot,
checks no-op resync and manual byte preservation, reports observed source EOLs,
and deletes its temporary fixture. It does not read a registered device config.

Transfer only the two JSON reports to a local review directory; rename them
`distribution-a.json` and `distribution-b.json` to avoid collisions. Use UTF-8
(if using Windows PowerShell 5.1, use `Out-File -Encoding utf8` instead of `>`).

```text
uv run --offline --no-sync python scripts/probe-config-distribution.py compare distribution-a.json distribution-b.json
```

Exit 0 requires both successful reports, distinct test UUIDs and equal project
ID, manifest hash, catalog commit, renderer version, config revision, skill hashes
and managed output hashes. OS, manual EOL and observed checkout EOL are reported
but are not required to match. The comparison does not authenticate reports or
verify physical device identity; the operator must record which test machine
produced each report. It is not a server-side registration check.

## 3. Native Codex instruction discovery without model inference

Official discovery reference:
<https://learn.chatgpt.com/docs/agent-configuration/agents-md>.

**Before invoking the native probe, disconnect external network access or use an
OS-level isolated environment that allows only loopback.** Do not disable
enterprise policies or bypass security controls. If that isolation cannot be
established, stop after step 2. Proxy variables and an isolated home are defense
in depth, not a proof of egress isolation. The script requires an explicit
`--offline-confirmed` flag; it cannot verify the operator's network setup.
Use a trusted, already-installed **native Codex CLI executable** (on Windows, the
actual `codex.exe`, not a package-manager wrapper). Do not install or update it
for this probe while offline. Use a disposable test account/environment if OS
managed settings can enable other integrations. Do not launch the probe in an
active project session.

```text
uv run --offline --no-sync python scripts/probe-codex-instructions.py --codex <native-cli-path> --device-id <same-test-uuid> --offline-confirmed > instructions.json
```

Five new ephemeral CLI invocations use independent temporary CODEX_HOME and Git
project directories, disabled hooks/analytics, no credential environment, no
hook-trust bypass, a read-only sandbox and a loopback Responses endpoint. Only
that endpoint is configured as a model provider, with a synthetic model ID. Its
SSE response contains no inference or tool calls. The receiver extracts only
random synthetic marker labels from model-visible instruction/message fields;
raw prompts, request bodies, personal paths, tokens and Codex stdout/stderr are
not included in the report. All temporary files are removed on normal exit.

The synthetic project-root base file has an agent-ops-style managed marker block.
The native probe does not modify or read the actual project instructions. Expected
chains (each included marker exactly once; all other markers absent):

| Case | CWD | Expected marker order |
|---|---|---|
| root_base | Git root | global base, root base |
| child_base | child | global base, root base, child base |
| child_override | child | global base, root base, child override |
| root_overrides | Git root | global override, root override |
| all_overrides | child | global override, root override, child override |

A root override replaces the root base file (including its managed block), not
only one line. A child override replaces the child base, not earlier global/root
files. Discovery is tested per fresh CLI invocation, not an existing session.
No claims are made for empty/oversized files, fallback filenames or actual
model compliance. Version-specific request shape changes may cause a failed
probe; do not treat no marker or no request as success.

Exit 0 requires all five actual requests in the exact expected order (one per
case), no rejected HTTP requests and successful CLI exits. A timeout, unexpected
route/model, missing, duplicate, excluded or out-of-order marker fails. If a
version is incompatible, keep its report as a discrepancy and investigate
without switching to a live model. Report the exact CLI version, OS, same test
UUID as step 2, and result on each machine. The report records that egress
isolation is operator-confirmed, not independently verified by the script.

## 4. Acceptance and remaining work

- [ ] The offline regression suite passes in both Windows and Ubuntu CI.
- [ ] Both independently collected distribution reports pass comparison and the
  operator records their provenance.
- [ ] Both native CLI reports have `observed: true` in all five cases and their
  UUIDs match their corresponding distribution reports.
- [ ] Any discrepancy is documented; VS Code/actual user instructions and
  model adherence are separately scoped and remain unverified by this probe.

No live model request, production access, global instruction edit, hook install,
or GitHub push is required for these checks. Native CLI and physical-machine
acceptance are pending until the owner executes the procedures above.
