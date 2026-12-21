# DeepSeek Harness usage import

`agentops import-dsh` reads committed token usage from local **DeepSeek Harness
(DSH) v4 session logs** into the existing local outbox. It is an offline,
explicitly invoked normalized import. It does not install a DSH plugin or hook
and does not upload anything. A separately owned Windows Task Scheduler task
that repeats the local import every five minutes is available as an opt-in
automatic mode (see below).

The mapping was checked against the installed DeepSeek Harness `0.3.0-rc.4`
Windows Desktop packages: the `TokenUsage` contract, the v4 session event
catalog, the session log reader, and the token-meter turn-usage normalization.
A future DSH format or usage shape needs a new version-pinned review; unknown
shapes stay skipped instead of being guessed.

For the one-command local Web host and one-use phone login QR, see the
[DSH phone QR guide](dsh-phone-qr.md). That command is separate from usage
import and does not install a DSH plugin or hook.

## Prerequisites and commands

1. Initialize the local installation once with `agentops setup --api-url ...`.
2. Register the project whose sessions should be collected with
   `agentops init --slug ... --billing-mode unknown` (or another declared
   billing mode). Only sessions whose recorded `cwd` resolves to a registered
   `.agentops.yaml` are captured. No other project is modified or registered.
3. For compressed session logs, use a Node executable that provides zlib
   Zstandard (`zstdDecompressSync`, Node 22.15 or newer). `node` on `PATH`,
   `AGENTOPS_NODE`, or `--node` selects it. This is the same Node runtime the
   repository already uses for its TypeScript side.

```powershell
# Default root: $DSH_HOME/sessions, or ~/.dsh/sessions without DSH_HOME.
uv run agentops import-dsh --dry-run
uv run agentops import-dsh

# Explicit root or Node executable when the harness is installed elsewhere.
uv run agentops import-dsh --root C:/Users/you/.dsh/sessions
uv run agentops import-dsh --root C:/isolated/sessions --node C:/tools/node.exe
```

`--dry-run` reads and validates sessions and prints counts without writing the
outbox. A real import writes only the local outbox; syncing is a separate
`agentops telemetry sync --once` step that requires configured credentials.
The command never scans the home directory: it reads only the selected sessions
root and only files named `session[.vN].jsonl` or `session[.vN].jsonl.zstd`.

## What is captured

Each DSH `assistant/message` and `assistant/attempt` event becomes one
`model.request.finished` canonical event with `agent_provider=deepseek_harness`
and `source=normalized_import`.

| Canonical field | Source in DSH v4 |
|---|---|
| `native_session_id` | Session header `id` |
| `native_turn_id` | `<turn>.<step>` from the event data |
| `model` | assembled assistant message `source.model`, or the latest request route |
| `model_provider` | exact route mapping: `deepseek-account` / `deepseek-official` -> `deepseek`; `openai` -> `openai`; anything else -> `null` |
| `observed_effort` | latest `request/header` `config.reasoningEffort`; `off` -> `none`, other canonical values preserved, unknown -> `null` |
| `status` | stream `finish` reason: `stop`/`tool-calls`/`max-tokens` -> `completed`, `error` -> `failed`, `aborted` or `interrupted: true` -> `cancelled`, otherwise `unknown` |
| `occurred_at` | event append time (`time`, milliseconds) with `time_source=provider` as source-supplied time |
| `usage` | `data.usage` for `assistant/message`, or the last usage stream chunk for `assistant/attempt` |
| `account_alias`, `billing_mode` | registered project manifest only; absent values stay `null` / `unknown` |
| `config_revision` | nearest registered project's distributed lockfile, as for other capture |

`assistant/attempt` keeps usage reported by failed, retried, cancelled or
stream-error attempts even when no assistant surface message was committed.
`session/title-llm-request` events do not carry usage accounting and are not
invented from text.

### Token accounting

DSH counts are **disjoint**: `inputTokens` is uncached input,
`cacheReadTokens` and `cacheWriteTokens` are separate buckets, and
`outputTokens` is output. `reasoningTokens`, when present, is a subset of
`outputTokens`. Canonical `input_tokens` is the complete prompt, so the importer
uses the same rules as the DSH token meter:

- complete prompt = `inputTokens + cacheReadTokens + cacheWriteTokens`;
- when `totalTokens` is present, complete prompt = `totalTokens - outputTokens`
  and must be at least the known sum; when both cache buckets are present it
  must equal that sum exactly;
- without `totalTokens`, both cache buckets must be present to derive the
  prompt;
- absent optional cache fields remain `null` (unknown), never zero;
- `cached_input_tokens` is `cacheReadTokens`, `cache_write_input_tokens` is
  `cacheWriteTokens`, and `reasoning_output_tokens` is `reasoningTokens`;
- invalid types, negative or oversized counts, inconsistent totals, or
  reasoning greater than output make the usage unknown (`usage: null`).

A known prompt with an unreported cache bucket keeps the bucket unknown. Cost is
not calculated by this importer; central PostgreSQL evaluation still decides
whether a price applies. DeepSeek time-tiered pricing is implemented by
migration 007 and described in
[DeepSeek scheduled pricing](deepseek-scheduled-pricing.md); it is not seeded by
this import and eligible events keep their captured `billing_mode`. On
2026-12-21 the operator confirmed token-billed API usage, the workspace
manifest was changed from `unknown` to `api_metered`, and legacy `unknown`
DeepSeek events were covered by append-only project declarations before an
explicit reprice. See the pricing document for the declaration caveats.

## Privacy boundary

The Node reader necessarily reads the local session log, but its stdout is a
strict allowlist: record type, session ID, sequence, event time, working
directory, turn/step, route/model, observed effort, status, and numeric usage.
Prompts, responses, reasoning text, tool arguments/results, stream text,
attachment data and replay state never cross into Python or the outbox. The
working directory is used transiently for project lookup and is never written
to the event. Diagnostics persist fixed codes only, never exception text.

Sessions are only processed for registered projects. Sessions from unregistered
`cwd` values are skipped and counted as rejected without recording the path.

## Idempotency and forks

`source_record_id` is `<session-id>.<seq>`, the stable DSH log position. The
importer derives `event_id` as a UUIDv5 from a fixed agent-ops URL namespace,
the device ID, session ID, and sequence. This deliberate deterministic
exception to UUIDv4 capture lets a repeated import keep the same wire identity.
A second import of unchanged records reports `events_duplicate` and leaves the
original queued payload and `captured_at` untouched. A changed canonical payload
for the same source record is not overwritten; it is skipped as
`dsh_event_id_conflict`.

A forked DSH session stores its parent's prefix in its own log. The importer
finds the last `session/end-seed` event marked `{ "inherited": true }` and skips
the inherited prefix, so the parent call is not counted again under the child.
A seeded log without that cut marker is skipped rather than risking double
counting. Ordinary sessions are read from sequence zero.

## Automatic polling on Windows (opt-in Task Scheduler task)

The scheduled mode is a separate, owner-account task named
`agent-ops-dsh-<device-id>` with description
`agent-ops managed dsh import <device-id>`. It does not modify or reuse the
existing `agent-ops-sync-<device-id>` task, Codex hooks, or trust settings.
Preview first; installing requires explicit approval and `--no-dry-run`:

```powershell
uv run agentops scheduler install-dsh C:/installed/agentops.exe `
  --sessions-root C:/Users/you/.dsh/sessions `
  --data-dir C:/path/to/initialized/agentops-data `
  --node "C:/Program Files/nodejs/node.exe"

# Apply only after reviewing the preview.
uv run agentops scheduler install-dsh C:/installed/agentops.exe `
  --sessions-root C:/Users/you/.dsh/sessions `
  --data-dir C:/path/to/initialized/agentops-data `
  --node "C:/Program Files/nodejs/node.exe" --no-dry-run

uv run agentops scheduler status-dsh --data-dir C:/path/to/initialized/agentops-data
uv run agentops scheduler uninstall-dsh --data-dir C:/path/to/initialized/agentops-data --no-dry-run
```

The task runs the installed runtime's `pythonw.exe` with
`-m agentops.background` and no console window, every **5 minutes**
(`PT5M`), with `IgnoreNew`, `StartWhenAvailable`, a four-minute execution
limit, current-user `InteractiveToken`, and `LeastPrivilege`. Its argument list
sets `AGENTOPS_DATA_DIR` to the explicit `--data-dir` and runs:

```text
<agentops.exe> import-dsh --root <sessions-root> [--node <node.exe>]
```

All paths must be absolute; the sessions root must exist and the data
directory must already be initialized by `agentops setup` with its
`events.db`. Passing `--node` is recommended for Task Scheduler because its
`PATH` can differ from an interactive shell. The task reads only local session
logs and writes only the local outbox; it performs no network call. Uploading
still requires the separately configured `agentops telemetry sync --once`
task or another explicit sync invocation with credentials. The task runs only
while its owner is logged on, so it is not a service or a logon guarantee.

Preview is the default for install/uninstall. A task with the same name and a
different description is refused as `unowned_task`. The generated XML has no
encoding declaration because Windows Task Scheduler rejects that form when
passed as an in-memory `Register-ScheduledTask -Xml` string. Status reports
`Ready`, `Running`, `not_installed`, or the Task Scheduler state string.

## Limits and diagnostics

Only the DSH v4 JSONL persistence representation is read, compressed with
zstd or raw. Older generations are refused with
`dsh_session_unsupported_version`; migrate them through DSH first. Corrupt,
oversized (over 256 MiB compressed / 512 MiB decompressed), missing-header,
out-of-sequence, or unreadable logs are skipped with a fixed diagnostic code.
The reader has a 120 second per-file timeout and requires Node with zstd for
compressed files (`dsh_node_zstd_unavailable` otherwise).

The command prints JSON counts (`sessions_scanned`, `sessions_skipped`,
`records_seen`, `events_ready`, `events_captured`, `events_duplicate`,
`events_skipped`, `diagnostics`). Scheduled polling can lag by up to five
minutes plus its run time; rerun the command manually to pick up newly
committed events immediately. There is no live DSH plugin/hook and no logon
trigger; installing a DSH plugin or changing global hooks remains a separate,
uninstalled release gate.
