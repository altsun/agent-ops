# Compatibility evidence

Checked 2026-11-08, Windows host. Probe code does not read Codex credentials or
transcripts. The live CLI uses Codex's existing authentication internally.

| Surface | Observed version | Hook capability | Trust | Token mapping | Native smoke |
|---|---|---|---|---|---|
| Bundled Codex CLI | `codex-cli 0.164.0-alpha.11.1` | PostModelRequest observed with synthetic and live providers | existing persistent trust; live run used no bypass | synthetic input/cache/output/reasoning; live input/cache/output matched CLI usage | live `gpt-6.1-sol` capture and automatic central delivery passed |
| VS Code extension | `openai.chatgpt-26.1021.22027-win32-x64` | PostModelRequest observed from a fresh user-driven request | existing trust; configuration unchanged | live input/output recorded; cache/reasoning 0 | live `gpt-6.1-sol` capture and automatic central delivery passed |
| WSL / remote / cloud | not inspected | unverified | unknown | unverified | not run |

The running VS Code extension's app-server uses the executable in that extension
directory. A new user-driven request separately confirmed the VS Code callback.
The isolated synthetic CLI callback used a temporary test home and loopback
provider. A subsequent live CLI request reused the already-installed global hook
and its existing trust; this verification did not install or change hooks/tasks.
Native session `source=vscode` also occurs for Desktop sessions. Attribution checks
must use `originator=codex_vscode` to distinguish the extension from Codex Desktop.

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
the native CLI serialization. The separate live check below covers provider usage;
neither CLI check proves VS Code integration.

Live CLI check: one ephemeral, read-only `gpt-6.1-sol` request completed using
ordinary hook trust, with no trust bypass or manual collect/sync command. Exactly
one callback for that CLI session was captured. Input 21375, cached input 0 and
output 10 matched the CLI's `turn.completed` usage; reasoning output was 0.
The event became locally acknowledged and was read back unchanged from the central
event export. The existing owner-account scheduler reported a successful run.
This verifies this installed CLI/configuration and automatic delivery while the
owner was logged in; it does not prove restart/logon behavior.

Live VS Code check: the user sent a fixed harmless request in a new Codex chat in
the registered project. Metadata identified the fresh session as
originator=codex_vscode, CLI 0.164.0-alpha.11.1. Exactly one completed request event
was captured automatically: gpt-6.1-sol, input 24545, output 11, cached input and
reasoning output both 0. No collect command, trust bypass or configuration change
was used. After the existing task's next scheduled run, the event was acknowledged
locally and read back unchanged from the central event export. No manual sync was
invoked. This confirms automatic collection and delivery for this installed
VS Code version/configuration while the owner is logged in.

M2 release procedure: obtain approved CLI and VS Code hook invocation separately;
record exact surface/version/trust, sanitized native callback and SHA-256 checksum;
verify input/cache and output/reasoning subset semantics and delta scope; add a
version-pinned mapper and fixtures, then enable only proven hooks. Verify at least
one actual model request arrives automatically without a collect command. Confirm
paths with spaces/Unicode, fail-open behavior and scheduler restart/logon behavior.
Report each verified surface separately; do not claim full native support while
the remaining acceptance gates are open.

Runtime evidence: Python 3.12.0 / SQLite 3.42.0; Node 22.23.4 installed locally for
this test session; PostgreSQL 17.4 Docker image. SQLite runtime is also reported by `agentops status`.
Rollback journal + synchronous=FULL is deliberate; no WAL support claim is made.
See [ADR 001](decisions/001-m0-m1-boundaries.md).

## DeepSeek provider attribution (2026-12-04)

The official `PostModelRequest` input exposes the model but not its provider.
Capture therefore reads only the bounded `$CODEX_HOME/config.toml` (or the default
Codex home) and attributes a request only when the observed model exactly matches
a top-level or profile model/provider pair. Supported wire providers are `openai`
and `deepseek`; unmatched or ambiguous pairs remain `null`. The config contents
and path are never added to telemetry, and tests use an isolated `CODEX_HOME`.

DeepSeek usage remains fully collectible. Cost stays `unpriced` because DeepSeek's
official API price has peak/off-peak windows and Chinese-holiday exclusions, which
the current exact, calendar-free price evaluator cannot represent without guessing.
See the official [model-request hook input](https://github.com/openai/codex/blob/70b3bb6d8814ab3f2045238b4ae14c43da99783b/codex-rs/hooks/src/events/model_request.rs)
and [DeepSeek pricing](https://api-docs.deepseek.com/quick_start/pricing/).
