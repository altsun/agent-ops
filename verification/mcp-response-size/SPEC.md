# Verification specification (L3) — offline MCP size model

This is an independent, synthetic-only verification prototype, not a collector,
runtime package, schema migration, hook, telemetry integration or provider adapter.
The prior audit artifacts were initially imported from the local audit; the
independent review identified a numeric representation mismatch. This revision
updates the two verifiers and scope/receipt only. No provider call,
project telemetry, private identity, storage, deployment or token-to-cost inference
is authorized by this model.

## Contract and boundaries

The proposed finite projection has two distinct measurement kinds:

* reported_compact_jsonrpc_bytes: a reported observation whose measurement
  boundary is the compact serialized UTF-8 JSON-RPC message (as documented by
  mcp-handler), not necessarily the bytes physically sent on a wire.
* synthetic_utf8_sample_bytes: a short invented string encoded as UTF-8,
  never interchangeable with the first kind and not itself a provider result.

For a proposed scalar record (kind, value), its result is exactly
(kind, state, bytes) with no additional fields. An unsupported kind yields
(unsupported, invalid, null). A supported kind plus an absent/null scalar
yields (kind, unknown, null). A finite post-parse numeric value which is
mathematically integral and in [0, 2^53-1] yields (kind, known, its canonical
integer value); all other values yield (kind, invalid, null). Booleans,
strings, non-integral or nonfinite numbers, and unsafe values reject. Integral
floating representations (such as parsed JSON 1.0 or 1e0) are accepted in
both languages. Zero (including negative zero) is canonicalized to positive
integer 0, not absent. Extra fields cannot be projected. This is a post-parse
contract: it cannot infer wire spelling or recover precision lost by parsing;
future wire-level precision requirements would need separately verified parsing.
A valid scalar does not authenticate or establish provider provenance.

A batch is a finite sequence of already-projected records, unique by fixture
construction, with no duplicates/replay assertion. For each supported kind
separately, let K be the ascending list of its known values and U/I be its
counts of unknown/invalid values. Report exact known/U/I counts; if K is empty
total and quantiles are null. Otherwise total is the decimal representation
of the mathematical sum of K; P50/P95 are K[ceil(p*|K|)-1] with p=.5/.95.
Do not pool measurement kinds, include unknown/invalid values in denominators,
or equate empty total with zero. Unsupported kinds never enter a supported
group. No external source authority or event deduplication is modeled.

The Unicode subcheck is separate: count UTF-8 code units in synthetic strings
only, rejecting an isolated surrogate. This does not estimate JSON envelope,
compression, truncation, provider delivery, model tokens or context usage.

## Finite independent oracle and verification evidence

The JS executable exhaustively crosses an independent literal set of 15 scalar
values with two supported kinds and one unsupported kind (45 worlds), plus 14
literal shared JSON numbers/type boundaries crossed with the same three kinds
(42 worlds, 87 total). The expected validity class and exact value are written as fixture facts independent
of the implementation under review. It reports FP/FN and exact mismatch count,
checks full output shape including negative-zero canonicalization, and rejects
eight targeted source mutants. The
six aggregate batches have explicit expected outputs independently calculated
from their literal inputs; they kill five targeted aggregate mutants. Known
zero, unknown, invalid, unsupported, both domains, empty, nonempty, nearest
rank, and a total exceeding the JS safe range are each reachable. The odd
overflow witness is necessary; the even-total control alone did not kill that
mutant. Eight Unicode literals plus one isolated-surrogate refusal use known
UTF-8 byte counts. Python supplies SUPPLEMENTARY independently expressed
84-world/6-batch/8-literal confirmation (42 shared JSON boundary worlds, no
undefined value in Python), with a legacy float-rejection counterexample and
two canonical integer controls, guarded against optimized execution. It is not a second independent source of provider
truth. The two language models share the same fixture assumptions and bounds.

This is bounded model checking plus mutation and known-answer controls, not a
universal proof, an actual interface or provider integration acceptance. The
entire model is deliberately isolated from the application runtime. Potential
future integration needs explicit reviewed source identity, allowed attributes,
duplicate/replay behavior, privacy, retention and real interface acceptance
under separately approved scope. Do not introduce a generic "MCP" event or
billable usage from this preview.

## Reproduction

From this directory, run the three commands listed in README.md; expected
normal and optimized results, native versions, and current exact SHA256 receipts
are in RECEIPT.md. This folder is not auto-executed from application or CI
workflows. Its eventual merge would not enable collection or network access.

Review base: 3881e4dda8e16dbbb170b177ffebbab5d755b4e4. Historical
audit source and primary links are listed in README.md. No change to #151,
existing telemetry schemas, capture code, engineering computation or workflows.
