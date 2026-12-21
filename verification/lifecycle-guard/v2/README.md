# Lifecycle Guard v2: channel-scoped model evidence (synthetic only)

Scope: additive, offline L3 verifier experiment at Agent Ops baseline
`52df984df810edd246d29111399494ce147d89ac`. The existing P0 classifier and its
verification remain unchanged. Do not connect v2 to CI, API, telemetry,
database, pricing, routing, or merge gates. This is a fixture contract, not
a production wire schema or evidence of any provider's rollout.

## Contract and disposition

- Use an explicit UTC date and exact `subject`:
  `provider`, literal case-sensitive `model_id`, `channel` (`api`,
  `copilot`, or `local`), `surface`, and `region`. A Copilot model-picker
  observation does not establish an API endpoint contract or a third-party
  provider price; a local artifact observation establishes neither. Unknown
  channel or unrecorded provenance is not guessed. The adapter hands P0 an
  exact-subject equality partition, not a concatenated string or inferred alias.
- `status`: active, deprecated, eol, eos, shutdown, archived. Unknown is an
  **output** for unsupported/conflicting evidence, not affirmative evidence.
  `notice_date` records a dated announcement if known, rather than the site
  publication day or verification/observation day; it may be null for direct
  observations. The shutdown status puts its date only in `shutdown_date`;
  other statuses use `effective_date`. `precision` says `exact`, `earliest`
  (only lower bound), or `ambiguous` (both date fields null). An earliest,
  ambiguous, future-only, adverse, or contradictory claim never yields observe.
- `replacement` names an exact alternative subject or null, separately
  corroborated along with notice date across in-scope receipts. It describes
  evidence, **not** a routing rule, alias binding, availability proof, price,
  or authorization. An explicitly named cross-channel replacement does not
  transport any lifecycle or price facts across channels. P0 retains distinct
  current/terminal/future milestones and synthetic freshness rules; no state
  turns into a global "supported" or "safe" conclusion.
- Provenance keeps publisher/observation dates, source URL, expected SHA-256
  over exact snapshot bytes, declared origin lineage and role; P0 requires
  primary and corroborating material with distinct lineages, URLs, and
  digests. Raw snapshot bytes go in, not out. Both schema/runtime are synthetic
  only and permit reserved HTTPS .example provenance labels, never fetched.
  The schema describes shape; the adapter/P0 additionally check chronology,
  digest, canonical base64, freshness, scope, and evidence agreement. Digest
  and distinct lineage labels do **not** prove authenticity, true independence,
  or that the receipt text makes the normalized claim. A later curator would
  have to prove those independently before importing a real provider record.
- Historical pricing is a **separate** effective-date ledger keyed by the
  billed provider, verified served model ID, product/meter, currency and
  validity interval. Never close old intervals based on lifecycle classification,
  inherit price from a display alias, or treat an uncorroborated replacement as
  billing evidence. This prototype accepts no pricing/alias fields, reads no
  pricing inputs, writes no pricing files and emits no rate or billing verdict.

## Offline receipt and commands

From the repo root, Python 3.12+ and standard library only:
```sh
python3 -I -B verification/lifecycle-guard/v2/model_dossier.py \
  < verification/lifecycle-guard/v2/example-active.json
python3 -I -B verification/lifecycle-guard/v2/verify_model_dossier.py
python3 -I -B verification/lifecycle-guard/verify.py
```

Exit 0 means `observe` for a narrowly corroborated synthetic active fact,
not production or merge approval. Exit 2 means `review` and includes unknown
as well as adverse states. Syntax failure also yields review; empty evidence
does not pass.

The independent oracle uses a four-cell scope eligibility table defined from
injected subject labels and a separate literal timeline truth table, then
enumerates role-assigned metadata labels rather than parsing or rediscovering
the adapter's dates, keys, or decisions. Across API/Copilot/local and both
receipt orders: 216 scope checks (6 observe, 210 review), and 7,680 milestone
checks (360 agreements, 3,960 contradictions, 3,360 malformed chronology).
Known active plus different subject/channel, missing evidence, same origin,
future/earliest shutdown, conflicting replacement and invalid inputs are
reachable witnesses; four weakened-gate mutations fail controls. This is
exhaustive only for the documented finite families, not an unbounded proof.
Common assumptions: UTC calendar days, literal known scope labels and synthetic
P0 freshness policy. Direct application regression is also tested via 12
CLI stdin cases, counting output/exit as the real interface, and byte-equal
read-back of an untouched synthetic retired-price record. Both deliberate
read-only fence faults are rejected at the intended audited event. The Python
audit hook is not OS sandbox proof.

Observed on Python 3.12.16: 12 direct and 12 CLI controls, 4/4 semantic mutants
and 2/2 prohibited-I/O controls; existing P0 passes 1,296 bounded, 144 mixed and
34 CLI/history checks (9/9 classifier mutants and 2/2 I/O faults). The optional
installed JSON Schema 2020-12 tool validates schema itself and sample shape;
no new dependency is used by the CLI. Real receipts/operator attestation,
provider API, billing, routing, production, performance, cross-platform and
CI were not run. No change to pricing, catalog, workflows or live services.
