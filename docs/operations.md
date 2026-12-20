# Local operations and recovery

Windows sync tasks use the installed runtime's `pythonw.exe` with
`-m agentops.background` to launch the worker with `CREATE_NO_WINDOW`.
Reinstall an existing owned task to apply the updated action. PowerShell's
`-WindowStyle Hidden` alone can still flash a console at startup. Keep the
installed Python runtime available for the lifetime of the task; worker exit
codes are preserved, and console output is discarded.

2026-11-08 validation: Python suite passed (101 passed, 2 skipped); targeted
Ruff and launcher mypy checks passed. A native `pythonw.exe` synthetic child
returned exit code 7 through the launcher. The existing owner sync task action
was updated and read back; a full scheduled production sync was not triggered.

The opt-in DeepSeek Harness polling task uses the same windowless launcher but a
separate owner task, `agent-ops-dsh-<device-id>`, repeating every five minutes.
The launcher consumes leading `--env NAME=value` overrides (for example
`AGENTOPS_DATA_DIR`) before the exact import command, preserves the inherited
environment otherwise, ignores new instances while one runs, and has a
four-minute execution limit. It only imports local DSH v4 logs into the local
outbox; cloud sync remains a separate step. Preview with
`agentops scheduler install-dsh ...`; apply only with `--no-dry-run` and
explicit owner permission. `scheduler status-dsh --data-dir ...` reports task
state, and uninstall previews by default. See
[the DSH guide](deepseek-harness.md#automatic-polling-on-windows-opt-in-task-scheduler-task).

`agentops setup` initializes the local schema once. Capture does not migrate or
vacuum the DB. Schema v1 uses rollback journal and synchronous=FULL with 50 ms
busy timeout. Contention writes a separate sanitized UUID spool file using the
same event ID, flush/fsync and atomic rename. The worker imports completed JSON
files and deletes only after SQLite commit. Invalid/conflicting spool files are
preserved with `.quarantined` extension; temporary files are never imported.

`agentops status` / `doctor` show local state counts, spool count, SQLite version,
journal mode and fallback warning marker. Native hooks/trust/scheduler remain
explicitly unverified/not installed. Review local_diagnostics for fixed error codes.
If both SQLite and spool cannot be written, capture fails open; data that was never
durably stored may be lost. A minimal warning is attempted, but an entirely full
or inaccessible volume may prevent even that. Do not promise loss-free capture.

Worker claims short transactional per-event leases. HTTP happens outside SQLite
transactions. Expired leases recover after a crash; stable event IDs survive all
retries/splits. Other worker owners cannot ACK someone else's claim. Network/5xx
errors retain pending events, 429 honors bounded numeric Retry-After, 401/403
delay upload and record a credential diagnostic. HTTP 413 splits batches; a single
oversized event quarantines. Invalid ACKs are not trusted; missing IDs remain pending.
Permanent per-event rejects quarantine without deletion. Unacknowledged events
never expire. Numeric Retry-After is currently supported; HTTP-date form falls
back to normal delay. A run has a 45-second loop budget with 20-second request
timeouts; an in-flight final HTTP call may finish after the loop deadline.

M1 keeps ACKed events; automated 30-day retention and backup/export commands are M5.
Use `agentops telemetry backup <new-file>` for a consistent SQLite snapshot
without copying a live database file directly. Choose an output on a local
filesystem that supports hard links; the command publishes the finished copy
without overwriting an existing file. Never synchronize a live database through
OneDrive, a network drive or Git. Preserve a corrupt original for inspection.

Migrations are SQL files with stored checksums and a transactional advisory lock.
Run `npm run db:migrate:local` with explicit DATABASE_URL. A changed applied
migration fails checksum validation. Add new migrations for deployed databases.
No migration seeds prices. The test harness alone imports explicitly synthetic
prices into a dedicated `_test` database after an environment guard.

The SQL event store rejects update/delete; unique event IDs and JSONB envelope
equality classify duplicate versus conflict. Batch ingest and initial evaluation
commit together before API ACK. A lost ACK is safe to replay, not a guarantee that
a restored older database backup contains all previously committed events.

Reports aggregate in PostgreSQL, use `[from,to)`, cap ranges at 366 days, keep
currencies separate and count model request events only. Coverage describes received
events, not all requests made by a device. A null amount is unknown. The current
revision view prevents repricing revisions from being summed together. No actual
expense ledger is fabricated from API-equivalent amounts.

### Cache measurements

`agentops usage` and `agentops cost` include cache reads/writes in table, JSON and
CSV output. `cached_input_tokens` and `cache_write_input_tokens` sum only known
counters; an entirely unknown sum is null. `cache_read_available_events` and
`cache_write_available_events` count requests with the corresponding counter,
including reported zero. `cache_hit_events` counts requests with positive reads.
`cache_read_ratio` is a fraction (displayed as a percentage in tables): known
reads divided by input tokens from requests with both counters available.
`cache_read_input_tokens` exposes that denominator. A zero denominator stays null.
These are received-event measurements, not a guarantee of complete device usage.

The optional wire field `usage.cache_write_input_tokens` accepts a nonnegative
integer or null; omitted fields from older clients remain unknown. Reads plus
writes cannot exceed known input tokens. Native capture retains nonzero writes
and the other usage counters without storing prompt/response content.

Migration `004_cache_usage.sql` makes new ingestion and explicit repricing leave
cost unknown when writes are missing or nonzero. The current price contract has
no write-lifetime/rate fields; no 30-minute or 12-hour rate is guessed. Existing
cost revisions are preserved; migration does not silently reprice old events.
Apply the migration and update API schema validators before updating capture
clients: older APIs reject the new field. Production rollout requires approval.

Codex signed in through ChatGPT Business can use cached input. Codex credit
billing has no separate cache-write charge; API-key usage follows API pricing.
An `api_equivalent` estimate is not a subscription bill or credit calculation.
See [official pricing](https://learn.chatgpt.com/docs/pricing).

For production backup and least-privilege roles follow the M3/M5 gates; portable
JSONL export, pg_dump/restore evidence and large-data benchmarks are not delivered
in M1. No cloud data is automatically deleted or paid plans changed.
