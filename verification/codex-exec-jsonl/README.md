# Offline Codex exec JSONL contract, 0.178 / 0.179

Risk L3: usage attribution and privacy. This adds an audit verifier only;
it does not add a parser to capture, persist raw events, install hooks,
enable an exporter, or change pricing. Reuse the merged OTLP preview (#66).
Native exporter mapping and request identity belong to existing issue #93.

## Source-bound scope

- 0.178.0 tag peeled commit 1009efd55b938f3e7c7e04d2ca19e4e54b2d389d;
  0.179.0 tag peeled commit def35dcf1e9d26e96d542cbe87d9db15d088cb6b.
  In both commits the blob IDs are the same: exec_events.rs
  0b6e38080a37b698b8d8911da58d2f6a4f2f99ba, JSONL processor
  738319bc2e6ca03880f180362e82adfdcdd674ff, and processor tests
  9b725a59a032efb695e7a92e1640824e9c337ea5. This proves scope-specific
  source equivalence, not equality of native executables or whole releases.
- [Schema v0.179](https://github.com/openai/codex/blob/def35dcf1e9d26e96d542cbe87d9db15d088cb6b/codex-rs/exec/src/exec_events.rs)
  gives thread ID at start, no stable turn ID in turn.started/completed, and
  usage only as aggregate on successful completion. Turn failure/interruption
  gives no reliable zero-token assertion. Item ID is not provider attempt ID.
- [Processor v0.179](https://github.com/openai/codex/blob/def35dcf1e9d26e96d542cbe87d9db15d088cb6b/codex-rs/exec/src/event_processor_with_jsonl_output.rs)
  derives turn usage from cumulative notifications, deduplicates some tool
  lifecycle items, emits a spawn pair, and omits interrupted terminal usage.
  Do not sum parent and child summaries or equate start + completion with
  two requests. Actual retries, exporter mapping, and provider attempt IDs
  are not recovered from this stream. An SDK type link or successful
  fixture cannot attest those properties.
- [Open native issue #93](https://github.com/altsun/agent-ops/issues/93) documents
  prior loopback Windows evidence on different binaries, and why missing
  identity/attribute mappings remain fail closed.

## Run

    PYTHONPATH=src python3 -B verification/codex-exec-jsonl/verify.py

The bounded independent oracle is a manually labeled synthetic attempt ledger.
It does not read values from the bridge output. Both release labels are
exercised against the source-equivalent fixture projection, not against CLI
executables. Cases cover successful, failed, interrupted, noisy/retry, child
and duplicated-summary streams. Extra synthetic hook/OTLP observations are
either absent, agreeing duplicates, two distinct same-count retries, two
distinct sessions (parent/child), or a disagreement on the same attested
identity. The latter inputs describe a fixture, not provider attestation.

A diagnostic frame can never add usage to the existing bridge; same identities
deduplicate, equal-count distinct identities do not, and conflicts quarantine.
The independent ledger compares observation multiplicity and both eligible
token totals, not only the set of observed tuples.
Reachable witnesses include a billing-ineligible diagnostic-only frame, two
eligible equivalent-count attempts, and a quarantined disagreement. Five
weakened policies are rejected: turn aggregate as attempt, tool/hook/subagent
items as attempts, equal-count retry collapse, parent/child flattening, and
discarding disagreeing OTLP observations. A separate duplicate-charge mutant
doubles every returned observation and both eligible totals; it is rejected.
Raw prompts/messages never appear
in the result. Run in a disposable, network-disabled environment if available.
Native Codex executables, live account usage, and production billing were
not run or inferred.


The offline replay against exact Agent Ops main
`52df984df810edd246d29111399494ce147d89ac` reported 392 comparisons and all
six targeted controls detected. Ruff passed. This is a bounded verification
of scope and accounting behavior with synthetic streams, not native 0.178.0
or 0.179.0 acceptance; installed local CLI reported 0.172.0-alpha.2 and was
not used for the replay. The appropriate next step for issue #93 is a pinned,
isolated loopback replay of both tagged binaries, with dedicated allowlisted
synthetic hooks/exporter and no provider calls, coupled with independent
identification of each synthetic upstream request/response pair.

## 0.180.0 supplemental compatibility evidence (L3)

The 0.178/0.179 receipt above is historical and unchanged. The reviewed
[official 0.180.0 release](https://github.com/openai/codex/releases/tag/rust-v0.180.0),
published 2026-12-23 01:47:07 UTC, resolves to
`cc8ab2ea5654c15673ca3095fee461c88429a0c3` (0.179 source
`def35dcf1e9d26e96d542cbe87d9db15d088cb6b`). This is exact source identity,
not native executable attestation; the GitHub commit verification field was
false on both observed tag commits. Do not claim whole-release equivalence.

- [0.180 JSONL schema](https://github.com/openai/codex/blob/cc8ab2ea5654c15673ca3095fee461c88429a0c3/codex-rs/exec/src/exec_events.rs)
  blob `3922a50f3d3c25979f5d4a7ee342242e3aab0f87` adds optional MCP tool task
  progress to item updates (internal result boxing retains object shape).
  The turn aggregate Usage definition is unchanged. The
  [processor](https://github.com/openai/codex/blob/cc8ab2ea5654c15673ca3095fee461c88429a0c3/codex-rs/exec/src/event_processor_with_jsonl_output.rs)
  blob `9dcf07e690f5f72399f5ab08ed382e882227c93b` tracks running MCP items,
  suppresses empty/unchanged progress and clears at terminal boundaries.
  A progress/item ID is diagnostic, not a provider attempt or usage receipt.
- [0.180 ModelRequest hook source](https://github.com/openai/codex/blob/cc8ab2ea5654c15673ca3095fee461c88429a0c3/codex-rs/hooks/src/events/model_request.rs)
  is the same blob `1d180594d22f275af798c0e698cdbe50c355d864` as 0.179.
  The [CLI conversation options](https://github.com/openai/codex/blob/cc8ab2ea5654c15673ca3095fee461c88429a0c3/codex-rs/exec/src/conversation_options.rs)
  add explicit effort, local verbosity/summary, service-tier and memory
  choices; the release also documents reviewer/web-search controls. CLI
  settings do not establish actual observed effort, effective model/provider,
  service tier or billing from this callback. Preserve unknown values;
  do not infer provider authority from static config alone. Explicit/managed
  approval policies stay in scope; the eligible workspace-write default
  change ([upstream #68884](https://github.com/openai/codex/pull/68884))
  is not permission to relax Agent Ops safeguards.
- [Upstream #68881](https://github.com/openai/codex/pull/68881) introduces
  user-configured resource metadata for configured OTLP logs/traces/metrics;
  [the tagged OTLP guide](https://github.com/openai/codex/blob/cc8ab2ea5654c15673ca3095fee461c88429a0c3/codex-rs/otel/README.md)
  distinguishes resource metadata from individual spans/records and retains
  built-in reserved-attribute precedence. Resource-level strings do not
  attest request/attempt identity or authorize billing. Existing Agent Ops
  preview uses span attributes, not resource metadata; keep that boundary.
  No exporter, hook, config or new telemetry source is enabled here.

### Replay and exact source option

Run from the Agent Ops root using an existing Python 3.12+ environment:

    python -I -B verification/codex-exec-jsonl/verify_0180.py
    PYTHONPATH=src python -B verification/codex-exec-jsonl/verify.py
    PYTHONPATH=src python -m pytest -q -p no:cacheprovider tests/test_otlp_preview.py tests/test_codex_callback_replay.py tests/test_probe_codex_callback.py
    python -I -B -O verification/codex-exec-jsonl/verify_0180.py

The supplemental verifier defaults to offline synthetic projection; it prints
NOT RUN for the optional source-byte guard. To replay that guard, supply
`--official-source-dir DIRECTORY`. Provide the explicitly selected exact
0.179 and 0.180 Git blob bytes (not a CRLF checkout transformation) under
`179-`/`180-` prefixes with the following filenames:

- `exec_events.rs`, `event_processor_with_jsonl_output.rs`, and
  `event_processor_with_jsonl_output_tests.rs` from `codex-rs/exec/src/`.
- `model_request.rs` from `codex-rs/hooks/src/events/`.

The verifier pins all eight Git blob IDs, requires bounded regular source
files, reuses the captured bytes for comparisons and detects each altered
payload. It never fetches or executes the upstream files. Exact upstream
source blobs are not vendored; read-only retrieval from the official tagged
source was performed separately for the receipt below.

### Independent oracle, results and limits

Actual diagnostic parser is exercised through a mocked stdout capture;
no Codex executable is launched. Independent literal terminal outcomes
cover 20 worlds (four progress/no-progress event frames × five terminal
cases), including duplicate summaries and missing/failed/interrupted
results. Some noisy frames are negative synthetic artifacts, not claims
that the upstream producer emits them. Actual OTLP reconciliation covers
24 worlds (complete, empty, missing-model and missing-provider span identity
× six resource variants, including conflicting model/provider);
resource-only metadata must never supply attempt identity or provider. Every
admitted witness must exactly match session/turn/attempt, model/provider and
all five token counts.
Actual normalized callback covers 12 worlds (request present/missing ×
attempt one/two/missing × usage present/null) in a disposable project and
CODEX_HOME. FP/FN is 0/0 on each bounded oracle. A valid diagnostic summary
is not accepted as an attributed usage event. Checks include synthetic
privacy markers and three actual source mutants (misclassification of progress, loss of
resource/span boundary, and conflicting resource model overriding a valid
span model), all detected. This is source-contract
and bounded implementation evidence, not a universal proof.

Exact Agent Ops main `3881e4dda8e16dbbb170b177ffebbab5d755b4e4`, native Windows
CPython 3.12.0, existing dependency environment:

- Source guard with exact 8 official blobs and 8 actual bounded-verifier altered-byte refusals: PASS.
- Supplemental 56 worlds, FP/FN 0/0 in all three bounded domains, 3/3 mutants:
  PASS, with and without explicit source guard; `-O` refuses (exit 1).
- Prior JSONL ledger replay: 392 comparisons and 6 fault controls PASS.
- Exact existing OTLP/callback/probe tests: 60 passed + 2 subtests (synthetic
  loopback only for the existing callback-probe unit). Ruff new verifier PASS.

No actual Codex binary/provider invocation, new dependency installation,
real data, production, hook install, telemetry export, policy change or
hosted acceptance. Native CLI 0.180 Windows behavior, effective configuration
precedence in a running user session, actual trace shape/identity and billing
remain NOT RUN. Existing #151 owns authoritative OTLP source work; this PR
only extends the independent JSONL verification evidence and does not alter
those runtime or in-flight paths. Existing [issue #93](https://github.com/altsun/agent-ops/issues/93)
remains the appropriate separate native acceptance boundary.
