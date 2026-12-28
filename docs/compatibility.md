# Compatibility evidence

The public evidence uses synthetic usage and does not include account/session
identifiers or live usage counts. See [validation](validation.md) for the
scope of the smoke checks.

| Surface | Evidence | Limit |
|---|---|---|
| Bundled Codex CLI | Local fixture verifies input/cache/output/reasoning mapping; a single live smoke check captured and delivered a completed callback | Not a billing or restart guarantee |
| VS Code extension | One user-driven smoke check captured and delivered a completed callback | Not a claim across VS Code versions or devices |
| WSL / remote / cloud | Not inspected for this smoke check | Unverified |

Native session `source=vscode` also occurs for Desktop sessions. Attribution
checks must use `originator=codex_vscode` to distinguish the extension from
Codex Desktop.

[Official hooks documentation](https://learn.chatgpt.com/docs/hooks), fetched
2026-11-08, describes PostModelRequest for each attempt, nullable token_usage,
common session/cwd fields, model/turn/agent identifiers, diagnostic-only output
and the exact-definition trust review. It does not establish inner token_usage
field names sufficiently for this implementation to claim a verified mapping.

`agentops-capture codex` implements the documented lifecycle allowlist, registered
project lookup, sanitization and local durability. It maps the observed attempt
input/cache/output/reasoning fields; missing values remain null. Malformed usage,
unknown shapes remain null. Lifecycle usage is always null.
`native_attempt_id` records Codex's `<request_id>.<attempt_number>` pair when
both fields are present and valid (observed on 0.177.4); older builds and
malformed pairs leave it null. It never reads authentication files or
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

Separately, one CLI run and one user-driven VS Code run on Windows validated
automatic capture and delivery with existing hook trust. Neither required a
manual sync or changed the hook or scheduler. These are limited smoke checks;
use synthetic fixtures for detailed, reproducible examples.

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

At that time DeepSeek usage remained fully collectible but cost stayed `unpriced`
because DeepSeek's official API price has peak/off-peak windows and Chinese-holiday
exclusions, which the calendar-free price evaluator could not represent without
guessing. On 2026-12-21 migration 007 added
[production scheduled pricing](deepseek-scheduled-pricing.md): `api_metered`
events with a provider-stamped or operator-attested tariff time can now be
priced as `api_estimate` from an explicitly activated, versioned catalog.
Unknown billing mode or unverified billing time remains unpriced.
See the official [model-request hook input](https://github.com/openai/codex/blob/70b3bb6d8814ab3f2045238b4ae14c43da99783b/codex-rs/hooks/src/events/model_request.rs)
and [DeepSeek pricing](https://api-docs.deepseek.com/quick_start/pricing/).

## DeepSeek Harness session-log import (2026-12-19)

`agentops import-dsh` imports committed usage from local DeepSeek Harness
`0.3.0-rc.4` v4 session logs. It is a normalized import, not an installed DSH
plugin or live hook. Automatic mode is an opt-in Windows Task Scheduler task
that polls `import-dsh` every five minutes. The mapping was checked
against that installed version's `TokenUsage` contract, v4 event catalog,
session log reader, and token-meter normalization. The Node reader is bounded
and allowlists only usage metadata; prompts, responses, reasoning text, tool
content, attachments, and replay state never enter the canonical event.

The DSH contract reports disjoint token buckets. Canonical `input_tokens` is the
complete prompt, so the importer mirrors DSH's own validation: cache reads and
writes are added to uncached input; `totalTokens` can establish the complete
prompt while an unreported cache bucket remains `null`; without a total both
cache buckets are required; inconsistent or malformed usage stays unknown.
`reasoningTokens` is mapped as an output subset only when it is no greater than
output. `assistant/message` and `assistant/attempt` events are mapped; inherited
fork prefixes are skipped using the tagged inherited cut marker.

A synthetic v4 fixture exercises cache accounting, a failed attempt, an external
provider route left unattributed, reasoning tokens, an interrupted message,
content-marker exclusion, unregistered projects, corrupt/unsupported logs,
zstd decoding, dry-run, idempotent replay, and fixed project manifests. The real
local smoke import on Windows read the installed DSH `0.3.0-rc.4` session store
and queued usage events for the registered repository only. That proves this
version's log serialization and local import, not future DSH versions, a live
plugin callback, or provider billing. At the time of that import DeepSeek
billing remained unpriced until a reviewed price contract was configured;
production scheduled pricing was added on 2026-12-21 (see above). See the
[import guide](deepseek-harness.md) and [validation evidence](validation.md).

On 2026-12-19 the separately owned DSH polling task was installed for the
signed-in owner with explicit user permission. A manual trigger produced
`LastTaskResult=0` and increased pending outbox rows from 184 to 220 with no
spool files; the five-minute trigger reported the next run. This is one Windows
interactive-token smoke check, not evidence for reboot/logon behavior, locked
sessions, other machines, or central delivery. The Codex sync task and hooks
were not installed or changed.

## Codex OTLP trace shape and attempt identity (2026-12-22)

The native synthetic captures and the pinned Codex 0.177.4 source show that
`PostModelRequest` keeps `request_id` stable across retries and increments
`attempt_number` for each opened response stream. Capture now records their
composite as `native_attempt_id`; older payloads without both fields stay null.

`otlp_preview.py` maps the real trace keys
`gen_ai.usage.cache_read.input_tokens`,
`gen_ai.usage.cache_write.input_tokens` and
`codex.usage.reasoning_output_tokens` (while retaining the original preview
aliases), ignores duplicate non-attribution attributes such as `thread.id` on
`codex.exec`, and resolves session/turn/model only through the observed span
chain plus the `codex.sampling` child of `try_run_sampling_request`, with each
role limited to its observed keys. Native OTLP spans still contain no
request/attempt identity or canonical provider, so their usage is excluded
from attribution rather than guessed. See the
[native acceptance note](../verification/codex-plugin-otel/native-acceptance-2026-12-20.md)
for the observed evidence and limits.

### Codex OTLP explicit per-session usage authority (2026-12-27)

Native Codex traces still do not share an attempt identifier or canonical
provider with the hook, so the preview still refuses an implicit cross-source
join. `otlp_preview.reconcile(..., authority=...)` accepts an explicit
caller-declared source of record for a session instead:

- `SessionAuthority("hook")` admits only hook-attributed observations for that
  session; otherwise attributable OTLP observations are reported as
  `excluded_non_authoritative_source` and are never compared or added. OTLP
  spans whose resolved session is hook-authoritative are excluded before usage
  validation, so their malformed or invalid usage cannot abort the batch.
- `SessionAuthority("otlp", "openai" | "deepseek")` admits only that session's
  OTLP usage spans. A span with an explicit provider attempt identifier keeps
  the existing attempt-keyed dedup/conflict contract. Without an attempt
  identity, the preview requires the observed native span chain and uses the
  length-prefixed span record identity
  `otlp-record:<traceId length>:<traceId>:<spanId>` with the caller's declared
  provider. A standalone legacy `model-request` record is not admitted merely
  because it has session, turn and record identity.
- A declared provider conflict or token-validation failure (a counter
  attribute that fails parsing or integer conversion or has an unsupported
  value type, a duplicated
  usage-counter key, disagreeing counter aliases, or an invalid partition of
  complete counters) quarantines only that session instead of aborting the
  whole preview: its other eligible observations and the failing span are
  excluded, counted in `excluded_with_quarantined_session`, and the session id
  is listed in `quarantined_authoritative_sessions`. Unrelated sessions and
  hooks still return results; undeclared-session validation behavior is
  unchanged. A `model.request.finished` hook for an OTLP-authoritative session
  is excluded as non-authoritative before its usage is validated, so an
  invalid hook for that session cannot abort unrelated results. A span missing
  an optional breakdown counter is excluded as
  `excluded_with_incomplete_breakdown` before the partition check, even when a
  reported pair already violates it; no usage is eligible either way. An
  unsupported/null value type on an optional usage counter keeps that existing
  incomplete-breakdown result for undeclared sessions; the quarantine applies
  when its session is declared OTLP-authoritative. An attributable partial
  span missing a required total is routed through authority handling before
  being discarded rather than admitted: hook authority excludes it. Under
  declared OTLP authority its present counters are still type/range validated;
  a provider contradiction or counter error (duplicate keys, conflicting
  aliases, unsupported/parse-invalid values, or an invalid reported scalar)
  quarantines the session, while a missing total alone does not (including in
  chainless local resolution). Undeclared partial counter ambiguities and
  invalid scalars are ignored instead of aborting the batch. An ambiguous
  ownership attribute on an undeclared partial span is ignored with it;
  the permitted native chain is resolved before deciding that an ownership
  error is undeclared, and ownership checks still apply when the span is
  attributable under a declared OTLP or hook-authoritative session. Attribution
  ambiguity or cyclic parentage on an otherwise unused undeclared partial span
  excludes just that span in `excluded_without_proven_identity`; a chain used
  for declared or hook attribution still fails closed, and recorded hard
  parser errors still raise. When the session resolves through the permitted
  attribution spans, declarations for unrelated sessions do not turn that
  exclusion into a failure. Conflicting linked ownership that prevents session
  resolution still fails closed whenever any declaration is active, and a
  span-local session value is not used as a fallback proof. When traversal
  fails, a declaration is treated as potentially applicable only through a
  permitted attribution role and link; session-like values on unrelated or
  unlinked spans in the same trace do not block the exclusion. Parent ownership
  ambiguity is fail-closed only when the conflicting role could still satisfy
  the permitted attribution path. When the full required native chain and its
  optional adjacent run_turn are reached and the permitted prefix already
  resolves an undeclared session, that optional role's role-scoped session
  evidence is checked separately: only a session conflict or declared value
  fails closed, while a turn-only conflict is ignored. Ambiguity at an earlier
  native role or in legacy linked ancestry remains fail-closed. Conflicting
  permitted session aliases found during the traversal fallback still raise
  `ambiguous_span_identity` whenever a declaration is active, including with
  cyclic parentage. Partial spans never become eligible for attribution.
- Precedence: a present-but-overlong attempt or turn identity excludes only
  that span (in `excluded_without_proven_identity`) even when the same span
  also has a counter error or provider contradiction. For a declared OTLP
  session, usage is validated before identity-only exits (including missing
  linked identity and unavailable fallback record identity), and provider
  contradiction is checked before incomplete-link exclusion, so a missing
  identity with a token-validation failure quarantines its session. Undeclared
  chain-less spans retain identity-only exclusion even when unused local
  identity aliases disagree. Under an active authority, a chain-less span's
  session alias is resolved independently of conflicting turn/attempt aliases
  so hook source exclusion and provider contradiction remain enforced;
  overlong-identity precedence is unchanged.
- Identity kinds are structural: `Observation.identity_kind` is `attempt` or
  `otlp-record`, and reconciliation buckets by that kind plus the identity
  key. Equal display text across the two kinds therefore cannot coalesce or
  create a false conflict; repeated attempts still deduplicate and conflict
  within their own kind. `conflicts` keeps its original three-tuple
  `(session, turn, identity)` shape and its legacy withholding meaning: an
  attempt listed there is absent from accepted observations and eligible
  totals. The parallel `conflict_identity_kinds` list records `attempt` or
  `otlp-record` for each entry so equal-text conflicts from distinct kinds
  remain distinguishable without breaking the previous diagnostic contract.
  When a conflict bucket still accepts an eligible observation, its
  non-withholding conflict is published separately in `diagnostic_conflicts`,
  with parallel `diagnostic_conflict_identity_kinds`; it is not listed in
  `conflicts`. A conflict bucket with no accepted eligible observation is
  reported in `conflicts` under the legacy meaning. Records with the same
  trace/span ID whose
  ownership attributes (session, turn, attempt, provider, model) agree but
  whose usage counters disagree are reported as a conflict in their shared
  bucket; for an eligible span genuinely different ownership evidence still
  raises `ambiguous_otlp_span_identity`. A record-index ownership conflict
  confined to missing-total partial copies that no eligible observation uses is
  contained by the partial handling instead of aborting the batch. This includes an incomplete duplicate: when
  it and a complete copy report different values for a counter they both carry,
  the shared bucket conflicts before the incomplete copy is dropped. Missing
  values are never treated as zero or as agreement on an unreported counter.
  Partial copies reporting any usage counter (even with both totals missing)
  also contribute that claim for same-record comparison; they remain ineligible
  for attribution but can make the shared bucket conflict. Conflicts are
  reported even when every copy of the record is partial. If the bucket also
  accepts an eligible observation, that non-withholding conflict uses the
  diagnostic lists; an incomplete-only conflict bucket with no accepted
  eligible observation remains in `conflicts`.
  Claim comparison is scoped to copies sharing both a non-null traceId and
  spanId; copies missing either record ID contribute no record-level claims
  (complete observations still conflict in an attempt bucket when their values
  disagree). Distinct explicit-attempt records with different span identities
  keep the attempt-keyed behavior (a complete copy stays accepted, an
  incomplete copy is excluded). A conflict bucket whose copies are all incomplete is still
  reported in `conflicts`; `otlp_observations` adds observations removed by
  conflict filtering to its exclusion count. Whether a claim conflict withholds
  eligible usage is decided per trace/span record, not just by attempt bucket:
  a conflict whose only claims are missing-total partial copies reports the
  bucket-level conflict in `diagnostic_conflicts` but does not veto another
  record's otherwise eligible OTLP observation (or a consistent hook
  observation in the default cross-source contract) when that observation is
  accepted in the bucket. With no eligible accepted observation the conflict
  remains in `conflicts`. A conflict on a record with admitted accepted or
  incomplete-breakdown claims still withholds the bucket.
- Undeclared sessions keep the existing attempt-keyed cross-source contract.
  The declaration is trusted caller input, never inferred from token totals,
  times, span order or the presence of a hook, and it is not telemetry
  attestation or billing authority.
- A declared OTLP session's native, attempt-less span without a resolvable
  native span chain, model or span record identity stays excluded. A complete
  legacy `model-request` record with an explicit attempt ID keeps its legacy
  span-local identity path and is accepted without a native chain or record
  IDs. Complete counts and the explicit breakdown requirement are unchanged.

The bounded check in `verification/codex-plugin-otel/check_authoritative_source.py`
exhausts 648 labeled states, sixty-seven oracle cases, six policy mutants
and twelve falsified-result controls. This addresses the attempt-level join
question by not attempting a cross-source join; native OTLP logs remain
unconsumed because they have no per-attempt identity.
