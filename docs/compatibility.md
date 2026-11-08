# Compatibility evidence

Checked 2026-11-08, Windows host. Tests do not read Codex credentials or transcripts.

| Surface | Observed version | Hook capability | Trust | Token mapping | Native smoke |
|---|---|---|---|---|---|
| Bundled Codex CLI | `codex-cli 0.164.0-alpha.11.1` | PostModelRequest observed with loopback synthetic provider | invocation-only test bypass | input/cache/output/reasoning observed | isolated synthetic CLI passed; live provider not run |
| VS Code extension directory | `openai.chatgpt-26.1021.22027-win32-x64` | unverified | unknown | unverified | not run |
| WSL / remote / cloud | not inspected | unverified | unknown | unverified | not run |

The CLI executable was found inside that extension directory. This does not prove
which executable/version the active extension frontend uses, or that it invokes
local hooks. No global hook was installed or persistently trusted. An isolated CLI
callback was invoked using a temporary test home and a synthetic loopback provider.

[Official hooks documentation](https://learn.chatgpt.com/docs/hooks), fetched
2026-11-08, describes PostModelRequest for each attempt, nullable token_usage,
common session/cwd fields, model/turn/agent identifiers, diagnostic-only output
and the exact-definition trust review. It does not establish inner token_usage
field names sufficiently for this implementation to claim a verified mapping.

`agentops-capture codex` implements the documented lifecycle allowlist, registered
project lookup, sanitization and local durability. It maps the observed attempt
input/cache/output/reasoning fields; missing values remain null. Malformed usage,
unknown shapes and nonzero cache-write usage remain null. Lifecycle usage is always
null. Attempt ID remains null. It never reads authentication files or
substitutes Stop/session totals. Billing mode comes only from project configuration.
Config revision is read from the nearest registered project's bounded M4 lockfile
when present; otherwise it remains null. It records distributed configuration,
not proof that a skill ran.

`tests/fixtures/event.json` is a **synthetic canonical envelope**, wrapped with
`synthetic=true` metadata. It is not a native payload fixture or compatibility proof.
`agentops-capture canonical-test` is gated to local `environment=test` for pipeline
tests, and is not a production collector or daily collection command.

`tests/fixtures/codex-post-model-request.json` records the allowlisted callback from
the installed CLI with synthetic Responses usage: input 12000, cached input 8000,
output 2500, reasoning output 1000. The callback preserved those totals and subsets;
no subtraction or addition is performed by the mapper. Synthetic metadata is outside
the payload. SHA-256: `c377945bf5414092db2ab9cc2847ca6a66b6098aa84fd54d257fcd2002986c43`.
The CLI used an isolated home, no credentials and a loopback HTTP server. Only
reviewed test hooks were enabled with invocation-only hook-trust bypass. This proves
the native CLI serialization, not live OpenAI accounting or VS Code integration.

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
