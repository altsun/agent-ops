# Offline Codex plugin / OTLP candidate (2026-12-14)

Pinned baseline `altsun/agent-ops@d0ed26ea46b6c7dfe601c135a87ea9c097284b70`.
Do not install this plugin or activate new hooks before explicit approval.
Existing `agentops.capture` is unchanged and remains the source of persisted
telemetry. The portable plugin manifest uses `extensions.com.openai.hooks`.
When installed and enabled, plugin hooks require native `/hooks` trust review.
They must NOT be simultaneously enabled with equivalent user/project hooks:
Codex can run two hook definitions, not magically deduplicate them.

`PermissionRequest` prototype is deny-only for a small synthetic command set.
It never auto-allows a request and does not provide policy enforcement for tools
not requiring permission. Hook errors/missing hook trust might permit actions.
Require external GitHub protections/least privilege for real boundaries.

`otlp_preview.py` only parses supplied offline OTLP JSON. It rejects ambiguous
metadata and accepts observations with complete session, turn, attempt ID,
provider, model and attempt-delta token usage, even if only one source supplies
the observation. Stable provider identity is an assumption of either a synthetic
fixture or an explicitly injected test attribute; this preview does not attest
it or authorize billing.

The parser maps both the original preview names and the names emitted by native
Codex 0.167.0/0.177.4 traces (see the [native acceptance
note](native-acceptance-2026-12-20.md)). Native usage has no identity on its
`handle_responses` span. The only correlation rule is the observed parent chain
(`try_run_sampling_request`, `run_sampling_request`, optional `run_turn`) plus
the `codex.sampling` child of `try_run_sampling_request`; unrelated spans in
the same trace never contribute identity or model data. Each observed role may
contribute only its observed keys: the two sampling-request spans supply
`turn_id`/`model`, `run_turn` and `codex.sampling` supply
`conversation.id`/`turn.id`, and only the candidate usage span may supply
attempt, provider or legacy fixture identity. Conflicting duplicate span
records for the same trace/span ID are rejected. Duplicate attributes on
unrelated spans (for example native `codex.exec` `thread.id`) are ignored, while
duplicate attribution keys still fail closed. Native spans carry no provider or
request/attempt identifier, so their usage is counted as excluded, never
attributed. The preview does not read OTLP log records
(`codex.sse_event` counts) either. Schema-valid hook events with a null
provider/model or missing required token totals are counted as excluded too,
so one incomplete callback cannot abort the rest of a batch.

`agentops-capture codex` records `native_attempt_id` as
`<request_id>.<attempt_number>` when `PostModelRequest` supplies both fields
(observed on Codex 0.177.4); older builds leave it null. Codex documents
`request_id` as stable across retries and `attempt_number` as one-based per
attempt. The composite must also satisfy the canonical wire identifier
constraint; otherwise the optional ID is null so the callback is still queued.
Missing or malformed values MUST NOT be inferred from identical token
counts, nearby timestamps, request text or trace IDs alone. The bridge discards
prompt/response text and refuses session-level totals to avoid overlapping
generation-level token totals. It does not import into the production event
schema, export to a collector or make external requests.

## Verification

```bash
PYTHONPATH=src python -m pytest -q tests/test_otlp_preview.py tests/test_codex_plugin_preview.py
```

On Windows PowerShell (synthetic only):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File verification/codex-plugin-otel/Test-Offline.ps1
```

This verifies JSON contract and synthetic reconciliation, not actual native
Codex plugin loading, trusted `/hooks`, OTLP export, permissions, Windows
Task Scheduler, encrypted transport or a production collector. Native approval
remains BLOCKED until independently observed from pinned Codex CLI and VS Code.

Sources:
- https://developers.openai.com/plugins/build/plugins
- https://learn.chatgpt.com/docs/hooks
- https://developers.openai.com/api/docs/guides/agents-api/tracing

## Bounded formal and negative controls

Safety invariant for every provider-attested request identity `(session,turn,attempt)`:
there is at most one attributed usage record, never two. Missing identity is
excluded, even if token totals match another request. If hook/OTLP disagree,
that identity is quarantined with zero *attributable* tokens, NOT asserted to
have cost $0. An unchanged set of complete observations must be order- and
source-duplicate invariant. The independent trace oracle enumerates all 6^3 =
216 traces with missing, hook-only, OTLP-only, agreeing, conflicting or
unidentified states. This is **bounded model checking**, not a proof against
unbounded concurrency or a production durable dedup ledger.

```sh
PYTHONPATH=src python verification/codex-plugin-otel/check_formal.py
PYTHONPATH=src python verification/codex-plugin-otel/mutation_controls.py
PYTHONPATH=src python verification/codex-plugin-otel/check_native_mapping.py
```

Negative controls include double sum of two sources, deduplication of
independent attempts by token totals, first-event-wins on conflicting metadata, guessing missing request identity
and double billing reasoning output. Billing-mode rejection is covered by the
unit tests.
Native hook attestation, Windows client loading and true OTLP attribute names
remain unverified; no tool or hook has been installed.

### Ruff and strict typing follow-up

Baseline PR head: `3c0fb54e4bc024e3b2025e479253011b1cf4b3d5`.
The two fixed-arity tuple casts follow the existing validation of the three
nonempty string identity fields. They do not add identity inference or allow
events that previously failed validation. No hook was installed.

On Python 3.12.16, after the locked dependencies were cached, offline commands
`uv run --locked --offline ruff check src tests` and
`uv run --locked --offline mypy` passed (21 source files type-checked).
With inherited proxy variables removed, `uv run --locked --offline pytest -m
'not e2e' -q` passed 528 tests and 59 subtests; 4 tests skipped, 3 deselected.
An inherited SOCKS proxy caused an unrelated CLI test to fail before cleanup.
The two bounded verification commands above passed all 216 traces and detected
all five deliberately weakened variants. Native Codex/Windows remain unverified.

### Bounded merge-candidate acceptance

Risk: L3 (telemetry attribution and privacy). The offline verifier tests the
reconciler against a separate fixture truth table: known identity keys must
be preserved exactly, disagreement quarantines that exact key, incomplete
identity is never used to infer a charge, agreeing known duplicates do not
add a charge, input/output totals follow the eligible key set, and synthetic
prompt/response sentinels are not echoed by the result.

```sh
PYTHONPATH=src python -B verification/codex-plugin-otel/check_acceptance.py
```

The eight fixture states model absent, hook-only, OTLP-only, agreeing sources,
conflicting sources, missing hook identity, missing OTLP identity, and a known
hook with an unidentified OTLP span. The checker exhausts 8^3 = 512 traces
over three attempts, rerunning each with both source lists reversed and with
complete observations duplicated: 1,536 comparisons. The independent truth
table comes from the fixture contract, not observed output. One reachable
trace contains one attributable hook, one quarantined conflict, and one
excluded OTLP span; all six deliberately falsified outputs are rejected by the
actual acceptance checker for the intended reasons. These controls do not
mutate production code. Complete duplicates share a fixture identity. A
repeated incomplete observation legitimately increases the exclusion count.
The checker does not assert unbounded behavior, native hook gating or native
identity provenance; the project must remain fixture-only.

### Explicit token breakdown admission

For this pricing preview, a missing cache-read, cache-write or reasoning
counter is unknown, not zero. Exclude incomplete observations from comparison
and totals and count them separately as `excluded_with_incomplete_breakdown`.
A complete peer for the same identified attempt remains eligible; explicitly
reported zero still participates and can conflict with an explicit non-zero.

Run `PYTHONPATH=src python3.12 -B verification/codex-plugin-otel/check_breakdown.py`.
The independent truth table derives admission from all eight presence masks
per source, three cache-read values and two OTLP attribute orders (384 traces).
The malformed-result controls inject a wrong incomplete count, ignore known zero
or fabricate conflict, each rejected. Existing bounded and acceptance checks
also remain green (216 plus 512 × 3 comparisons). This is fixture-only; no
native hook, exporter, billing or production behavior is attested.

Native usage may carry an optional counter as a present `None` rather than
omitting the key. That state also follows incomplete admission: the
observation is excluded and counted, not rejected as an invalid count.
Regression tests cover all three optional counters for missing OTLP
attributes, explicit `None` native counters, an incomplete hook with a
complete OTLP peer, and a present-but-unknown OTLP attribute value.

### Native acceptance probe (2026-12-20)

See [native-acceptance-2026-12-20.md](native-acceptance-2026-12-20.md).
On Windows, the portable plugin manifest was loaded by the Codex 0.177.4
binary bundled with the VS Code extension, but the standalone Codex 0.167.0
CLI returned no plugin hooks. After hook trust was recorded in an isolated
Codex home, the plugin `PostModelRequest` hook stored one event per attempt
matching synthetic loopback usage, and the deny-only `PermissionRequest`
gate rejected a synthetic `git push --help` escalation. Windows needs the
`cmd.exe /d /c` wrapper now in `hooks.json` because Codex starts hook
commands directly, so `%PLUGIN_ROOT%` is not expanded otherwise.

### Native shape follow-up (2026-12-22)

`otlp_preview.py` now accepts the observed native attribute names, ignores the
duplicate `thread.id` on `codex.exec`, and resolves session/turn/model only
through the observed span chain and `codex.sampling` child. Native hook capture
records `native_attempt_id` from `request_id` + `attempt_number`. Native OTLP
spans still expose no request/attempt or provider identity, so cross-source
attribution remains excluded rather than guess-correlated; see
[issue #93](https://github.com/altsun/agent-ops/issues/93).

## Bounded native linked-role admission (L3 draft)

Baseline: 2d6e7bc204f83aeb3a4d927b76d0577d136da35c, Agent Ops #115.
The native-only path requires the four adjacent observed role names and
proven linked session, turn and model; optional run_turn may be absent
if its evidence is provided by the eligible sampling child. Provider and
attempt remain explicit on the usage record. A canonical legacy identity
retains its original fixture path. Conflicting relevant evidence is
rejected, and unknown identity does not add to counts.

    PYTHONPATH=src python -B verification/codex-plugin-otel/check_native_mapping.py
    PYTHONPATH=src python -B verification/codex-plugin-otel/check_native_role_path.py

Independent specification enumerates nine path shapes, four evidence
locations, and three binary fixture features (explicit identity, local
aliases and conflicting child). The 288 reachable cases partition into
6 admissions, 278 exclusions, and 4 conflicts. Controls cover a
canonically anchored hybrid fixture, label-only alias rejection, and
non-inference from retry/provider/attempt hints. The existing verifier
passed 128 states across two sources and four controls. Three targeted
mutations produced 50, 4 and 4 counterexamples, respectively. Accepted
and excluded cases preserve and account for a separate valid hook.

Limits: these are synthetic bounded properties over the offline preview
implementation; no live trace, transport, billing, production or refreshed
HEAD/base CI. The strict adjacent path is scoped to the documented
0.167/0.177 source observations; other native exporters may be excluded
until separately proven. Review before publication.


### Fail-closed verifier execution mode (L3 follow-up)

At integration parent `27077c140c05bd30419d3cf858fdd338c1bfd8b3`,
the linked-role verifier returned exit 0 and printed PASS with `-O` or
`PYTHONOPTIMIZE=1`, even though its Python assertions were removed. The
execution-mode invariant is that its PASS is reachable only with assertions
enabled. The explicit non-optimized guard executes before the verifier or
any mutation controls. The mapping companion already uses explicit
`raise AssertionError` checks rather than removable assert statements.

Run from the repository root:

    PYTHONPATH=src python -B verification/codex-plugin-otel/check_native_mapping.py
    PYTHONPATH=src python -B verification/codex-plugin-otel/check_native_role_path.py
    PYTHONPATH=src python -B verification/codex-plugin-otel/check_native_role_execution.py
    PYTHONPATH=src python -B -O verification/codex-plugin-otel/check_native_role_execution.py

The new subprocess oracle labels the seven interpreter modes independently
from the guard (Python's documented optimization semantics). Two valid
modes must run the complete bounded verifier and report PASS; five optimized
modes must exit nonzero with the exact diagnostic, without any stdout or
PASS. The companion mapping verifier must pass in three normal/optimized
modes. In isolated copies, disabling only the role verifier's guard must
restore the false PASS in two optimized modes; the negative oracle detects
both. The execution-mode oracle itself contains no removable assert
statements and is exercised in ordinary pytest by
`tests/test_native_role_execution.py`.

On native Windows, CPython 3.12.0: both original L3 verifiers passed (256
mapping comparisons, 288 role cases, seven controls, three role mutations
with 50/4/4 counterexamples); the subprocess oracle passed in normal and
optimized parent modes (each 7 role modes, 3 mapping modes, and 2 witnesses
against one disabled-guard mutation). Targeted
`pytest -q -p no:cacheprovider tests/test_native_role_execution.py
tests/test_otlp_preview.py` passed 55 tests. Python imported the candidate
source, pytest 9.2.0, and the existing environment matched 57 of 58 shared
lock package versions; the only mismatch was typer 0.29.4 vs 0.29.5,
unused by these targeted tests. Full locked environment/whole-suite
regression NOT RUN locally: offline uv sync failed because the required
typer 0.29.5 wheel was not cached. No dependencies downloaded or modified
in the existing environment. Full hosted CI is a separate gate. These
bounded results do not attest native exporters, transport or billing.

### Explicit per-session authoritative source (2026-12-27)

Native OTLP usage still carries no attempt or provider identity, so the
preview does not guess a cross-source join. `reconcile(..., authority={...})`
instead accepts an explicit caller-declared source of record per native
session:

- `SessionAuthority("hook")` admits only hook-attributed observations for that
  session. OTLP observations that would otherwise be attributable are
  counted as `excluded_non_authoritative_source`, never compared or added; OTLP
  spans whose resolved session is hook-authoritative are excluded before usage
  validation, so malformed or invalid usage cannot abort the batch.
- `SessionAuthority("otlp", "openai" | "deepseek")` admits only that session's
  OTLP usage spans. A span with an explicit provider attempt identifier keeps
  the attempt-keyed dedup/conflict contract. Without an attempt identity, the
  preview requires the observed native span chain and uses the length-prefixed
  OTLP span record identity `otlp-record:<traceId length>:<traceId>:<spanId>`
  with the caller's explicitly declared provider. A standalone legacy
  `model-request` record is not admitted merely because it has session, turn
  and record identity.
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
  key. Equal display text in the two kinds cannot coalesce or cause a false
  conflict; repeated attempts still deduplicate and conflict within their own
  kind. `conflicts` keeps its original three-tuple
  `(session, turn, identity)` shape and its legacy withholding meaning: an
  attempt listed there is absent from accepted observations and eligible
  totals. The parallel `conflict_identity_kinds` list records `attempt` or
  `otlp-record` for each entry so equal-text conflicts from different kinds
  remain distinguishable. When a conflict bucket still accepts an eligible
  observation, its non-withholding conflict is published separately in
  `diagnostic_conflicts`, with parallel `diagnostic_conflict_identity_kinds`;
  it is not listed in `conflicts`. A conflict bucket with no accepted eligible
  observation is reported in `conflicts` under the legacy meaning. Records sharing a
  trace/span ID with agreeing ownership evidence but disagreeing usage
  counters become a conflict in their shared bucket; for an eligible span
  differing ownership evidence still raises `ambiguous_otlp_span_identity`.
  A record-index ownership conflict confined to missing-total partial copies
  that no eligible observation uses is contained by the partial handling
  instead of aborting the batch. This includes an
  incomplete duplicate: when it and a complete copy report different values
  for a counter they both carry, the shared bucket conflicts before the
  incomplete copy is dropped. Missing values are never treated as zero or as
  agreement on an unreported counter. Claim comparison is scoped to copies
  sharing both a non-null traceId and spanId; copies missing either record ID
  contribute no record-level claims (complete observations still conflict in
  an attempt bucket when their values disagree). Distinct explicit-attempt
  records with different span identities keep the attempt-keyed behavior
  (complete accepted, incomplete excluded). Partial copies reporting any usage
  counter (even with both totals missing) contribute that claim for same-record
  comparison without becoming eligible. Conflicts are reported
  even when every copy is partial. If the bucket also accepts an eligible
  observation, that non-withholding conflict uses the diagnostic lists; an
  incomplete-only conflict bucket with no accepted eligible observation remains
  in `conflicts`. `otlp_observations` adds observations removed by
  conflict filtering to its exclusion count. Whether a claim conflict withholds
  eligible usage is decided per trace/span record, not just by attempt bucket:
  a conflict whose only claims are missing-total partial copies reports the
  bucket-level conflict in `diagnostic_conflicts` but does not veto another
  record's otherwise eligible OTLP observation (or a consistent hook
  observation in the default cross-source contract) when that observation is
  accepted in the bucket. With no eligible accepted observation the conflict
  remains in `conflicts`. A conflict on a record with admitted accepted or
  incomplete-breakdown claims still withholds the bucket.
- Undeclared sessions keep the unchanged attempt-keyed contract. A
  declaration is never inferred from token totals, times, span order or the
  presence of a hook. It is trusted caller input for this offline preview,
  not telemetry attestation or billing authority.
- A native, attempt-less span in an OTLP-authoritative session without the
  resolvable native chain, model or span record identity stays excluded. A
  complete legacy `model-request` record with an explicit attempt ID keeps its
  legacy span-local identity path and is accepted without a native chain or
  record IDs. Complete counts and the explicit breakdown requirement are unchanged.
  Already unattributable observations remain in their original exclusion
  buckets.

    PYTHONPATH=src python -B verification/codex-plugin-otel/check_authoritative_source.py

The independent truth table enumerates three attempts with six source states
(6^3 = 216) under no declaration, hook authority, or OTLP authority (648
checks) and derives expected sources, identity kinds, exclusion counts and
totals only from the label contract, not from preview output. Sixty-seven additional
oracle cases cover equal-text identities from different kinds, repeated
explicit attempts, repeated fallback records, and divergent usage within each
kind, plus unchanged undeclared-session and non-authoritative exclusion
behavior, contained token-validation quarantine (including counter parse and
alias failures), and the precedence controls for overlong identity, missing-turn
counter errors, huge integer conversion, duplicate usage keys, incomplete
partitions, absent legacy native chains, chain-empty local overlong identity,
hook exclusion before token validation, and missing-turn range/partition
quarantine. Six source mutants
are rejected (ignoring hook authority,
counting hooks under OTLP authority, requiring an attempt ID for authorized
native OTLP, dropping known attempt identity, and removing the structural
identity-kind discriminator, and zeroing the reasoning breakdown). Every one of the twelve falsified results goes
through the same validator as the real cases and is rejected for its intended
diagnostic. Source mutants count only `AssertionError` from the shared
validator; other exceptions surface as harness failures. All earlier bounded
checks remain green. This does not attest a native exporter, provider
identity, transport, or production billing, and no live Codex binary was
exercised for this follow-up.
