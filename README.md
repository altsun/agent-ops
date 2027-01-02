# agent-ops

[![GitHub Sponsors](https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-ea4aaa?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/altsun)

[Support this project on GitHub Sponsors](https://github.com/sponsors/altsun)

Local implementation of [the specification](docs/agent-ops-implementation-spec.md):
Python capture → durable SQLite/spool → leased HTTP delivery → TypeScript API →
PostgreSQL → versioned decimal cost evaluation → CLI JSON/CSV report.

Cost is part of this working slice. SQLite is only the local outbox; centralized
reports aggregate PostgreSQL data. Production uses a Cloudflare Worker and Neon
HTTP adapter, with the same SQL used by the local TCP adapter.

**Release status:** local synthetic pipeline tested; production not deployed.
Individual CLI and VS Code smoke checks passed capture and delivery in one
installation, not a general compatibility or billing guarantee. Published
fixtures use synthetic usage; scheduler restart/logon and live retries remain
open M2 checks.
The native receiver preserves unknown usage instead of guessing fields. This
version-specific evidence is not a claim of full native support.
Provider attribution is limited to exact OpenAI/DeepSeek model-provider pairs
read from the bounded local Codex `config.toml`; unmatched models remain unknown.
DeepSeek token usage is reported. Its time-tiered API prices are available
through an admin-imported, explicitly activated catalog (migration 007, no
seeded prices). The checked-in snapshot covers 2026-12-05 through 2026-12-31
(Asia/Shanghai); only `api_metered` usage with a provider timestamp or an
operator-attested billing time is estimated. See
[DeepSeek scheduled pricing](docs/deepseek-scheduled-pricing.md).
There is no automatic Codex `collect` workflow. See [compatibility](docs/compatibility.md)
and [test evidence](docs/validation.md). To check one installed Codex session on
demand, see the [opt-in callback probe](docs/codex-callback-probe.md).
DeepSeek Harness v4 session usage can be imported on demand from local logs with
`uv run agentops import-dsh`, or polled every five minutes by an explicitly
installed, separately owned Windows Task Scheduler task created with
`agentops scheduler install-dsh`. There is no installed DSH live plugin/hook.
See the
[DeepSeek Harness import guide](docs/deepseek-harness.md).
To start DSH Web and get a one-use login QR for a phone on the same Wi-Fi, run
`uv run agentops dsh-qr`; keep the window open and press Ctrl+C to stop the
host. The phone lists the Desktop workspaces; Desktop conversations stay
separate. See the [DSH phone QR guide](docs/dsh-phone-qr.md).

Requires Python 3.12+, uv, Node 22.12+, npm and Docker (local PostgreSQL tests).

The trusted-project `.codex/config.toml` uses Windows MXC and selects
`approvals_reviewer = "auto_review"` for eligible requests. It no longer selects
or defines `repo-secrets`, so the project no longer applies the old read-deny
rules for matching environment and credential paths. Keep secrets outside the
workspace or protect them with a separately managed policy; MXC and auto-review
do not replace those rules.

See [Windows GitHub connectivity and config recovery](docs/codex-windows-github.md)
for the fresh-session test and troubleshooting client configuration layers.

To run the local API against your production Neon database without Docker, follow
[local Neon production setup](docs/local-neon-production.md). It uses a separate
ignored env file and OS-keyring device tokens, independent of E2E fixtures.
Desktop installations ultimately need only Python. Development commands below
work in PowerShell; POSIX users can replace environment assignments with `export`.
New contributors should start with the synthetic-data-first
[contributor quickstart](CONTRIBUTING.md), which needs no real telemetry,
cloud credentials, or production data and distinguishes unit/fixture checks
from database and end-to-end checks.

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

This checkout does not ship an active project manifest. Generate your own with
`agentops init`. If you already registered this checkout, preserve that manifest
as a local file before upgrading; do not regenerate its project ID.

Setup creates a random persistent device ID and does not install hooks, schedule
tasks, import historical data or upload events. The test registry has a fixed
fixture device; `test:e2e` configures its isolated client automatically. A random
device needs its own matching registry entry and token (M3 provisioning gate).

Credentials live in the OS keyring under service `agentops` with usernames
`<device-id>:upload` and `<device-id>:report`. Use
`uv run python scripts/local_registry.py` to generate missing machine tokens
and emit a hash-only registry. The script records nonsecret generated-token
provenance in the same trusted keyring (service `agentops-provisioning-v1`).
Existing operational tokens are still read normally by the client; manual
entry or a legacy token without matching generated provenance cannot be
used to issue a new registry. Deliberate rotation/migration is documented in
[Administration and recovery](docs/administration.md).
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
uv run agentops import-dsh --dry-run
uv run agentops import-dsh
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
Event exports and logical database backups contain private telemetry metadata
(such as project and session IDs) even though they omit credentials. On POSIX,
new JSONL files allow access only to their owner. On Windows, choose a folder
whose permissions are restricted to you. Previously created exports are not
changed. Avoid shared folders unless sharing is intentional. / Tệp đã xuất
trước đây không tự đổi quyền; trên Windows hãy chọn thư mục chỉ mình truy cập.

Project tables resolve names from the project registry and retain IDs; names absent
from the registry response are shown as unknown. Token columns use k (1 k = 1,000
tokens), with three decimal places. JSON/CSV keep exact original token counts.

For a browser view of model/project/day, run `uv run agentops dashboard` (synthetic demo).
See the [local dashboard guide](docs/dashboard.md) before opting into real reports.
For PR backlog, observed CI and declared verification evidence, use the offline
[Engineering Intelligence guide](docs/engineering-intelligence.md) and optional
`--engineering-file` dashboard pane.

Measure active human PR review time and rework with the offline
[`agentops review-report` guide](docs/pr-review-metrics.md). It reads an explicit local
sample and does not send telemetry.

Rules/skills distribution is available through `agentops sync <trusted-checkout>`
and `agentops config status/rollback`; preview is the default. See
[configuration](docs/configuration.md) for profiles, pinned revisions and adoption,
[administration](docs/administration.md) for pricing/expenses/budgets, repricing,
credentials and backup/restore, and [native installation](docs/native-installation.md)
for hook/scheduler commands and remaining release gates.

Do not install the receiver globally yet: review [remaining milestones](IMPLEMENTATION_PLAN.md).
See [operations](docs/operations.md), [security](docs/security.md), and
[deployment boundaries](deploy/README.md).

## Contributors

[![Repository contributors](https://contrib.rocks/image?repo=altsun/agent-ops)](https://github.com/altsun/agent-ops/graphs/contributors)

Thanks to the community contributors whose pull requests have been merged:

- [@srtjaideep2010-hash](https://github.com/srtjaideep2010-hash) — configuration profile reference table ([#158](https://github.com/altsun/agent-ops/pull/158)).
