# Native Codex acceptance probe (2026-12-20)

Baseline: `altsun/agent-ops@efa08a53532a111e6e8fca77e8eb4af3177b5c85`
(PR #66 merged). This probe used only a loopback synthetic Responses API and
OTLP/JSON collector. It made no real provider request, used no production
data or credentials, and did not change the default user Codex home, its
hooks, or its trust state. The temporary harness and synthetic payloads
remain local under the gitignored `.local/prototype-acceptance/` directory.

## Versions and isolation

- Windows 10.0.26300 x64; Python 3.12.0.
- Standalone Codex CLI 0.167.0
  (`%LOCALAPPDATA%\Programs\OpenAI\Codex\bin\codex.exe`).
- VS Code extension 26.1209.41427, whose bundled `codex.exe` reports
  `codex-cli 0.177.4`.
- Each probe used its own `CODEX_HOME` and `AGENTOPS_DATA_DIR`. The prototype
  was installed from an isolated local marketplace with
  `codex plugin marketplace add` and `codex plugin add`, which reported
  version 0.0.1 and enabled the plugin.
- Synthetic model provider `deepseek` pointed at
  `http://127.0.0.1:45678/v1`, with `wire_api = "responses"` and
  `requires_openai_auth = false`. The loopback server always returned
  synthetic usage 12000 input, 8000 cached input, 0 cache write, 2500 output
  and 1000 reasoning output.
- OTLP `exporter`, `trace_exporter` and `metrics_exporter` used `otlp-http`
  with `protocol = "json"` and loopback endpoints. Requests, traces, logs
  and metrics were captured locally.
- Hook trust in the isolated 0.177.4 home was written with the native
  app-server `hooks/list` plus `config/batchWrite` flow after reviewing the
  exact hashes. No `/hooks` TUI review was exercised.

## Plugin loading and PostModelRequest

Codex 0.177.4 `hooks/list` returned both plugin hooks as `untrusted` with
their current hashes. After the isolated trust state was written, both
showed `trusted`.

- `codex exec` without `--dangerously-bypass-hook-trust` invoked the plugin
  `PostModelRequest` command `agentops-capture.exe codex`.
- The stored event matched the synthetic response: semantic
  `attempt_delta`, input 12000, cached input 8000, cache write 0, output
  2500, reasoning output 1000. The CLI turn usage matched.
- The stored event had `native_session_id`, `native_turn_id`, and
  `native_attempt_id = null`.
- Raw native `PostModelRequest` input had these relevant fields:
  `kind`, `request_id`, `attempt_number`, `session_id`, `thread_id`,
  `turn_id`, `cwd`, `model`, `hook_event_name`, `status`, `error`,
  `token_usage`, and `response_id`. A two-request tool turn produced two raw
  hook inputs with different `request_id` values and the same `turn_id`.
- The standalone CLI 0.167.0 listed the plugin as installed and enabled but
  its app-server `hooks/list` returned an empty hook list. Its plugin hook
  never ran. A separate legacy `.codex-plugin/plugin.json` probe also
  returned no hooks. A classic user `hooks.json` `PostModelRequest` hook did
  run on 0.167.0 with invocation-only trust bypass. Plugin hooks therefore
  require a newer build; 0.177.4 is verified here.

## PermissionRequest deny-only gate

The native plugin hook received:

```json
{
  "hook_event_name": "PermissionRequest",
  "tool_name": "Bash",
  "tool_input": {"command": "git push --help", "description": "..."},
  "permission_mode": "default",
  "model": "synthetic-usage-probe"
}
```

The plugin environment included `PLUGIN_ROOT`, `CLAUDE_PLUGIN_ROOT`,
`PLUGIN_DATA` and `CLAUDE_PLUGIN_DATA`. The original manifest used
`py -3 "%PLUGIN_ROOT%\hooks\approval_gate.py"`. Codex starts Windows hook
commands directly, without a shell, so `%PLUGIN_ROOT%` was passed literally;
Python reported that it could not open the file under
`<cwd>\%PLUGIN_ROOT%\hooks\approval_gate.py`. The gate did not run.

Wrapping the command as
`cmd.exe /d /c py -3 "%PLUGIN_ROOT%\hooks\approval_gate.py"` made the gate
run. With a trusted plugin hook, the synthetic escalated
`git push --help` tool call was rejected with
`exec_command failed: CreateProcess { message: "Rejected(\"Manual-only operation blocked\")" }`.
OTLP logs from that turn recorded `codex.tool_decision decision=denied`.
The command did not execute. The manifest now contains this wrapper and the
unit test asserts it.

## Actual OTLP shape versus the preview

The usage-bearing span in both 0.167.0 and 0.177.4 traces was named
`handle_responses`. Its actual attributes were:

- `gen_ai.usage.input_tokens`
- `gen_ai.usage.output_tokens`
- `gen_ai.usage.cache_read.input_tokens`
- `gen_ai.usage.cache_write.input_tokens`
- `codex.usage.reasoning_output_tokens`
- `codex.usage.total_tokens`

The preview allowlist instead expects
`gen_ai.usage.input_tokens.cache_read`,
`gen_ai.usage.input_tokens.cache_write` and
`gen_ai.usage.output_tokens.reasoning`. The usage span has no provider,
model, session, turn or attempt attributes. `conversation.id` and `turn.id`
appear on ancestor spans (`run_turn`, `codex.sampling`). The trace ID was
shared by both sampling requests in one turn.

The captured traces contained no `request_id`, `response_id`,
`attempt_number`, `codex.session.id`, `codex.turn.id`, or
`codex.attempt.id` value. The session and turn IDs occurred only in their
respective actual keys (`conversation.id`, `turn.id`, `turn_id`,
`thread.id`). OTLP logs also carry `codex.sse_event` counters named
`input_token_count`, `output_token_count`, `cached_token_count`,
`cache_write_token_count`, `reasoning_token_count` and `tool_token_count`,
with mixed OTLP string/int scalar types. The preview consumes none of these
log records.

Every captured native trace payload also contained a `codex.exec` span with
a duplicate `thread.id` attribute. `otlp_preview.otlp_observations` raises
`ValueError: ambiguous_otlp_attribute` on that payload before it can filter
non-generation spans. Both CLI versions produced this duplicate.

## Not verified

- Interactive `/hooks` TUI approval; trust was provisioned via the native
  app-server config API in the isolated home.
- VS Code extension UI; only its bundled Codex 0.177.4 binary was exercised.
- Live provider usage, production collector delivery, and cost resolution.

Exporter attribute mapping, cross-span correlation and proven attempt
identity remain open in
[issue #93](https://github.com/altsun/agent-ops/issues/93).

## Follow-up (2026-12-22): native mapping and attempt identity

The captured payloads and the pinned upstream Codex 0.177.4 source
(`codex-rs/core/src/hook_runtime/sampling.rs` at
`50c90d2e9294930c2a5ee77eb106498f1e2a096e`) establish the following contract.

- `SamplingRequest` generates one `request_id` per generation and increments a
  one-based `attempt_number` for each opened response stream. A two-request
  turn produced two different `request_id` values with the same `turn_id` and
  `attempt_number = 1`, matching that source. `agentops-capture codex` now
  records `native_attempt_id = "<request_id>.<attempt_number>"` when both
  fields are present and valid; missing/malformed fields remain null. Older
  builds such as the 0.164.0-alpha.11.1 fixture omit both fields.
- The native trace usage keys now mapped by `otlp_preview.py` are
  `gen_ai.usage.cache_read.input_tokens`,
  `gen_ai.usage.cache_write.input_tokens` and
  `codex.usage.reasoning_output_tokens`, alongside the unchanged
  `gen_ai.usage.input_tokens` and `gen_ai.usage.output_tokens`. The original
  preview fixture names remain accepted only when they agree with any alias
  also present.
- The candidate `handle_responses` span's resolvable chain is `receiving_stream`
  -> `try_run_sampling_request` -> `run_sampling_request` -> optional `run_turn`.
  `turn_id` and `model` are on both sampling-request spans; `conversation.id`
  and `turn.id` are on `run_turn` when that span is in the same batch, and on
  the `codex.sampling` child of `try_run_sampling_request` in every captured
  batch where `run_turn` was absent. Only this observed chain and child may
  contribute session/turn/model attributes, and each role may supply only its
  observed keys (`try_run_sampling_request`/`run_sampling_request`: `turn_id`,
  `model`; `run_turn`/`codex.sampling`: `conversation.id`, `turn.id`). Other
  spans in the trace (for example `codex.exec`, `get_model_info`), unknown
  ancestor roles, and unexpected keys on ancestors are ignored. Conflicting
  values on the correlated spans are rejected as ambiguous, as are conflicting
  duplicate records for one trace/span ID.
- A duplicate `thread.id` on `codex.exec` (or any non-attribution key on a
  non-generation span) no longer rejects the whole payload. A duplicate or
  conflicting key that the mapping actually uses still fails closed.
- The native exporter still does not emit a shared attempt identity. No
  `request_id`, `response_id`, `attempt_number` or attempt ID occurs in the
  captured traces or logs. The `attempt` attribute on `codex.api_request`
  events/logs was `0` for two distinct sampling requests in one turn; it is an
  HTTP retry index, not a generation or attempt ID. Native spans also carry no
  `gen_ai.provider.name`, so a native-shaped OTLP usage span is counted as
  excluded (not raised), never attributed or reconciled with a hook attempt.
- The `codex.sse_event` log records carry `conversation.id`, `model` and the
  snake_case token counters under mixed string/int scalar types, but no
  request/attempt identity and empty trace/span IDs. The preview does not
  consume them; accepting them would add an independent double-count path
  without a proven per-attempt join.

Outcome: real exporter names, the observed cross-span rule and hook attempt
identity are implemented and fixture-tested. Native OTLP usage remains excluded
from attribution because Codex does not export an identity that can be joined
to the hook's `(request_id, attempt_number)`. That is a deliberate fail-closed
result, not a claim of cross-source reconciliation or production billing.

## Follow-up (2026-12-27): explicit authoritative-source alternative

The remaining cross-source join is still not guessed. `otlp_preview.reconcile`
now accepts an explicit per-session `SessionAuthority` declaration instead:
`SessionAuthority("hook")` counts only hook observations for that session,
while `SessionAuthority("otlp", provider)` counts only that session's OTLP
usage spans. An explicit provider attempt identifier keeps the attempt-keyed
dedup/conflict contract. Attempt-less usage spans require the observed native
span chain and use the length-prefixed OTLP span record identity
`otlp-record:<traceId length>:<traceId>:<spanId>` with the caller's declared
provider because native spans carry neither attempt nor provider identity. A
standalone legacy `model-request` record is not admitted merely because it has
session, turn and record identity. If an explicit provider contradicts that
declaration, the affected session is quarantined
(`quarantined_authoritative_sessions`) without suppressing unrelated sessions.
A token-validation failure in a declared session — a counter attribute that
fails parsing or integer conversion or has an unsupported value type, a duplicated
usage-counter key, disagreeing
counter aliases, or an invalid partition of complete counters — is contained
the same way and counted in `excluded_with_quarantined_session`. An overlong
present attempt/turn identity excludes only its span even with another fault;
a missing identity with a token-validation error quarantines the declared session. A
span missing an optional breakdown counter is excluded as incomplete before
the partition check. For undeclared sessions an unsupported/null optional
counter value keeps the previous incomplete-breakdown result. An attributable
partial span missing a required total is routed through authority handling
before discard and is never admitted: hook authority excludes it, declared
OTLP quarantines provider contradiction or counter errors and validates
present counter values/range, while a missing total alone does not quarantine.
Undeclared partial counter ambiguities and invalid scalars are ignored, and
ambiguous ownership attributes on an undeclared partial span are ignored with
it while declared ownership checks still apply; valid partial copies still
contribute same-record claims, including breakdown-only copies. Attribution
ambiguity or cyclic parentage on otherwise unused undeclared partials excludes
only that span when permitted attribution resolves no declared owner; resolved
sessions ignore unrelated declarations. Conflicting linked ownership that
prevents resolution fails closed with any active declaration and never uses a
local session value as a fallback proof. Traversal failures check declarations
only through permitted roles and links, so session-like values on unrelated or
unlinked spans do not block the exclusion. Parent ownership ambiguity is
fail-closed only when the conflicting role could still satisfy the permitted
attribution path; conflicting permitted session aliases still raise
`ambiguous_span_identity` under an active declaration, including across cyclic
parentage. Chains used for attribution still fail closed. Unused partial index
ownership conflicts are contained, and partial-only OTLP conflicts keep an
otherwise eligible default-contract hook or another valid record's OTLP
observation while still reporting the bucket-level conflict; a conflict on a
record with admitted claims still withholds that bucket. A
`model.request.finished` hook for an OTLP-authoritative
session is excluded as non-authoritative before its usage is validated. The
other source is reported as
`excluded_non_authoritative_source` and is never added or compared. Undeclared
sessions keep the previous attempt-keyed contract, and no source is inferred
from token counts, times or span order. Explicit-attempt and fallback-record
identities are structurally distinct (`Observation.identity_kind` is `attempt`
or `otlp-record` and both enter the bucket key), so equal display text in the
two kinds neither coalesces nor causes a false conflict. `conflicts` keeps its
three-tuple shape and legacy withholding meaning; the parallel
`conflict_identity_kinds` list records the identity kind for each entry.
When a conflict bucket still accepts an eligible observation, its
non-withholding conflict is published in `diagnostic_conflicts` with parallel
`diagnostic_conflict_identity_kinds` and is absent from `conflicts`; conflict
buckets with no accepted eligible observation remain in `conflicts`. Records sharing a trace/span ID with agreeing
ownership evidence but disagreeing usage counters become a conflict in their
shared bucket; differing ownership evidence still raises
`ambiguous_otlp_span_identity`. Contradictory reported values on an incomplete
duplicate conflict with a complete copy before the incomplete copy is dropped;
missing values are never treated as zero. Comparison is limited to copies
sharing both traceId and spanId (missing either creates no record-level
claim), and incomplete-only or partial-only contradictions are still reported;
a partial-only conflict in a bucket that accepts an eligible observation uses
the diagnostic lists, while an incomplete-only bucket remains in `conflicts`.
OTLP spans whose resolved session is
hook-authoritative are excluded before usage validation, so malformed or
invalid usage cannot abort the batch.

This is an offline preview contract only; no live exporter was re-run for it.
OTLP logs remain unconsumed (no per-attempt identity), and no attribution to a
real provider or billing effect is claimed. See
`verification/codex-plugin-otel/check_authoritative_source.py`.
