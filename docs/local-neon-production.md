# Local API connected to Neon production

The Python CLI buffers events in SQLite and calls the API on 127.0.0.1:8787.
The Node API connects to Neon PostgreSQL over verified TLS using `pg` (TCP).
Docker and a deployed Worker are not needed. This is a live production database:
uploads persist real events. Native capture and scheduler readiness remain M2 gates.

## One-time configuration (PowerShell)

Install Python 3.12+, uv and Node 22.12+, then from the repository root:

```powershell
uv sync --locked
npm ci
npm run schemas:build
Copy-Item .env.production.example .env.production.local
$env:AGENTOPS_DATA_DIR = "$PWD/.local/production-client"
uv run agentops setup --api-url http://127.0.0.1:8787 --environment production --allow-loopback-http
uv run python scripts/local_registry.py
```

The registry script generates random upload/report tokens in the OS keyring for
this device, reuses only matching locally generated provenance, and prints
only their SHA-256 hashes. It does not connect to Neon. Legacy or manually
entered credentials still work for existing normal client reads but cannot
be silently enrolled into a newly emitted registry. See
[Administration and recovery](administration.md) before any deliberate
rotation or migration; no token is automatically rotated. An unavailable keyring is an error; there is no plaintext
fallback. Do not set AGENTOPS_UPLOAD_TOKEN or AGENTOPS_REPORT_TOKEN overrides
unless they match the registry.

Edit the Git-ignored `.env.production.local` locally:

- Set DATABASE_URL to your Neon connection string, using `sslmode=verify-full`.
  Remove other SSL query parameters so certificate verification is unambiguous.
- Replace TOKEN_REGISTRY=[] with the complete single-line JSON array printed above.
- Keep ENVIRONMENT=production. Never use scripts/dev-registry.ts for production.

Keep the restricted runtime connection string in DATABASE_URL. Store the migration
connection string separately in the OS keyring (the command prompts privately):

```powershell
uv run python -m keyring set agentops database:migration
```

`db:migrate:prod` reads that keyring entry through the repository's `.venv` Python; it
requires the same host, port and database as the runtime URL, with verified TLS.
Missing/unavailable keyring credentials stop migration without falling back to the
runtime account. Credentials are never printed or written back to the env file.
Apply schema migrations explicitly, then start the API:

```powershell
npm run db:migrate:prod
npm run api:local:prod
```

Migration applies versioned SQL with checksum verification in a transaction and
does not seed prices or fixtures. Review migrations and your backup before applying
them to an existing database. API startup never migrates automatically.
These commands refuse test environments, `_test` databases, and unverified TLS.
Inherited environment variables take precedence over the env file; use a fresh
terminal so old test settings cannot override the production configuration.

## Client and reports (second terminal)

```powershell
$env:AGENTOPS_DATA_DIR = "$PWD/.local/production-client"
uv run agentops status
uv run agentops doctor
uv run agentops usage --group-by project
uv run agentops cost --metric api-equivalent --group-by model
```

The OS keyring resolves this device's tokens automatically. Register a project
once in the intended project repository with `agentops init`; setup alone does
not capture or upload events. `agentops telemetry sync --once` uploads queued real
events. Missing usage/prices remain unknown; no production prices are fabricated.
The explicit HTTP option permits only loopback; remote API URLs still require HTTPS.
The API binds only to 127.0.0.1. `/healthz` checks the process, not database access;
an authenticated usage report verifies database access after migration.

## E2E stays separate

Use another terminal and the README test commands with ENVIRONMENT=test and a
dedicated `_test` DATABASE_URL. E2E does not load `.env.production.local` and its
seed function refuses other database names/environments. Never rename a production
database to end in `_test`, or run test seed scripts against production.

No Neon connection has been verified merely by adding this configuration. Actual
connectivity and migration results require your private connection string.
