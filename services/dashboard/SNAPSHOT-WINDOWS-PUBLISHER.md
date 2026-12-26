# One-shot Windows snapshot publisher

This is L3 private-data code. It creates no task, service, credential, store
configuration, deploy, or production registration. Keep fixture-only until
activation, Windows Vault, private storage and phone-identity gates have been
separately verified. Run under the intended normal Windows user, never elevate.
Use the existing repository `.venv\Scripts\python.exe` and locked Node
runtime/dependencies. The executable opens only two specific Windows Credential
Manager entries via the native [WinVaultKeyring](https://github.com/jaraco/keyring/blob/main/keyring/backends/Windows.py)
backend, exact matching record username, no plaintext/env/other-backend fallback:

| service | username | scope |
| --- | --- | --- |
| agentops | dashboard:snapshot-publisher | existing reporting API: device-null, exactly dashboard:read |
| agentops | snapshot-store:writer | separately approved storage write bearer; no storage read |

Do not put keys, source reports, snapshots or private hostnames in source,
shell arguments, transcripts or logs. The only hostname allowed as a local
argument is the operator-approved public-DNS storage endpoint, passed to
`--snapshot-host` as a bare canonical lowercase hostname. Use it only if the
operator permits that hostname to be visible in local process arguments and
command history. Never pass a source hostname or credential there. If the
storage hostname must remain private, keep this publisher fixture-only until
a supported configuration channel is separately approved.

For an approved live run, the writer constructs
only `https://<hostname>/v1/snapshot`. The operator must verify the store
ownership/host and exact PUT path out-of-band before requesting a live run.
The CLI always uses the system-validated TLS peer, no insecure option, proxy
or redirect. It emits one fixed status label, never content or exception
details. A production write remains a separate explicit operator action.

## Source-only validation

After the local API source is independently staged and authorized, this
command reads both actual bounded reports, checks and projects them in memory,
and **does not** retrieve the writer credential or contact storage:

```powershell
node scripts/publish-dashboard-snapshot.mjs --dry-run-source
```

Use `--isolated-source` to explicitly select the separately configured,
dashboard-only loopback service at **127.0.0.1:8789**. Default stays
**127.0.0.1:8787**. The publisher does not start/restart either source; it never
probes alternate ports or falls back from 8789 to 8787. Before source
authorization, run only the offline verification below.

## Explicit single write

The default remains v1 family groups. The optional `--model-names` flag enables
v2 with only the 12 explicitly reviewed catalog model IDs and generic fallback
families. It also works with `--dry-run-source` for source-only validation.
Before any v2 write, separately approve and verify the dual-version Worker and
Vercel reader; see [rollout and rollback](VERCEL-SNAPSHOT.md#opt-in-named-model-rollout-and-rollback).
Do not modify the installed schedule automatically. Leaving the flag absent
preserves v1, including the current production publisher command.

```powershell
node scripts/publish-dashboard-snapshot.mjs --snapshot-host <approved-hostname>
```

Include `--isolated-source` when intended. Only current Vietnam civil month
model grouping/page 1 is read, sequentially. Each read uses a 4.5-second
deadline, bounded bytes and exact schema/window/private no-store checks.
Full input projection is required before reading the writer key. Immediately
before PUT, a fresh UTC-ms publication timestamp is added, canonical bytes
are validated, and the remaining Worker expiration and month/transport
margins are checked. The single 2.5-second PUT sends only aggregate bytes and
the separate storage capability. Arbitrary source report names and input bodies
are never written to files or sent to storage. Independent usage/cost GETs
are not a single DB snapshot; checked mismatch fails closed.

The atomic, empty user-local lock prevents overlapping runs across checkouts
of this CLI on one Windows user/machine. A failed exit or busy run is never
queued or replayed. Any separately approved task must be configured in Task
Scheduler with `IgnoreNew` and without automatic retries or missed-start
catch-up; use one scheduled writer every 30 minutes under the same user.
Every invocation starts a fresh report capture. After a crash, a retained
empty lock fails closed. Remove a stale lock only after independently
confirming this Windows user's publisher is not running. This CLI does not
create or change the task.

`published` means exact 204 no-store receipt from the pinned destination.
`source_validated_no_write` means only the source contract was checked.
`write_unconfirmed` means the request may already have committed even if a
usable response was lost; **do not retry it**, and do not infer the prior
object was preserved. Unavailable/busy and unconfirmed statuses exit
nonzero. This prevents same-machine client overlap, not a global KV
compare-and-swap guarantee. Workers KV is eventual: a read may temporarily
see a previous admitted snapshot; concurrent writers or a server-side late
commit could replace newer bytes with older valid bytes. The cutoff remains
based on the original capture, and the dashboard displays that as-of time.
There is deliberately no racy KV read-before-write and no promise of global
monotonicity or immediate read-after-write.

## Verification

```sh
node verification/private-dashboard/snapshot-publisher-check.mjs
```

Tested on exact base `09917ca90a57fa39ebb00e0c4c362502c5322dac` plus this patch.
PASS: 5,184 bounded mock input histories checked against an independently
written trace oracle (credentials and both ordered reads must precede a
single write, failure never enables a write, dry-run cannot load writer,
write receipt uncertainty is explicit). Six routing/authorization/time
mutants rejected; explicit 8789 positive/busy cases reject fallback, tested
real temporary-file lock with 20 contenders, in-flight overlap refusal,
single non-cooperating timeout, and native private loopback HTTP redirect
and response-body abort. No real credentials/data, remote host, user Vault,
production service, Windows scheduler, or hosted HTTPS PUT was tested by
this verification. The native fixture test is portable Node and does not
require direct access to Windows Vault or a production account.
