# Windows native acceptance evidence kit (AO-001)

**Base:** `altsun/agent-ops` PR #51, `5d6892c436e2e0d2843c4417c08da512acaa9a74`.
This is an additive overlay under `verification/native-acceptance/windows/`.
It does not change the application, existing hooks, scheduler, pricing, CI or
`verification/native-acceptance/check.py`. Read the parent README and
`docs/native-installation.md` first. Native approval is still pending.

## 1. What the kit proves, and what it does not

Four independently collected cases are required: CLI/reboot, CLI/logoff-logon,
VS Code/reboot, VS Code/logoff-logon. Each uses a fresh isolated Codex home,
project, device ID, SQLite outbox and disposable PostgreSQL database.
Two distinct model-request attempts per case are observed independently, with
one effective PostModelRequest receiver and one actual receiver invocation per
attempt. Identical visible payloads are **never** deduplicated. Lifecycle events
are retained and verified too, but are not model-request attempts.

The collector reads actual outbox and SQL rows, uses a suite-local HMAC to match
original IDs across stages, checks real owner logon/boot identity and task XML,
and requires a time-triggered successful Windows task history entry. The local
API proxy can drop an ACK **after** the real SQL-backed API returns a successful
commit response. Automatic retries must keep IDs and SQL usage/cost/revisions
unchanged; the subsequent scheduled run must not create more rows.

`hooks probe` is version evidence only. `hooks plan` previews a candidate in a
private temporary directory; `scheduler plan` and `scheduler status` are read-only
with respect to registrations. The actual task XML and task history are separate
observations. A successful task exit by itself does not prove delivery.

The verifier proves consistency of the bounded evidence format, not the truth of
a human assertion or tamper-proof native attestation. An independent synthetic
provider/receiver trace and effective `/hooks` review are mandatory manual trust
boundaries. This kit does not fabricate those observations, install a hook/task,
launch a Codex request, simulate a Windows reboot, or enable Task Scheduler history.
The local API is a **telemetry** endpoint, not a Codex model-provider simulator.
If an actual CLI or VS Code client cannot use an approved isolated offline model
provider, mark that surface BLOCKED rather than send a real request.

See [offline-provider/README.md](offline-provider/README.md) for the separate,
opt-in synthetic Responses/SSE loopback provider, independent receiver trace,
portable regression and bounded formal checks. For provider-backed acceptance,
run its combined suite gate after the original verifier; missing or ambiguous
native request/callback evidence remains BLOCKED. Fixture results do not
establish native compatibility or replace independent operator review.

## 2. Portable verification (can run without Windows, network or dependencies)

Copy this folder to the same relative path of the pinned checkout, or run the
following in this folder directly. Python 3.12+ standard library is sufficient.

```powershell
python test_acceptance.py
python formal.py
python fixture.py .\synthetic-evidence
python verify.py .\synthetic-evidence\cli-reboot.json `
  .\synthetic-evidence\cli-logon.json `
  .\synthetic-evidence\vscode-reboot.json `
  .\synthetic-evidence\vscode-logon.json
```

The fixture generator refuses an existing destination. Every JSON has a matching
`.sha256` sidecar. Expected result: `FIXTURE_PASS_NOT_NATIVE`, `native_attested: false`.
No real Windows client, Task Scheduler or PostgreSQL is involved in these fixture
results. The portable test uses real temporary SQLite for projection and mocked
SQL subprocess output; it is not a PostgreSQL integration test.

In the pinned repo, separately rerun the existing #51 checks when dependencies
and a dedicated local PostgreSQL are available:

```powershell
.\.venv\Scripts\python.exe verification/native-acceptance/check.py
.\.venv\Scripts\python.exe -m pytest -m "not e2e" tests/test_native_acceptance.py tests/test_codex_callback_replay.py tests/test_recovery.py tests/test_scheduler.py
# npm run test:e2e ONLY with disposable loopback DB ending in _test and ENVIRONMENT=test.
```

## 3. Native prerequisites (operator approval required)

- An approved disposable Windows account or VM, with an interactive owner session.
  Do not run under the normal user account, with a real Codex home, or with real
  provider credentials. Network egress to real providers must be blocked outside
  the collector; verify the offline simulator and actual client compatibility.
- Checkout pinned HEAD with tracked files unchanged; overlay is untracked/new.
  Preinstall the exact editable Python package in `.venv` with the Windows
  `agentops.exe`, `agentops-capture.exe`, `python.exe`, `pythonw.exe` launchers.
  Install dependencies offline only if already cached and approved. The kit never
  calls `uv run`, package installers or Git network commands.
- Node and repo dependencies already available; `npm run schemas:build` in the
  pinned checkout if needed, offline. Local PostgreSQL and `psql.exe` available on
  trusted PATH. Use a dedicated local database such as `agentops_cli_reboot_test`
  and a synthetic DB role; do not use a local tunnel to a remote database.
- Task Scheduler Operational log already enabled and readable. Collector never
  enables it. If Windows emits different history XML or lacks correlated events
  107 (time trigger), 100, 201 and 102, this strict gate blocks; inspect locally
  and adapt with regression tests before accepting, not by bypassing history.
- Create the approved private layout below outside the checkout. The collector
  rejects reparse points/junctions, broad allow ACEs and foreign ACL owners. It
  does not change ACLs. Only the selected account, SYSTEM and local Administrators
  may have allow ACEs. Review ACLs using the approved account before starting.

```
SuiteRoot\
  private\                     # suite.key generated locally, never export
  cli-reboot\
    private\                   # state.json, transient plans, collector.lock
    data\                      # isolated config.json, events.db
    codex-home\                # test-only config.toml/hooks.json
    project\                   # test-only .agentops.yaml and harmless fixture
    attempt1.json              # manual sanitized observation, NOT exported raw
    attempt2.json
    operator-review.json
  cli-logon\                   # same layout, separate device/database
  vscode-reboot\
  vscode-logon\
```

For each case use a new data root and fresh database; never clone the existing
user's `config.json` or `events.db`. A human operator may prepare the isolated
root using the existing local `setup` and `init` commands, after verifying the
paths; these commands create test configuration but do not register hooks/tasks.
For example, from the pinned checkout (illustrative paths/ports, choose yours):

```powershell
$repo = (Get-Location).Path
$kit = Join-Path $repo 'verification\native-acceptance\windows'
$suite = 'C:\isolated-agentops-suite'
$case = Join-Path $suite 'cli-reboot'
$env:AGENTOPS_DATA_DIR = Join-Path $case 'data'
$env:CODEX_HOME = Join-Path $case 'codex-home'
& "$repo\.venv\Scripts\agentops.exe" setup --api-url http://127.0.0.1:18781 --environment test
Push-Location (Join-Path $case 'project')
& "$repo\.venv\Scripts\agentops.exe" init --slug native-test --billing-mode api_metered
Pop-Location
```

Prepare each **empty**, already-created local database by manually running the
following script. It verifies the pinned checkout, loopback database identity,
`agentops_*_test` name, empty public schema, `test` config and explicit approval.
It runs the existing `migrate()` and inserts one sample price; it never calls the
existing destructive fixture `seed()`/`TRUNCATE`. This is the only preparation
mode that writes SQL. No actual preparation was executed in this delivery.

```powershell
# Set only an explicitly created synthetic DB password, if the local role needs it.
# $env:AGENTOPS_NATIVE_TEST_PGPASSWORD = <synthetic password>
node --import tsx "$kit\serve-test.ts" prepare "$case" agentops_cli_reboot_test synthetic_user 5432 --confirm-disposable
```

The owner-account task requires the test root and test token to be available to
its *actual process after logon*. A `$env:` variable in one PowerShell window is
not evidence of the scheduled process's environment. Review the dedicated test
account's persistent environment or test-only credential storage manually, and
check the task points to the pinned installed launcher. Use only the existing
synthetic upload token `synthetic-upload-token`, no production credential.
The kit does not set any persistent environment variable, change keyrings or
register a task. The normal user's global configuration is out of scope.

## 4. Collect one case

The PowerShell entry point always uses the pinned checkout's preinstalled venv.
Example common arguments for CLI/reboot, after the above setup:

```powershell
$common = @{
  SuiteRoot=$suite; Surface='cli'; Recovery='reboot'
  CodexExe='C:\isolated-tools\codex.exe'
  Database='agentops_cli_reboot_test'; PgUser='synthetic_user'; PgPort=5432
  ConfirmIsolated=$true
}
& "$kit\Collect-Windows.ps1" @common -Phase plan
```

For VS Code use `Surface='vscode'`, its actual Codex backend executable,
`CodeExe='C:\isolated-tools\Code.exe'`, and `ExtensionManifest` pointing to the
selected `openai.chatgpt` extension's local `package.json`. The host product
version and extension manifest version are observed separately from the Codex
backend probe. If native versions cannot be resolved, the gate blocks. Neither
opening VS Code nor sending a prompt is part of this collector.

Do these phases in order. Maintain the same case arguments through reboot;
recreate only the local PowerShell variables after logon. Take snapshots at least
one second apart. Do not start the telemetry endpoint before `offline_after`.

| Phase | Action/evidence |
|---|---|
| `plan` | Selected hooks file/config fingerprints, hook candidate, task candidate, task absent; empty SQLite/SQL. |
| `baseline` | Only after separate, explicit approval of rehearsal registration and effective native `/hooks` review; actual owner task matches plan, queue/SQL empty. This kit does not install anything. |
| `attempt1` | Actual selected client runs exactly one harmless **offline** synthetic model request, independently traced. Capture snapshot with `-Observation "$case\attempt1.json"`. |
| `attempt2` | A second independent request. Capture with `-Observation "$case\attempt2.json"`. |
| `backlog` | Close the test session so lifecycle callbacks finish. Persisted queue nonempty; SQL empty. Stop generating requests. |
| `offline_after` | Operator manually performs real reboot or logoff/logon, according to case. API remains stopped. Capture new boot/logon identity and same queued IDs; SQL still empty. |
| `committed_unacked` | Start local API in **drop-ack** mode. Let actual task run on its own. All IDs committed in SQL, still unacked in SQLite, attempt counters increased; history confirms time trigger. |
| `recovered` | Stop drop-ACK server manually, start **normal** mode on same loopback port/DB. Let task retry on its own. Same IDs acked; SQL/usage/cost/revisions unchanged. |
| `settled` | Wait for a further automatic time-triggered successful task run. No extra IDs, rows or cost. |
| `cleanup` | Operator manually removes only approved rehearsal registration and restores selected test hook/config files. Task absent, selected hook/config fingerprints match `plan`, SQLite/SQL evidence remains unchanged until export. Supply `-OperatorReview "$case\operator-review.json"`. |

For regular phases:

```powershell
& "$kit\Collect-Windows.ps1" @common -Phase baseline
& "$kit\Collect-Windows.ps1" @common -Phase attempt1 -Observation "$case\attempt1.json"
& "$kit\Collect-Windows.ps1" @common -Phase attempt2 -Observation "$case\attempt2.json"
& "$kit\Collect-Windows.ps1" @common -Phase backlog
# Reboot or logoff/logon manually, recreate $common, then:
& "$kit\Collect-Windows.ps1" @common -Phase offline_after
```

In a separate terminal in the pinned repo, after `offline_after`:

```powershell
node --import tsx "$kit\serve-test.ts" drop-ack "$case" agentops_cli_reboot_test synthetic_user 5432 --confirm-disposable
```

When the process reports `COMMITTED_ACK_DROPPED` and the scheduled run completes,
run `-Phase committed_unacked`. The proxy only closes the socket when the real
API has returned accepted/duplicate results, never fabricates SQL or a success ACK.
Stop it with Ctrl+C, then run:

```powershell
node --import tsx "$kit\serve-test.ts" normal "$case" agentops_cli_reboot_test synthetic_user 5432 --confirm-disposable
```

Let the real task fire; run `-Phase recovered` and then `-Phase settled` after
another successful time-triggered run. A `wait_for_*` blocker means the snapshot
was not appended: retry the same read-only phase after the task completes.
Backoff can exceed five minutes; elapsed time is observed, not promised.
Do NOT call `agentops telemetry sync`, run the scheduled task manually, manually
insert events, edit outbox state, or replace IDs. Those invalidate native evidence.

```powershell
# After separately approved operator cleanup, not by this script:
& "$kit\Collect-Windows.ps1" @common -Phase cleanup -OperatorReview "$case\operator-review.json"
```

On success, only `evidence.json` and `evidence.sha256` are shareable. Repeat with
three other cases, each with unique device/database. A blocker leaves private state;
if final verification fails, `blocked.json` holds a fixed reason code instead of
exporting the invalid record. A partial or blocked case is not a pass. A leftover
`collector.lock` after crash must be reviewed locally before removing it; never
remove a live lock. Do not run collectors concurrently or alter state manually.

### Independent observation and cost mapping

Copy `attempt.template.json` to each isolated case's `attempt1.json` and
`attempt2.json`. The defaults deliberately fail. Record only counts and token
numbers from the independently observed synthetic attempt and receiver trace;
never copy raw callback, prompt, response, client logs, path, identity or headers.
Count effective **PostModelRequest** handlers across global/user/project/inline
sources, including wrappers and trusted handlers. Inspect actual `/hooks` for the
specific client and compare a local independent process/receiver trace, not merely
SQLite rows. Unknown or ambiguous registration/attempt identity must stay unknown
and block acceptance; never infer count from token equality or timestamps.

`expected_usage` contains all five fields (nullable) and `semantics: attempt_delta`,
`quality: reported`. Input/output must be independently known to certify mapping;
unknown subfields remain JSON null. Validate cache/reasoning subsets. For the
example-only `synthetic-model`, provider `openai`, input 12000, cache read 8000,
output 2500, cache write 0, the expected USD amount is `0.029600000000`.
The sample rate is 2/0.2/8 per million input/cache/output; reasoning is a subset
of output. If cache write is null, HEAD's pricing logic yields `insufficient_usage`
with null amount. If no applicable example price, record the independently
expected unpriced/unsupported result, not zero. Never claim actual subscription
cost. An amount must be a string with at most 12 decimal places; use `null` for
non-priced states. SQL rows are queried read-only, actual token columns are checked
against the envelope, and price records must be examples if priced.

`operator-review.template.json` is a manual checklist with false defaults.
Set a flag true only with the independently reviewed evidence. Automated collector
cannot authenticate a handwritten assertion; checksums are corruption detection,
not signatures. For stronger assurance, a reviewer should observe the ceremony
or sign the sanitized result with a separately trusted mechanism.

## 5. Verify the four exported native cases offline

```powershell
python "$kit\verify.py" "$suite\cli-reboot\evidence.json" `
  "$suite\cli-logon\evidence.json" "$suite\vscode-reboot\evidence.json" `
  "$suite\vscode-logon\evidence.json"
```

Exit 0 means structural and bounded invariant checks pass. Result is
`NATIVE_EVIDENCE_CONSISTENT_REVIEW_REQUIRED`, not an authenticated native PASS.
`native_attested` remains false. A human reviewer must separately approve actual
client/trace, isolation, scheduler environment, and cleanup. Fixture files use a
reserved fixture version and origin; changing only `origin` is rejected. A malicious
party can fabricate a whole JSON/checksum pair, so origin is not cryptographically
proved. Missing, inconsistent, or mixed-origin cases return exit 1.

Privacy: strict allowlist schema and value domains; HMAC-SHA256 over original UUIDs
and boot/logon identifiers, shared only within the suite; no raw device/session/
account IDs, machine names, usernames, paths, credentials, model strings, prompts,
responses, task names, raw event logs, or SQL connection strings exported. Relative
wall-clock seconds are deliberately included for the test timeline, not a precise
logon/connection-restoration timestamp. Recovery duration is an upper bound from
the `offline_after` observation to `recovered`, not an SLA. Do not share the suite
key, private state, source databases or transient plan files. Manually delete all
approved disposable test artifacts after evidence export and review; the collector
never deletes real configurations or test databases.

## 6. Verification delivered with this overlay

- `test_acceptance.py`: 7 portable tests, 34 targeted negative controls; real
  SQLite projection with private markers, SQL boundary mock, checksums and
  strict schema. No native fixture was relabelled as real evidence.
- `formal.py`: bounded model, 44 states, 52 transitions, 4 drained terminal states;
  all states can reach a drained terminal when failures stop. Rejects early ACK,
  loss of persisted ID on reboot, and double SQL contribution.
- 16,384 exhaustive gate vectors (12 independent faults × four case classes,
  i.e. 4 × 2^12); 4 valid fixture baselines, 16,380 rejected. This verifies a
  finite domain of the actual offline verifier, not arbitrary concurrency,
  arbitrary malformed input, OS scheduler implementation, or liveness latency.

Execution environment for the supplied results: Linux, Python 3.13.5, Node 22.16.0.
Python compile and TypeScript syntax check passed. PowerShell parsing/execution,
full TypeScript typecheck against repo dependencies, real PostgreSQL migration/API,
actual Codex CLI and VS Code, native reboot/logon, and native task history were
**not executed**. Existing #51 PostgreSQL tests are prior PR evidence, not a new
run here. No production access, paid API, hook/task installation, push or merge.

### Task verdict isolation

`python verification/native-acceptance/windows/formal.py` checks that the exported
Task XML verdict does not use PowerShell's automatic `$Matches` variable and
checks eight bounded XML/history combinations. The old alias is rejected;
a successful history regex cannot turn XML drift into a match. This verifies
source structure and a bounded model, not an actual Windows task or logon.

Cleanup validates evidence before storing the final checkpoint. If writing either
export file is interrupted, repeat the cleanup command with the same operator
review. Identical files are not rewritten; conflicting files stop the export.
Consumers must verify the checksum. Portable tests interrupt each write, test
retry and reject conflicting bytes; this is not a native Windows crash test.

Attempt observations use the same validator at collection and final verification.
Invalid input does not advance the checkpoint. While the API is offline, an
attempt snapshot cannot show a local ACK. The finite checker exercises 40
attempt vectors using the real parser and verifier; portable regression tests
reject the unfilled template and early ACKs in both attempt phases.

Both capture and final verification now use the same attempt-prefix matcher:
exactly one new request event, matching independent usage, with unchanged
prior events and no offline ACK. A mismatch leaves the attempt checkpoint
untouched. The bounded verifier explores 36 stage/count/usage/state vectors.
