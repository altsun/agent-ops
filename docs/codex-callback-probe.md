# Opt-in live Codex callback probe

This smoke test follows [the synthetic replay evidence](validation.md) and checks
the **currently installed** Codex and Agent Ops on one machine. A live turn can
use quota or incur cost. Nothing runs until you opt in with `--live`, and CI only
runs the offline fixture tests. Run once per surface, not as a collector.

## Before running

Use a trusted, registered Git project that already has telemetry enabled, an
initialized Agent Ops client, and a trusted `PostModelRequest` hook. Run in the
same project and execution environment as Codex (native Windows and WSL use
separate data stores). For a custom data directory, use the same
`AGENTOPS_DATA_DIR` the hook uses. Keep other Codex sessions in this project
idle during the check. Record the CLI version, VS Code extension/bundled CLI
versions and whether the existing hook is trusted separately if collecting
compatibility evidence.

From the project root (when using the Agent Ops repo as your test project):

```powershell
uv run python -m agentops.callback_probe cli --live
uv run python -m agentops.callback_probe vscode --live
```

For a different registered project, run the module with the Python environment
where Agent Ops is installed, without changing the working directory. Use
`--codex C:/path/to/codex.exe` if the executable isn't on PATH.

- **CLI:** starts exactly one ephemeral JSON-mode Codex turn with a short fixed
  prompt, a read-only command sandbox, no approval prompts, and no hook-trust
  bypass. It uses the installed CLI's usual authentication and model configuration.
  Run it only in a trusted project: Codex's explicit `--sandbox read-only` is not
  equivalent to retaining a custom permission profile. The probe only uses
  `thread.started` and `turn.completed` metadata and never saves or prints child
  logs or model output. The CLI probe admits at most 8 MiB of stdout payload for parsing
  (not a total process-memory limit). Exceeding the cap, a read failure, a
  nonzero exit, or an expired time budget yields an inconclusive result without
  reporting partial metadata. The caller owns and closes a nonblocking pipe, and
  attempts to stop and reap the direct child on failure. It does not claim to
  terminate descendants or bound process creation itself.
  It correlates only that exact session in the local outbox.
- **VS Code:** open a new Codex chat *after* the probe prints the prompt. Send it
  once yourself, wait for the response to finish, and press Enter in the
  terminal. The probe checks that there is exactly one candidate session in this
  project since startup and rejects a previously observed or ambiguous session.
  SQLite has no IDE-origin marker or independent VS Code turn totals, so the
  isolation step matters; CLI or Desktop traffic isn't intrinsically distinguishable
  here. The probe never reads session transcripts or touches the IDE.

The probe uses a read-only SQLite connection. It never installs or retrusts a
hook, changes configuration, starts a sync, reads credentials directly, imports
spool files, or sends its report anywhere. Your existing trusted hooks and
scheduler can still capture and upload normal telemetry as usual.

## Read the result

- `callback_count` and `outbox_states` count local `PostModelRequest` rows, including
  acknowledged rows. `--settle SECONDS` changes the post-turn wait (default 3;
  max 30). No matching row is inconclusive: check the trust, correct client path,
  capture timing and emergency spool separately.
- Each counter has a known-callback sum and coverage count. Missing usage is
  unknown, not zero. The CLI comparison is per field and only runs when every
  matching callback supplied that field and the CLI supplied a turn total.
  Cache and reasoning counts are subsets, not additions to input/output.
- `suspected_duplicate_group_sizes` reports how many rows share a turn, agent,
  model, status, and token tuple (at least input and output known). Equal usage
  can still come from genuine separate attempts; a mismatch can also reflect
  different accounting scopes or coverage. No deduplication or billing
  conclusion follows from this probe; a clean result does not rule out late
  callbacks, spool activity, retries or duplicate delivery in other runs.
- Exit 0 means at least one matching SQLite row was observed, even when the report
  shows a mismatch or suspected duplicate. Exit 1 indicates setup/SQLite failure;
  exit 2 means the opt-in was missing, the invocation was invalid, or the
  observation was inconclusive. Ctrl-C exits 130.

There is no schema migration or rollout step. This diagnostic does not verify
central delivery, lost ACKs, or scheduler restart behavior.
