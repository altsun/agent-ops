# Contributing to agent-ops

## Synthetic-data-first quickstart

You can make a first contribution without an existing agent installation,
real telemetry, cloud credentials, provider billing, or production data.
Start with synthetic fixtures, run the smallest check that covers your
change, and say plainly which checks you did not run. AI tools are optional
for human contributors; nothing in this guide requires one.

The pipeline you are exercising is:

```text
Python capture -> durable SQLite/spool outbox -> leased HTTP delivery
-> TypeScript API -> PostgreSQL -> versioned decimal cost evaluation
-> CLI JSON/CSV report
```

SQLite is only the local outbox. Centralized reports aggregate PostgreSQL
data. A synthetic run proves the local contract between those stages; it is
not evidence of real provider billing, native-client compatibility, or a
production deployment. See [compatibility](docs/compatibility.md) and
[test evidence and limitations](docs/validation.md).

Before changing behavior, read the [repository instructions](AGENTS.md),
the [coding rule](catalog/rules/core/coding.md), the
[security rule](catalog/rules/core/security.md), and the
[verification policy](catalog/rules/core/verification.md). Python and
TypeScript changes also follow the
[Python stack rule](catalog/rules/stacks/python.md) and
[TypeScript stack rule](catalog/rules/stacks/typescript.md) respectively.
For branch, commit, and pull-request rules, see the
[Git rule](catalog/rules/core/git.md) — in particular, never force-push.

## Safe defaults: what never to bring

- Do not use real telemetry, prompts, responses, session or device IDs,
  personal paths, credentials, or billing records in a fixture, test,
  screenshot, issue, or pull request. See
  [security and privacy](docs/security.md).
- Do not copy production configuration into a contribution, create secrets,
  install agent hooks or scheduler tasks, collect telemetry, or point a
  test at a production, cloud, or otherwise valued database. The separately
  documented production setup is out of scope for this quickstart.
- Do not change CI, scanner, or reviewer settings, or edit the shared
  rules in `catalog/rules/` or historical receipts in `verification/`,
  as part of an unrelated contribution.
- Keep unknown usage and prices unknown. Never invent a value, or turn a
  missing value into zero, to make a fixture or report look complete.

Synthetic fixtures must be identifiable as synthetic outside the production
envelope — for example, `tests/fixtures/event.json` is a synthetic canonical
envelope wrapped with `synthetic=true` metadata, and the examples under
`docs/examples/` are labelled synthetic. When you add a fixture, use
invented identities, timestamps, usage, and prices, mark it the same way,
and isolate user configuration and client state (for example with a
throwaway `AGENTOPS_DATA_DIR`) so a test can never read your real setup.

## Prerequisites

| You want to run | You need |
| --- | --- |
| Documentation-only change | A text editor; no install, database, or account |
| Python unit/fixture checks | Python 3.12+ and uv |
| TypeScript unit/fixture checks | Node 22.12+ and npm |
| Database integration or end-to-end checks | All of the above, plus Docker for local PostgreSQL |

Docker, a local API server, a registered test client, and the dashboard are
optional local components, not prerequisites for a first contribution.

## Choose the smallest sufficient check

Commands below are the ones already documented in the
[README](README.md). They are shown in PowerShell form; on POSIX shells,
replace the environment assignments with `export` equivalents.

### 1. Documentation only

Check that every relative link and path you touched resolves, and that any
command you quote still matches the README. No dependency install or
database is needed, and a documentation check says nothing about runtime
behavior.

### 2. Python unit and fixture checks (no database)

```powershell
uv sync --locked
uv run ruff check src tests
uv run mypy
uv run pytest -m 'not e2e'
```

This covers Python capture, the SQLite outbox, and fixture/contract checks
without PostgreSQL. It does not prove delivery into PostgreSQL or report
aggregation.

### 3. TypeScript unit and fixture checks (database-free)

For a database-free run, make sure `DATABASE_URL` is **unset** before
running `npm test`. If `DATABASE_URL` is already set in your shell (for
example, left over from step 4 or another project) together with
`ENVIRONMENT=test`, `npm test` will exercise PostgreSQL at that URL
instead of skipping its database tests — so unset it first, and never
leave it pointing at a valued, production, or cloud database.

```powershell
npm ci
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
npm test
npm run build
```

On POSIX shells, use `unset DATABASE_URL` instead of the `Remove-Item`
line.

> **A skipped database check is not a passed database check.** With
> `DATABASE_URL` unset, `npm test` skips its database tests. If you ran
> it that way, report the database tests as **skipped / not run**, never
> as full acceptance. Step 4 is the intended way to exercise PostgreSQL,
> against a disposable local `_test` database.

### 4. Database integration and end-to-end checks (synthetic, test-only)

Only use a dedicated local database whose name ends in `_test`. The
end-to-end run resets that database, so never point it at valued,
production, or cloud data. The values below are the README's local
test-only values, not credentials to reuse anywhere else.

Do not start `deploy/compose.yaml` under its default project name for
this check: that reuses the fixed loopback port `127.0.0.1:55432` and
the shared `agentops_test` volume, so it can collide with another
checkout or reset a database another run is using. Instead, start it
under a unique Compose project name — which namespaces its container,
network, and volume — with a temporary override that replaces the
fixed port with an ephemeral loopback port Docker picks because it is
free. The `!override` tag (Docker Compose 2.24 or newer) is required:
without it, Compose merges the port lists and still binds `55432`.

```powershell
$project = "agentops-test-$PID-$([guid]::NewGuid().ToString('N').Substring(0, 8))"
$override = Join-Path ([IO.Path]::GetTempPath()) "$project.compose.yaml"
@'
services:
  postgres:
    ports: !override
      - "127.0.0.1::5432"
'@ | Set-Content -LiteralPath $override -Encoding utf8
try {
    docker compose -p $project -f deploy/compose.yaml -f $override up -d --wait
    $published = docker compose -p $project -f deploy/compose.yaml -f $override port postgres 5432
    if ($published -notmatch '^127\.0\.0\.1:(\d+)$') {
        throw "Unexpected published address: $published"
    }
    $env:ENVIRONMENT = 'test'
    $env:DATABASE_URL = "postgresql://agentops:local-test-only@127.0.0.1:$($Matches[1])/agentops_test"
    npm run db:migrate:local
    npm test
    npm run test:e2e
} finally {
    docker compose -p $project -f deploy/compose.yaml -f $override down -v --remove-orphans
    Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $override -ErrorAction SilentlyContinue
}
```

The `finally` block always tears the stack down and, with `-v`, deletes
the volume belonging to that unique project, so no test data is left
behind. Only ever run that teardown against the `$project` value this
snippet created — never substitute the default project name. On POSIX
shells, apply the same three ingredients: a unique `-p` project name,
the same `!override` ephemeral-loopback-port file, and a `trap` that
runs `down -v --remove-orphans` and removes the override file.

With `ENVIRONMENT=test` and that `DATABASE_URL` set, `npm test` includes
the PostgreSQL database tests instead of skipping them. `npm run test:e2e`
seeds explicitly synthetic events and prices, runs a loopback HTTP server,
invokes the Python capture and CLI as subprocesses, and tests lost-ACK
replay across the SQLite outbox, API, and PostgreSQL. Those fixtures are
not usage from your machine and are not evidence of real provider billing.

## Optional: synthetic dashboard demo

```powershell
uv run agentops dashboard
```

The default dashboard uses synthetic reports and needs no keyring, API, or
database. Do not add `--live` for a first contribution; that reads real
reports and is never needed to validate a synthetic change. See the
[local dashboard guide](docs/dashboard.md).

Running the local API separately or registering a throwaway test client is
likewise optional and documented in the [README](README.md). It is not
required for any check above, and test-only registry values from the README
must never be used on a public endpoint.

## Report your evidence honestly

In your pull request, following the
[verification policy](catalog/rules/core/verification.md), record:

- the exact commit you tested and the scope of the change;
- each command you ran, its result, and pass/fail/skip counts where the
  tool reports them;
- every relevant check you did **not** run — especially skipped database
  or end-to-end tests — with the reason, labelled not run rather than
  passed;
- which fixtures you used and confirmation that they are synthetic; and
- the limits of the evidence: synthetic results do not establish real
  usage, provider billing, native compatibility, scheduler or live-retry
  behavior, or production readiness.

Keep the change within its requested scope, preserve unrelated work in the
checkout, and stage only the files you reviewed.
