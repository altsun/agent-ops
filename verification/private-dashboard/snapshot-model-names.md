# L3: exact reported-model labels in private snapshots

**Risk / property.** The new view discloses a finer aggregate. Preserve the
fixed private data boundary: only a finite, explicitly reviewed list of model
IDs may leave the source machine; no arbitrary raw model, project, account,
credential, prompt, response, session or device metadata. Preserve exact
per-label usage/cost totals, nulls, currencies, canonical bytes, freshness,
byte limits and role separation. Displaying a reported label never proves
provider identity or execution. No actual data is used in the checks.

**Specification and oracle.** v1 remains the default and is unchanged on the
wire. Opt-in v2 permits the 12 exact IDs in the versioned local OpenAI and
DeepSeek pricing catalogs and the five fixed v1 family labels. An exact match
is emitted as-is only in v2; all others map to v1 family buckets. Independently
construct the expected name set from the three reviewed OpenAI pricing catalogs
and the DeepSeek prototype catalog (not the candidate allowlist); enumerate
literal fallback witnesses and near matches. For synthetic records, group by
predeclared expected labels and calculate counts by cardinality, tokens by
integer multiplication and known money by counts of 10^-24 units. Compare the
actual projection against this reference and independently check admitted
wire data. Two records with differing raw labels can coalesce without changing
totals; multiple currencies stay separate. The v2 structural schema allows
only enumerated labels, while runtime validates each label's count balance.
The schema is separately compiled with Ajv for agreement, not substituted for
any of the frozen v1 generated validators.

**Reproduction (from repository root)**

```sh
npm ci --ignore-scripts --no-audit --no-fund
node verification/private-dashboard/snapshot-model-names-check.mjs
node verification/private-dashboard/snapshot-schema-check.mjs
npm run test:dashboard
npm run build
```

**Candidate receipt:** base `41604acec30fdb232b3e633bfb9acfce8110c1c4`,
Node 24.24.0. Named-model verifier PASS: 2,400 bounded actual projection
worlds, 888 exact-name and 888 generic-fallback witnesses (overlapping),
9 explicit denials, five targeted mutants rejected (version widening,
raw wire label admission, per-label drift, leaking source labels, enabling
v2 by default). All fixture-only sender → Worker → staged Vercel checks pass
for both v2 and rollback v1; four negative seam cases reject cross-role access,
invalid publication and invalid read without replacing safe bytes or rendering
demo data. Structural agreement: v1 44 cases + 9 runtime-only denials, v2
11 cases including all 17 allowed labels, disjoint versions, unknown labels,
count/label drift and stale data. Existing dashboard suite, generated-v1
schema build and TypeScript build PASS. The existing v1 projection 4,096
histories, store 2,160 worlds, staged HTTP 8,736 states, publisher 5,184 traces
and other dashboard checks remain intact. No new generator/runtime dependency.

**Bounds/limits.** This is bounded finite verification of executable code,
not an unbounded proof of Node, TLS, the database, provider IAM or privacy
against an authorized viewer. Fixed source strings correspond to reviewed
catalog IDs, not an independently proven live provider route. Other model IDs
must remain generic until reviewed. No real Vault, production API, DB, worker,
KV, Vercel deployment/phone login, live scheduler change, or packaged release
wheel provenance was exercised. Hosted activation is a separate owner decision:
dual-version reader and store first, opt-in publisher last; rollback to fresh
v1 first. No production gate or credential changes are authorized by this work.
