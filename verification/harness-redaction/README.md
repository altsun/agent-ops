# Shared harness redaction/minimization preview v1 (issue #270)

**L3 (privacy boundary); inactive; synthetic-only.** This is a versioned
contract, output-schema and deterministic helper experiment, not a capture
pipeline change, live adapter, authentication claim, or permission to publish
data. It does not change telemetry-event.v1, pricing, identities, retry
behavior, local storage, report routing, installation or existing exports.
See #247 for actual end-to-end minimization across retries/recovery and #214
for separate policy receipts; #212 capability discovery and #241 cardinality
remain independent. Issue references are non-closing.

## Specification and trust boundary

The prototype is deliberately placed under verification, not installed as a
harness or production CLI. Its only supported acceptance entry point is
`check.py`, which invokes `project(raw, surface)` and
`emit(raw, surface, inert_sink)` against invented fixtures in memory.
There is no file reader, real input option, provider, credential lookup,
network, logging, persistence or native harness hookup. The caller-supplied
surface and harness labels are model inputs, not independently authenticated
claims. Synthetic output carries the immutable discriminator
`"evidence":"synthetic_only"`; it must never be used as the v1 event or proof
that a live sink is safe.

### Input admission

- Exactly bytes containing a UTF-8 JSON object; no coercion or object
  rendering. Bounded input 4,096 bytes, depth at most 8 (root depth 0),
  at most 128 nodes (including object member keys), no duplicate names
  anywhere, no nonfinite numbers, unsupported long integer lexemes,
  invalid UTF-8 or unpaired surrogate strings. A finite float may occur
  inside a discarded private subtree but cannot become an approved count.
  Bounds failure suppresses the record. JSON parse/shape failures never
  return exception text or the offending name/value.
- The surface argument must be one of local_capture, diagnostic,
  error_summary, persistence. The object requires harness (codex or
  deepseek_harness) and status (completed, failed, cancelled, unknown).
  These labels follow the existing finite v1 vocabulary; even these labels
  are NOT evidence of integration.
- Optional event_kind is one of model.request.finished, session.started,
  turn.stopped, session.ended, session.interrupted. Optional http_status
  is null or a strict integer 100-599. Optional usage is null or a nonempty
  object of the five bounded count fields input_tokens, cached_input_tokens,
  output_tokens, reasoning_output_tokens, cache_write_input_tokens. Each
  is null (unknown, not zero) or an exact integer 0..9,007,199,254,740,991.
  Booleans, numeric strings, fractional or floating-valued counts are not
  coerced. This is descriptive metadata, not a usage-accounting or billing
  assertion; no missing value is invented. Extra usage fields, semantics,
  pricing or arbitrary labels are unsupported.
- Known omitted names are an explicit closed vocabulary in projection.py:
  credentials, authorization, headers, prompt/response, textual errors,
  URLs/paths, raw identity fields and model/version/alias text. Their entire
  value is discarded at either admitted object level, regardless of shape
  or repetition; only one literal redaction marker is emitted. A discarded
  subtree does not admit any of its contents, including nested unknown
  names. The full input still passes strict JSON/shape limits. Any unknown
  field outside such a discarded subtree suppresses the whole record,
  including case variants. Unsupported harness/type/enum suppresses the
  record, never guesses. There is no pattern-based secret detection,
  redaction by substring, hash of private values, dynamic key or free-text
  placeholder.

### Output and failure policy

The versioned [output schema](../../schemas/prototypes/harness-redaction-preview.v1.schema.json)
defines a closed object with no extra properties. Projection constructs a new
object from fixed field names, finite enum strings, typed bounded integers,
null, and the literal `redaction: none|omitted_sensitive` marker; all other
input text is structurally excluded. Payload is canonical compact ASCII JSON
with sorted keys, at most 512 bytes. A non-projected result contains only a
fixed code and no payload. Codes: projected, unsupported_surface,
invalid_input, input_limit, unknown_field, unsupported_harness, invalid_field,
output_limit. The last is a defensive assertion of the proven grammar bound.
Unknown/malformed raw structure is suppressed, never persisted.

Only emit sends bytes to an injected sink. There is at most one invocation
for a projected record, none for a suppressed one. Ordinary projection
exceptions are reduced to projection_failed; ordinary sink exceptions are
reduced to sink_unconfirmed (it may already have accepted the sanitized
bytes), with no retry, exception rendering or raw fallback. A projected
result is not durable acceptance. This helper never prints/logs and does
not intercept process termination, OS failures or deliberate interrupts.
The caller owns user-work fail-open policy; this experiment demonstrates
exception containment only at its synthetic interface.

### Safety argument and bounded formal model

Let the admission domain be a JSON tree with the declared structural bounds,
and let A be the finite approved field grammar above. For every admitted
root, the output builder begins with only literals and the admitted harness,
surface and status enum. Each optional extension is either absent, a checked
finite enum/null/bounded integer, or the usage object constructed by iterating
keys from the finite count vocabulary and excluding private keys entirely.
Induction over the optional extensions (and count-map entries) therefore
keeps the output in A; no arbitrary text or key can enter A. Serialization
does not introduce input-dependent characters outside those checked values.
This argument assumes exact built-in types, helper/source integrity, and
trusted provenance for the approved typed metadata. It is not a proof that
arbitrary secrets cannot have values equal to approved enums/numbers or
that a future runtime adapter supplies trustworthy metadata.

The maximum compact serialization in A contains every optional field, the
longest finite approved string at each position, all five count fields with
16-digit maxima, and omitted_sensitive. Its literal independently serialized
known-answer witness is 415 bytes, below 512; optionality, null and smaller
numeric values cannot increase that bound. The bound is about this schema,
not arbitrary JSON. The output_limit guard is unreachable under the
current grammar by construction, and is not counted as a reached control.

For the synthetic sink invariant, the state machine is initial -> projected
or suppressed. Only projected carries bytes in A; emit makes its sole
sink call on that path, then returns normal or unconfirmed. Suppression
returns before the call. An ordinary projection exception returns a fixed
code before the call. No retry transition exists. Non-vacuity: actual
admitted, redacted, suppressed, before-write and after-write fault witnesses
are executed at the same interface.

The independent checker enumerates the full finite cross product of four
surface labels, two harness labels, four status labels and twelve literal
input perturbation classes (384 worlds); each has an independently authored
expected code and exact known-answer bytes or no bytes. It does not import
the implementation's predicates or derive output from its results. 117
additional literal controls include every 37 declared private fields at both
admitted levels, alternate event kinds, exact and exceeded bounds,
nested/repeated invented non-secret canaries, malformed duplicates/encoding,
strict typed count and null/zero distinctions, direct sink/projection faults.
The 3 fault controls are separate. The checker observes actual payloads,
inert sink writes (including call count), return codes and empty stdout/stderr.
It also runs the selected actual source mutants against reason-specific
known answers. Schema validation uses the existing independent Draft 7
validator, not the implementation. This finite model does not cover every
possible JSON tree or actual harness's native behavior; shared assumptions
are the contract vocabulary, canonical JSON grammar and trusted test fixture
construction. Numeric metadata could encode identifiers; source-level field
provenance is required before any real adoption, and no broader secret-
absence claim follows from canary absence.

## Sink/adapter inventory at exact base

Source-only inspection, pinned Agent Ops
`9ef7de23fcdb1521ea60767c36d1a785e2cbe111` tree
`e779516e44477fe1e7f812c772b59eb706fca1dd`. Existing public
[privacy audit](../../docs/telemetry-export-privacy-audit.md)
(blob 83b8d7f4f83ba967a48d06fc7e0b42660b4a0080) describes export
file-permission privacy and its synthetic evidence/limits; it is not evidence
that data content is universally redacted. Reuse that source inventory and
the existing [report error privacy](../report-error-privacy/README.md)
(blob c5d21c6288ab2d8d436941161193da8b634bdd2b) bounded error-code proof
without modifying or rerunning historical evidence. "Observed" below means
static source only. Existing tests/proofs are scoped historical evidence,
not renewed runtime acceptance of this prototype.

| Surface / source (base blob) | Existing control observed | Prototype capability / current evidence |
| --- | --- | --- |
| Codex CLI capture: src/agentops/capture.py (9b4faac64e6d8cb619b264e0ed8b339897a7263c), normalize_native/main | Bounded input and normalization, outbox capture; fixed failure code | Synthetic local_capture supported; native hook enforcement UNVERIFIED/HOLD |
| DeepSeek Harness offline import: src/agentops/dsh_import.py (0359bf91bc37c6e55426a4783575c3c3f4a0f5b9), dsh_session_reader.mjs (e80a3df1e4009c03796d0f88ec1a7c54ab42fe3c) | Reader metadata/usage mapping, fixed-code diagnostics, local outbox | Synthetic label supported; native/log import enforcement UNVERIFIED/HOLD, no real session read |
| OTLP preview: src/agentops/otlp_preview.py (734e55b401d28fe110810407d833f9b5ff0fab79) | Scoped preview/observation logic | Native bridge/persistence UNVERIFIED/HOLD; no actual OTLP |
| Local SQLite/spool/recovery: src/agentops/storage.py (fbe0ae066264b4a21b1f5e317fb9eb146473a57c), insert/capture/import_spool | v1 event validation and canonical bytes; fallback same event identity | Synthetic persistence sink only; actual outbox and recovery UNVERIFIED/HOLD (#247) |
| Local diagnostics, same storage.py diagnose | Fixed-code caller convention; SQLite or minimal warning file | Synthetic diagnostic sink only; actual callers, failure writes and logs UNVERIFIED/HOLD |
| Retry/transport: src/agentops/transport.py (3701d09a99457d0ec5aa2089d46c16e19cea6838) | Retry result/error code paths and local diagnostic | Synthetic error_summary only; real retries/network/recovery UNVERIFIED/HOLD (#247) |
| API ingest/reject: services/api/src/index.ts (c3c15adbb5f5513a8cc52426aec7e2a283270c5b), validation/telemetry-event.cjs (c4ccaccf9565bcff2a2e3ef8147af0f053f8caa2) | Bounded body, v1 validation, fixed rejection codes | Hosted rejection/logging UNVERIFIED/HOLD, no remote call |
| Central reports cost/usage: src/agentops/report_response.py (672208160bc49e56739c3ff58c7c4bb8618e3076), cli.py (8d24eb74104dfddbdf7b4c8ce596abcb731c6073) | Historical report-error-privacy proof of fixed failure codes; successful response handling outside it | Synthetic error_summary only; live reports UNVERIFIED/HOLD |
| CLI export/logical backup: src/agentops/management.py (2ffc48b4685cf4ba2d231fa271c9ce5284241080) and cli.py | Existing private-export audit/verifiers; file permission/publication scope only | Existing historical files and Windows ACLs not retested; content minimization UNVERIFIED/HOLD |
| Central database and aggregate dashboard: services/api/src/database.ts (270e119ab5dc921a9ba5644b608bbb0008bd82ac) | Existing reporting/query implementation | No live DB/aggregate/publisher acceptance; UNVERIFIED/HOLD |
| Codex VS Code/Desktop/cloud, Claude Code, OpenClaw, Grok Build, Gemini, other/unknown harnesses; OS/native logging, project custom hooks, redirects or externally configured sinks | No exact activation/enforcement evidence in this experiment | Unsupported; HOLD/UNVERIFIED, not compatible by name or central helper presence |

For future adoption, each proposed hook must establish actual adapter
capability, exact native version/surface and trusted provenance for approved
fields, then exercise its capture, outbox/spool, API rejection, retry/recovery
and diagnostics with synthetic-only isolated data and inspect actual persisted
bytes. Existing v1 event identity and delivery semantics need separate
privacy review; this diagnostic projection must not replace that schema or
destroy required identity fields. Only the user-approved scope may then be
activated/distributed. No live or production test is authorized here.

## Reproducible evidence on this source

Run from repository root using already installed project dependencies:

```text
python -I -B verification/harness-redaction/check.py --schema
python -I -B -O verification/harness-redaction/check.py --schema
python -I -B -m pytest -p no:cacheprovider -q tests/test_harness_redaction_preview.py
ruff check --no-cache src tests verification/harness-redaction
```

Windows native Python 3.12.0 / existing project jsonschema 4.26.0 and
pytest 9.2.0, Ruff 0.17.8: both normal and optimized check executions
exit 0, actual schema validation 214 accepted output records and 13
rejected literal negatives each; pytest 1/1 in 0.47 s; lint exit 0.
An initial prototype-only lint run identified five line wraps (CI-scope
src/tests was already clean), corrected before this exact proof.
With `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, no cache or new dependency.

```text
unshare -Urn python3 -I -B verification/harness-redaction/check.py
unshare -Urn python3 -I -B -O verification/harness-redaction/check.py
```

WSL Ubuntu 22.04 / Python 3.10.12 (portable standalone checker, not the
project-supported Python 3.12 runtime), fresh no-network namespace:
both exit 0. jsonschema and pytest not available there, so schema validation
and wrapper pytest NOT RUN on WSL; no acquisition. Same exact helper SHA-256
a5a088e1d000a0104faf296f43b68bddb9ecc36af033b9f5f638d48cc0f77f79.
Checker SHA-256
7c8eb5496557fca2e44aac18bbacf69abb5daca91002008468f399363b9520a4,
schema SHA-256
ffda4f91e5208d0b88e4716e86007f0a0232cfa00a7ff254c82e3a6d2566ac73,
wrapper SHA-256
6e8faef1f52dbf9ee0bccf5e6de8bbfb97fb943f1233722d45e6cb9c2f64d5ec.

All four final verifier executions: 384 bounded worlds +117 literal
controls (214 positive, 287 negative), 3 distinct fault controls,
FP=0 FN=0, known invented canary leaks=0, reason mismatches=0,
15 actual source mutants killed, zero selected survivors. Mutation targets:
root/nested omissions, unknown root/nested guard, enum validation,
exact count type, over-redaction of approved HTTP status, raw sink bypass,
duplicate keys, input/depth/node bounds, unsupported surface, sink/projection
fault status. Each uses an actual targeted witness; the omission/bypass
mutants additionally require actual canary leakage. These counts are unique
bounded fixtures, not summed across executions. The real maximum synthetically
observed output is 415 bytes; input-limit witnesses include exactly 4,096
bytes and one extra byte. Only approved fixed numeric/enum fields survive
and null stays distinct from zero. No raw fixture values are printed.

No real harness, credentials, transcripts, providers, native logs, DB,
browser, consumer distribution, deployment, production data, actual
file/sink permission acceptance, or full hosted CI was run. No UI change
(screenshots not applicable). The L3 finite model/structural proof and
negative controls validate this inactive implementation only. Independent
exact current-base review is required before any PR/merge; subsequent
runtime adoption and #247 end-to-end acceptance are separate HOLD.

## Exact current-base continuation after #277 (7eef43a8)

The independently reviewed initial five-path prototype tree
`902e2007af14d48ada82826e7274fbb169692189` on base
`9ef7de23fcdb1521ea60767c36d1a785e2cbe111` was preserved.
Its binary full-index patch SHA-256
`4e5cf5c13156e4cbbafbc8ff6f23745f7f94a3264b37856f81b41154f13b3f92`
applied cleanly to isolated source on newly signed main
`7eef43a876946fecc91082add703a453d4173961` (tree
`8b39f6f844842e92ae1c6451cc1d11bbfe2f64e5`, normal #277 merge).
All five candidate blobs matched the original staged tree before this
receipt; the new source tree before appending it was
`8dcfc7f6b268855ee258ebc0e85772fcaf473694`. The seven #269/#277
billing-classification files are disjoint and all seven retain exact new
main blob identities. Twenty-four historical inventory, policy,
wire-contract, lock, dependency and ordinary CI source blobs were
individually compared and match the original base. No prior receipt
or checker/schema/runtime bytes changed, and no caller or registration
path is in this patch.

Repeated the exact checker commands above: Windows Python 3.12.0,
jsonschema 4.26.0, normal/-O both exit 0; 214 valid schema outputs
and 13 literal schema negatives. Native focused pytest 1/1 0.47 s;
Ruff 0.17.8 focused on the new test and verification files exit 0.
All three distinct prototype schemas in schemas/prototypes were
enumerated and independently meta-validated using jsonschema's
validator_for(schema).check_schema(schema); that does not establish
runtime registration or actual live authority. WSL Python 3.10.12
unshare -Urn normal/-O both exit 0, same results; jsonschema and pytest
unavailable on WSL, NOT RUN, no acquisition. All earlier current-source
bounded counts, known-answer results, max 415-byte witness, 15 mutations
killed and FP/FN/leak/reason counts remain identical; do not sum repeated
executions as new unique worlds. No full unrelated test suite or hosted CI
was triggered by the rebind. The new main's separate successful #277 CI
and CodeQL are not acceptance of this staged candidate.

Only this append-only receipt is new relative to the previous five
candidate blobs; all source/proof/schema hashes above remain exact.
Actual harness enforcement, credential/metadata provenance and all real
capture, retry, logging, persistence and deployment remain UNVERIFIED/HOLD.
Fresh designated independent review on this exact current base, source PR
gates and separate scoped runtime acceptance remain necessary.
