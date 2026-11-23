# Security and privacy

Capture reads at most 1 MiB stdin and allowlists canonical metadata. Provider
prompt, response, raw errors, cwd and credentials are never retained in an event.
Unknown envelope fields are rejected in both runtimes. String metadata is bounded
and restricted to label characters, excluding path separators, email syntax and
recognizable credential formats. Use non-sensitive labels. An arbitrary
secret that resembles an ordinary label cannot be identified by its syntax.
Unsafe legacy pending events are quarantined before upload and invalid envelopes
are omitted from API event exports. Existing databases and backups may still
contain legacy metadata.

The receiver never imports the HTTP client, never emits model context, never
returns nonzero for telemetry errors and never trusts project files to set the API
URL, hook executable or machine credentials. It uses registered project identity
and user-declared billing only. All setup/migration work happens outside the hook.

Local user data is outside Git via platformdirs or an explicit test override.
OS keyring is the default credential store. Explicit environment overrides are
supported; no implicit plaintext fallback or Codex auth-file reads. Local SQLite
and spool are not encrypted; protect them with OS account permissions and disk
encryption. They contain sanitized usage metadata, not conversation content.

API enforces body/event limits, schema, device binding and scopes before database
calls. Public health never accesses the database. Invalid/revoked credentials
do not wake Neon. Token hashes are SHA-256 of high-entropy opaque tokens; this is
not a password hashing scheme. Registry keys need 32 random secret bytes in M3
production provisioning. Worker registry and database URL are secret bindings.
Test tokens are deliberately public and must never be used on a public endpoint.

HTTPS is mandatory except loopback local development. Redirects are not followed.
API/transport diagnostics expose fixed error codes, not request bodies, SQL errors,
credentials or exception text. CLI hides traceback locals. Never commit `.env`,
`.dev.vars`, active databases/spool or export archives containing private data.

Remaining production gates: restricted migration/app roles and grants, registry
provisioning/rotation/revocation operations, Neon HTTP conformance, native trust
review and payload verification. M1 is not a production security sign-off.
