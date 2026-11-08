# Compatibility evidence

Checked 2026-11-08, Windows host. Tests do not read Codex credentials or transcripts.

| Surface | Observed version | Hook capability | Trust | Token mapping | Native smoke |
|---|---|---|---|---|---|
| Bundled Codex CLI | `codex-cli 0.164.0-alpha.11.1` from `codex --version` | unverified on installed binary | unknown | unverified | not run |
| VS Code extension directory | `openai.chatgpt-26.1021.22027-win32-x64` | unverified | unknown | unverified | not run |
| WSL / remote / cloud | not inspected | unverified | unknown | unverified | not run |

The CLI executable was found inside that extension directory. This does not prove
which executable/version the active extension frontend uses, or that it invokes
local hooks. No native hook was installed, trusted or invoked by this implementation.

[Official hooks documentation](https://learn.chatgpt.com/docs/hooks), fetched
2026-11-08, describes PostModelRequest for each attempt, nullable token_usage,
common session/cwd fields, model/turn/agent identifiers, diagnostic-only output
and the exact-definition trust review. It does not establish inner token_usage
field names sufficiently for this implementation to claim a verified mapping.

`agentops-capture codex` implements the documented lifecycle allowlist, registered
project lookup, sanitization and local durability. It leaves usage null and attempt
ID null. It never guesses token field meanings, reads authentication files or
substitutes Stop/session totals. Billing mode comes only from project configuration.
Config revision is read from the nearest registered project's bounded M4 lockfile
when present; otherwise it remains null. It records distributed configuration,
not proof that a skill ran.

`tests/fixtures/event.json` is a **synthetic canonical envelope**, wrapped with
`synthetic=true` metadata. It is not a native payload fixture or compatibility proof.
`agentops-capture canonical-test` is gated to local `environment=test` for pipeline
tests, and is not a production collector or daily collection command.

M2 release procedure: obtain approved CLI and VS Code hook invocation separately;
record exact surface/version/trust, sanitized native callback and SHA-256 checksum;
verify input/cache and output/reasoning subset semantics and delta scope; add a
version-pinned mapper and fixtures, then enable only proven hooks. Verify at least
one actual model request arrives automatically without a collect command. Confirm
paths with spaces/Unicode, fail-open behavior and Windows scheduler under the owner
account. Until then report native collection as unverified, never fully supported.

Runtime evidence: Python 3.12.0 / SQLite 3.42.0; Node 22.23.4 installed locally for
this test session; PostgreSQL 17.4 Docker image. SQLite runtime is also reported by `agentops status`.
Rollback journal + synchronous=FULL is deliberate; no WAL support claim is made.
See [ADR 001](decisions/001-m0-m1-boundaries.md).
