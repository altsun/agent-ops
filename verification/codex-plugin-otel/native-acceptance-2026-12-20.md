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
