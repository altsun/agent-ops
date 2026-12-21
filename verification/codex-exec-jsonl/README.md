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
