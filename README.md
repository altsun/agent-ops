# agent-ops

Local implementation of [the specification](docs/agent-ops-implementation-spec.md):
Python capture → durable SQLite/spool → leased HTTP delivery → TypeScript API →
PostgreSQL → versioned decimal cost evaluation → CLI JSON/CSV report.

Cost is part of this working slice. SQLite is only the local outbox; centralized
reports aggregate PostgreSQL data. Production uses a Cloudflare Worker and Neon
HTTP adapter, with the same SQL used by the local TCP adapter.

**Release status:** local synthetic pipeline tested; production not deployed.
Live Codex CLI and user-driven VS Code requests passed automatic hook capture and
central delivery using existing hook trust and scheduler configuration. CLI token
counts also matched its reported turn usage. Scheduler restart/logon behavior and
live retries remain open M2 checks.
The native receiver preserves unknown usage instead of guessing fields. This
version-specific evidence is not a claim of full native support.
There is no daily `collect` workflow. See [compatibility](docs/compatibility.md)
and [test evidence](docs/validation.md). To check one installed Codex session on
demand, see the [opt-in callback probe](docs/codex-callback-probe.md).

Requires Python 3.12+, uv, Node 22.12+, npm and Docker (local PostgreSQL tests).

The repository's trusted-project `.codex/config.toml` selects `repo-secrets`, which
denies `.env`, `.env.*`, `*.env` and the listed `credentials` / `.credentials`
filename variants, including matching directories. On Windows it requires MXC;
the legacy unelevated backend cannot enforce denied reads. Restart Codex to load
the configuration. Legacy `sandbox_mode` settings or `--sandbox` override permission
profiles; do not combine them. These rules govern sandboxed commands, not external
connectors or approved commands run outside the sandbox. Glob matches are captured
at process startup, to a maximum depth of 32; start a new process after creating
matching files. Credentials with unrelated filenames are not covered.

The project uses `approvals_reviewer = "auto_review"` for eligible approval
requests. The active approval policy still determines which requests can be
reviewed. Keep `repo-secrets` selected when switching approval modes.

If Codex reports that `[permissions]` is defined without `default_permissions`,
check the configuration used by the affected client. This repository already
selects `repo-secrets`. In a user `config.toml` or a named config profile that
loads a separate `[permissions]` table, put `default_permissions` before the
first TOML table and set it to the intended profile ID for that configuration.
Restart the client after saving the fix.
See [Windows GitHub connectivity and config recovery](docs/codex-windows-github.md)
for the observed DNS failures and the Git conflict recovery procedure.

Run `python scripts/check-codex-permissions.py` from a normal terminal outside any
nested Codex sandbox. It uses an isolated user configuration and a temporary copy
of the repository's permission rules, reads only synthetic fixtures, and verifies
baseline access, denied reads and ordinary read/write controls without network or
agent hooks. A nested executor may fail with `no home dir` or MXC unavailable;
that startup failure is not a passing security check.

To run the local API against your production Neon database without Docker, follow
[local Neon production setup](docs/local-neon-production.md). It uses a separate
ignored env file and OS-keyring device tokens, independent of E2E fixtures.
Desktop installations ultimately need only Python. Development commands below
work in PowerShell; POSIX users can replace environment assignments with `export`.

```powershell
uv sync --locked
npm ci
docker compose -f deploy/compose.yaml up -d --wait
$env:ENVIRONMENT = 'test'
$env:DATABASE_URL = 'postgresql://agentops:local-test-only@127.0.0.1:55432/agentops_test'
npm run db:migrate:local
uv run ruff check src tests
uv run mypy
uv run pytest -m 'not e2e'
npm test
npm run build
npm run test:e2e
```

`npm test` skips database tests when DATABASE_URL/ENVIRONMENT are absent; CI and
the commands above explicitly enable them. `test:e2e` resets only a dedicated
database whose name ends in `_test`; never point it at valued data. It seeds
explicitly synthetic events/prices, runs a loopback HTTP server, invokes Python
capture and CLI subprocesses, and tests lost-ACK replay. Fixtures are not usage
from this machine or evidence of real provider billing.

To run the local API separately (registry below is test-only, publicly known):

```powershell
$env:TOKEN_REGISTRY = (npx tsx scripts/dev-registry.ts)
npm run api:dev
```

For a separate test client, first initialize a throwaway data directory:

```powershell
$env:AGENTOPS_DATA_DIR = "$PWD/.local/client"
uv run agentops setup --api-url http://127.0.0.1:8787 --environment test
uv run agentops init --slug my-project --billing-mode chatgpt_subscription
uv run agentops status
uv run agentops doctor
```

Setup creates a random persistent device ID and does not install hooks, schedule
tasks, import historical data or upload events. The test registry has a fixed
fixture device; `test:e2e` configures its isolated client automatically. A random
device needs its own matching registry entry and token (M3 provisioning gate).

Credentials live in the OS keyring under service `agentops` with usernames
`<device-id>:upload` and `<device-id>:report`. Set them interactively with
`python -m keyring set agentops <device-id>:upload`, and similarly for report.
`AGENTOPS_UPLOAD_TOKEN` / `AGENTOPS_REPORT_TOKEN` are explicit process-local
overrides; no plaintext file fallback is enabled. Device upload tokens cannot
read reports. `projects:register` additionally permits registering a new project.

Set `AGENTOPS_DATA_DIR` explicitly in your shell to reuse a specific client data
directory. The CLI and capture ignore dotenv files in the working directory.
Keep credentials in the keyring.

```powershell
uv run agentops telemetry queue
uv run agentops telemetry sync --once
uv run agentops cost --metric api-equivalent --group-by model --period month
uv run agentops cost --metric api-estimate --from 2026-11-01 --to 2026-12-01 --format csv
uv run agentops usage --group-by project
```

`telemetry sync` is the worker entrypoint for future automatic scheduling and
recovery, not a replacement for automatic capture. Empty queues make no HTTP
requests and do not resolve credentials. Cost date ranges are half-open; CLI
defaults to the current calendar month in `Asia/Ho_Chi_Minh`, converted to UTC.
Amounts and aggregate tokens are strings. `known_amount` is only the priced
portion; null is never silently converted to zero. API-equivalent is a reference
estimate, not subscription expense. Actual expenses and budgets have separate
administrative imports and reports; they are never inferred from token usage.

Usage and cost commands display a readable table by default, including the reporting
range and data coverage. Unknown values remain unknown. Use `--format json` for
scripts or `--format csv` for spreadsheets.
Project tables resolve names from the project registry and retain IDs; names absent
from the registry response are shown as unknown. Token columns use k (1 k = 1,000
tokens), with three decimal places. JSON/CSV keep exact original token counts.

Rules/skills distribution is available through `agentops sync <trusted-checkout>`
and `agentops config status/rollback`; preview is the default. See
[configuration](docs/configuration.md) for profiles, pinned revisions and adoption,
[administration](docs/administration.md) for pricing/expenses/budgets, repricing,
credentials and backup/restore, and [native installation](docs/native-installation.md)
for hook/scheduler commands and remaining release gates.

Do not install the receiver globally yet: review [remaining milestones](IMPLEMENTATION_PLAN.md).
See [operations](docs/operations.md), [security](docs/security.md), and
[deployment boundaries](deploy/README.md).
