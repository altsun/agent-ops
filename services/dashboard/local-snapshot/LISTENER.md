# Windows loopback snapshot source

This executable is a separate, read-only local listener for the validated
Agent Ops snapshot publisher. It never starts, restarts, proxies, reschedules
or stops the existing application listener on port 8787. The command
only binds **127.0.0.1:8789**, requires that literal Host header and refuses
cross-origin browser requests. Do not add a tunnel, reverse proxy or alternate
bind address.

For the Windows owner account, from this checkout with the existing pinned
dependencies installed:

```powershell
node --import tsx services/dashboard/local-snapshot/listen.ts --source-config "<absolute existing production config file>"
```

The path must point to the already authorized local config. The listener
reads only `ENVIRONMENT` and `DATABASE_URL` from it (ignores other values and
does not fall back to ambient env). It requires a non-test production Neon
PostgreSQL endpoint, a verified TLS hostname, `sslmode=verify-full`, and no
additional URI options. It does not introduce a DB role, use any admin
credential, or handle migrations. If the existing URL carries additional
security requirements the listener cannot verify, startup must fail closed;
do not casually remove such requirements to make it start.

The only API bearer is fetched from the native Windows Vault entry with service
`agentops` and username `dashboard:snapshot-publisher`. The helper reads it
through a private child-process pipe and passes only its SHA-256 fingerprint
to the listener's single-entry registry, bound to exactly `dashboard:read`,
no device. Existing production registry values are not reused or modified.
The raw value is never sent to Vercel or the snapshot store. Missing native
Vault support/entry, invalid value, occupied port, invalid source
configuration, or an unverifiable session fails startup. Do not load the
credential from a CLI argument, application log, file or ambient override.

Only these fixed local GET routes are admitted:

- `/v1/dashboard/usage`
- `/v1/dashboard/costs`

Both require exact start/end for **the current Vietnam calendar month**,
`group_by=model`, `timezone=Asia/Ho_Chi_Minh`, and explicit `page=1`. Usage
requires `metric=api_equivalent` as its selector; costs require
`metric=api_estimate`. Any other metric for that route is denied. Positively
known publisher command-line mode is
`--isolated-source` (`http://127.0.0.1:8789`). Bodies, extra/duplicate query
inputs, other routes, prior months, projects, raw records, health and writes
are denied. The actual Agent Ops handler independently authenticates the
same synthetic/real bearer against that one scoped registry. Its legacy
database method is unavailable in this listener. Responses are private,
no-store. The two requested summaries are independent read transactions, so
concurrent ingestion may require a later fresh publisher run.

There is one PostgreSQL connection maximum, and one **in-flight** report at a
time. Overlap is rejected immediately with 503; the rejection does not get
queued or retried even if the caller disconnects. The driver does not send a PostgreSQL startup `options` parameter
(which Neon poolers can reject); inherited `PGOPTIONS` also blocks startup
rather than changing this contract silently. The verified TLS endpoint and
source DSN remain unchanged. The pool/session default may be read-write.
Before listening, the process leases one connection and proves a pinned
`BEGIN READ ONLY` transaction, verifies the server's
`transaction_read_only=on`, sets a 4-second transaction-local statement
timeout, and rolls back. Every report repeats those first three steps on
the same pinned backend before executing report SQL. Failed proof rolls
back and never falls back to a read-write transaction. Existing query and advisory-slot limits still apply. This is not
a database-role privilege reduction: the process still uses the authorized
source connection and must remain owner-only. Stop/revoke the listener
without restarting port 8787. If the source key changes, restart only this
listener; stale hosted data still expires under the snapshot policy.

## Evidence and limitations

```sh
node --import tsx verification/dashboard-snapshot-source/listener-check.mjs
node --import tsx verification/dashboard-snapshot-source/listener-native.mjs /absolute/path/to/native-postgresql-bin
```

The policy checker uses the actual Agent Ops handler with synthetic
credentials and a fake database; an independent literal calendar/route table
defines allowed results. It exercises method, path, Host, loopback, query,
authorization and a concurrent admission witness, and rejects five targeted
controls. TLS/production configuration checks use dummy strings, not DNS or
network. PostgreSQL verification uses a randomly selected local fixture port
and an owned synthetic cluster; it exercises the actual TCP adapter,
read-only write denial despite a read-write session default, and startup rollback. It does not
activate the Windows executable, read any local Vault or production
configuration, verify the managed Neon endpoint, or establish production
latency/headroom. No general-purpose database writes are tested.

Local candidate receipt: **PASS**, 3,744 modeled authority/route/query/auth
states, six intended negative controls, and a no-queue overlap witness.
Native PostgreSQL 17.12 fixture: two successful guarded reports, server-side
write denial (`25006`), startup-probe rollback into the read-write session default, and guard rejection outside a read-only transaction. Seven independent fault and success traces verify the pinned BEGIN / guard / timeout / report / cleanup order.
No Windows/Vault/Neon acceptance was performed in these offline checks.
