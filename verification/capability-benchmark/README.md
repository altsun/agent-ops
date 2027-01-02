# Reproducible offline synthetic capability benchmark (issue #274)

**L2/L3; inactive; synthetic-only.** This directory specifies a versioned synthetic corpus,
a deterministic scorer and a receipt contract for *canned* model outputs. No model is
invoked, no provider API is called, no generated code is executed and nothing is wired into
the runtime, routing, telemetry or release tooling. Issue references are non-closing.

Related: #238 evidence matrix, #269 identity/availability classes, #272 health taxonomy,
#273 canonical model identity. This is a scoring record only: it is not a model ranking,
a statistical estimate, a billing classification, a free-tier/paid conclusion or permission
to dispatch a request.

## Trust boundary

- Inputs are the two JSON documents in `fixtures/`, read-only, bounded to 262,144 canonical
  bytes each and to nesting depth 32 (iterative check, no interpreter stack dependence).
  Unknown keys in either document, a task or a response record are rejected
  (`unexpected_key`). Non-finite numbers in either document are rejected as
  `document_not_serializable`, including when a JSON expected value also has
  non-string keys. JSON expected values must use strict JSON values. A
  canonicalization failure is `invalid_expected` only when non-string keys in a
  JSON expected value are the sole cause.
  Caller-supplied runner metadata must be exactly `{name, version, seed}` with
  `name: canned-fixtures`, a non-empty string `version` and a non-negative integer
  `seed`; any other shape is rejected with `invalid_runner`.
- Outputs are canned strings. The scorer compares text; it never evaluates, imports or runs
  candidate output. `tool_call_description` tasks describe inert calls and carry no executor.
- No network, credential lookup, filesystem discovery, logging sink, clock or random source
  is used. The receipt is a pure function of the two documents plus the runner metadata.
- Fixtures and prompts are invented; no private data, raw provider content or credentials.

## Corpus format (`capability-benchmark-corpus.v1`)

| Field | Contract |
| --- | --- |
| `schema` | exactly `capability-benchmark-corpus.v1` |
| `corpus_version` | non-empty string |
| `seed` | non-negative integer (recorded, not used for randomness) |
| `tasks[]` | ordered fixture list; each has `fixture_id`, `category`, `rubric`, `prompt`, `expected`, `digest` |
| `fixture_id` | `^[a-z0-9][a-z0-9-]{2,31}$`, unique |
| `category` | `arithmetic`, `data_transform`, `instruction_compliance`, `tool_call_description` |
| `rubric` | `exact` (expected is a string) or `json` (expected is an object) |
| `digest` | `sha256:` over the canonical JSON of `{fixture_id, category, rubric, prompt, expected}` |

A task whose `digest` does not match its own content is a binding failure: the whole run is
rejected with `corpus_digest_mismatch` instead of scoring.

## Response format (`capability-benchmark-responses.v1`)

Each record has `fixture_id`, `attempt_id` (`^[a-z0-9][a-z0-9-]{0,31}$`), `status`
(`ok`, `timeout`, `capacity`, `error`, `incomplete`), optional `output` (string),
required `latency_ms` (non-negative integer or null) and required exact-shape
`tokens` (`{input, output}` with both keys present; each a non-negative integer or
null; `null` is UNKNOWN and is never coerced to zero). Missing, empty, partial or
extra token shapes are rejected with `invalid_tokens`; unknown record keys are
rejected with `unexpected_key`.

Identity rules, each producing a closed rejection code:

- one attempt per fixture (`duplicate_fixture_attempt`, `duplicate_attempt_id`);
- unknown fixture ids are rejected (`response_unknown_fixture`);
- invalid status, token, latency, rubric, category or expected shapes are rejected.

## Rubric and error taxonomy

Only well-formed scored outputs enter accuracy. Verdict, availability and correctness are
three separate axes.

| `status` / condition | `verdict` | `availability` | `correctness` | `reason` |
| --- | --- | --- | --- | --- |
| `ok`, output equals expected | `CORRECT` | `AVAILABLE` | `CORRECT` | `exact_match` / `json_match` |
| `ok`, output differs | `INCORRECT` | `AVAILABLE` | `INCORRECT` | `exact_mismatch` / `json_mismatch` |
| `ok`, output cannot be parsed under the rubric | `MALFORMED` | `AVAILABLE` | `MALFORMED` | `malformed_json` |
| `timeout` | `NOT_SCORED_TIMEOUT` | `TIMEOUT` | `UNKNOWN` | `timeout_not_scored` |
| `capacity` | `NOT_SCORED_CAPACITY` | `CAPACITY` | `UNKNOWN` | `capacity_not_scored` |
| `error` | `NOT_SCORED_ERROR` | `ERROR` | `UNKNOWN` | `error_not_scored` |
| `incomplete` | `NOT_SCORED_INCOMPLETE` | `INCOMPLETE` | `UNKNOWN` | `incomplete_not_scored` |
| no attempt recorded | `NOT_RUN` | `UNKNOWN` | `UNKNOWN` | `no_attempt_recorded` |

- `exact`: Unicode-exact comparison after trimming leading/trailing whitespace; case,
  punctuation, leading zeros and internal spacing are significant.
- `json`: one strict JSON object (duplicate keys and non-finite constants rejected), compared
  by canonical form so `1` and `1.0` are distinct types. Non-object roots are `MALFORMED`.
- `billing_class` is always `UNKNOWN` in the receipt; no class is inferred from status codes.
- Accuracy is reported as exact counts `{correct, valid_scored}` where `valid_scored` is
  `CORRECT + INCORRECT`; `MALFORMED` and unscored attempts are excluded and counted
  separately. Latency is copied metadata, excluded from the deterministic comparison.

## Receipt (`capability-benchmark-receipt.v1`)

Schema: `schemas/prototypes/capability-benchmark-receipt.v1.schema.json` (Draft-07,
inactive prototype; not registered as a wire or telemetry schema). A rejected run carries
`admitted: false`, closed `violations`, empty `results` and `summary: null`.

## Reproduce

From the repository root, with the project virtual environment (Python 3.12+):

    python verification/capability-benchmark/check.py
    python -O verification/capability-benchmark/check.py
    python -m pytest -q -p no:cacheprovider tests/test_capability_benchmark.py tests/test_provider_billing_classification.py tests/test_harness_redaction_preview.py
    python -m ruff check --no-cache verification/capability-benchmark tests/test_capability_benchmark.py

Both commands are offline and read only the repository.

## Independent oracle and controls (what `check.py` proves)

- Oracle: `ORACLE` and `ORACLE_SUMMARY` in `check.py` are literal expected outcomes derived
  from the tables above, independent of `benchmark.py`; the scorer output must equal them
  exactly, field by field.
- Deterministic replay: two runs must produce byte-identical canonical receipts.
- Non-vacuity: every verdict code, availability state and correctness state must occur in
  the shipped fixture results.
- Schema: both the admitted and a rejected receipt must validate against Draft-07.
- Controls (128): tampered digest, duplicate fixture id, unknown category/rubric, invalid
  expected, non-string expected key, mixed string/non-string expected key
  (`invalid_expected`, not `document_not_serializable`), mixed-key combined with NaN prompt,
  NaN/Infinity expected value, NaN response token, a non-serializable prompt, a NaN hidden
  by a stringified-key collision, or a non-string key outside that expected value
  (all stay `document_not_serializable`),
  oversized document, deeply nested document
  (`document_nesting_exceeded`), unsupported schema, empty `corpus_version`, duplicate
  attempt id, second attempt for one fixture, unknown fixture, invalid status,
  negative/float/bool tokens, empty/partial/extra/missing tokens, negative/missing latency,
  unknown keys in corpus/task/responses/record, NaN/Infinity in corpus/expected/response
  documents (including expected values with matching legacy digest), invalid runner
  metadata (not an object, missing/empty/extra keys, wrong name/type, negative/bool seed)
  plus a valid runner positive control, duplicate JSON keys, non-object JSON, empty JSON
  output, deeply nested JSON output, whitespace trim, leading zero, JSON type strictness,
  case sensitivity. Each asserts the intended rejection code, admission or verdict, not
  just a non-zero exit.
- Mutations (18, compiled in memory from `benchmark.py` source): flipped comparison, removed
  trim, capacity/timeout reported as AVAILABLE, disabled digest check, missing result as
  INCORRECT, unknown token coerced to zero, disabled duplicate detection, malformed mapped
  to INCORRECT, disabled duplicate-key guard, empty version accepted, recursion guard
  removed, nesting guard disabled, runner validation disabled, non-finite serialization
  allowed, unknown corpus key guard disabled, token shape guard disabled, mixed-key mapping
  removed. Every mutant must change the observed result. Seven additional actual diagnostic
  mutants must change their named exact-reason witness without raising an exception.
- `fixture-metadata.json` marks every fixture, checker and test file as synthetic
  (`"synthetic": true`), outside the production envelope.

## Diagnostic fidelity follow-up (PR #284, refs #274)

**L2 diagnostics only.** The original published correction at `206df3a8` rejected the
inputs but remapped unrelated mixed-key prompt/response maps and a string/integer key
collision that silently hid NaN; a cyclic response raised `RecursionError`. All four were
reproduced using invented values on the unchanged revision. Clare’s descendant `0577f386`
fixed those four, but replaced original string keys with tiny generated names: a 262,145-byte
string key beside an integer key, a non-finite key and an unsupported tuple key each still
returned `invalid_expected`. All three were independently reproduced on that exact remote
source blob. The correction does not
normalize actual scoring inputs or alter any result on accepted fixtures. It probes *only*
JSON-rubric expected-object subtrees when the corpus itself failed canonicalization and
the original response passed its existing independent canonical/depth/size check. It
preserves values, refuses unsupported/non-finite keys and refuses any collision of the
JSON scalar key spellings (including otherwise valid values). An ambiguous probe retains
`document_not_serializable`; no key or child may be overwritten to obtain a clean probe.
No unrelated prompt, response, task or document field is repaired. The original depth
bound applies before probing, and the normalized probe must pass the existing size and
serialization bounds. Earlier corpus rejection retains its precedence over later response
or runner checks; invalid runner metadata by itself still yields `invalid_runner`.

`control_cases` includes an independently specified 9 × 7 causal matrix: pristine, mixed
and nested mixed, collision and hidden-invalid-child cases, unsupported/nonfinite key
and null collision, crossed with no interference, unrelated mixed prompt/response,
nonfinite response, cyclic/deep response and oversized response. Literal expected
outcomes follow the above contract, not the probe implementation. One admitted pristine
world, two isolated key-only diagnostic worlds, and sixty other rejections witness
non-vacuity. Exact closed reason/admission is checked for every world (FP/FN/wrong reason
0/0/0); 3 additional witnesses exercise invalid runner precedence, cyclic expected and
oversized normalized expected. Four additional independent byte controls construct original
string-key canonical-size bounds at 262,143, 262,144 and 262,145 bytes (the first two
refine, the third does not), plus a string key alone larger than the cap. The targeted exact-reason mutants allow collisions,
ignore the original response, normalize unrelated prompt keys, omit probe size bounds,
shorten original string keys, or coerce nonfinite/unsupported keys.
All seven must change the named rejection reason rather than crash. The prior 18 source
mutants, full literal scoring table and deterministic receipt remain required. The scorer
recursion mutant is anchored to its original output-parser exception, not the new probe.

## Observed results (2027-01-02)

Windows Python 3.12.0, existing project-pinned environment: `check.py` normal and `-O`
PASS (13 fixtures, 128 controls, 18/18 historic mutations + 7/7 targeted exact-reason
mutations, deterministic replay and Draft-07 receipt schema). Focused pytest including
benchmark, provider billing classification and harness redaction: 15 passed. Scoped Ruff
PASS. WSL Python 3.10.12 normal and `-O`: same literal fixture oracle, all 128 controls and
seven exact-reason mutations PASS. WSL `jsonschema` absent; full schema/legacy mutation and
pytest invocation NOT RUN there. No install or external traffic. The earlier local draft on `206df3a8` exposed a stale recursion mutant anchor (FAIL);
exact scorer target corrected. No prior author control was removed.

To replay the WSL stdlib subset, from repository root (repeat with `python3 -B -O -`):

```sh
python3 -B - <<'PY'
import runpy, sys
m = runpy.run_path("verification/capability-benchmark/check.py")
s = m["SOURCE"].read_text(encoding="utf-8")
c = m["load_json"](m["FIXTURES"] / "corpus.v1.json")
r = m["load_json"](m["FIXTURES"] / "responses.v1.json")
b = m["load_module"](s, "benchmark_wsl")
receipt = b.score_run(c, r, m["RUNNER"])
if (m["table_of"](receipt) != m["ORACLE"] or receipt["summary"] != m["ORACLE_SUMMARY"]
    or m["run_controls"](b, c, r) or not m["run_diagnostic_mutants"](s, c, r)):
    sys.exit(1)
print("PASS: stdlib 13 fixture oracle, 128 controls, 7 targeted source mutants")
PY
```

Full repository pytest, hosted CI, live model/provider benchmarks, runtime routing,
billing and production: NOT RUN / not applicable to this inactive synthetic change.
No UI is changed. Finite bounded witnesses do not prove arbitrary Python object
subclasses or malicious in-process callers; the supported fixture domain is inert
JSON plus the explicit malformed synthetic controls.

## Limits

- One 13-fixture, 12-attempt invented corpus exercises scoring and taxonomy, not model
  quality. No statistical claim, no ranking and no cross-model comparison is supported.
- The canned responses are authored by hand; they demonstrate the scorer, not provider
  behaviour. Any live benchmark requires separate bounded owner approval.
- Latency and token values are canned metadata; no measurement method is verified here.
- Unknown is preserved as `null`; absence of an attempt is `NOT_RUN`, never a quality fail.
