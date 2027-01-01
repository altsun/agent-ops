# V14 dual-timestamp read-only diagnostic registration (offline candidate)

## Observed fact, prospective compatibility, current base

The one actual V12 diagnostic
[53108687285](https://github.com/altsun/agent-ops/actions/runs/53108687285)
failed read-only with reason ruleset-updated-at-equivalent-instant,
route ruleset, stage prepare-snapshot, write_authority false, exit 2.
Exact job 164457530829, signed source f787c90fb5534327ae7d4e725f94f7699071d843.
No artifact, environment approval, writer, variable, target run or
genesis/ref change. This proves only updated_at exact instant equality
with different raw representation; it does not establish actual job
created_at representation, later gate values, or writer authority.
No raw actual job timestamp was emitted. Both timestamps originate
from one provider ruleset response, so a created_at representation
difference is a credible foreseeable compatibility barrier, not an
observed fact. Original V13 one-field correction remains preserved as
a separately frozen independently reviewed surgical alternative.

Official GitHub [REST timestamps](https://docs.github.com/en/rest/using-the-rest-api/timezones-and-the-rest-api)
document UTC responses, and [ruleset GET](https://docs.github.com/en/rest/repos/rules?apiVersion=2026-03-10#get-a-repository-ruleset)
documents Metadata:read/public visibility and hidden bypass actors
when the caller lacks ruleset write access. Never infer exclusivity
or grant rule administration to the diagnostic job.

This is the separate cumulative V14 source candidate on exact current
signed main f787c90fb5534327ae7d4e725f94f7699071d843, tree
1c128f300ddf6d9bb1717c49744e4f496742b88f. The independently approved
V13 patch is unchanged and retained in this cumulative diff. New active
candidate workflow SHA-256
6c94d472ba532f872abf55517b0dc8978d18ab9ce4d41e393f84760e57132c0b,
same existing path .github/workflows/release-ledger-cas-pilot.yml.
Actual live owner workflow remains unchanged until a separate exact
review and owner-approved source publication/CI/merge. No actual
registration or dispatch done by this candidate.

## Explicit versioned owner grant, no writer

New disjoint kind ledger-expiring-diagnostic-v14, new input
dual_diagnostic_b64. Exact owner-only actor/triggering actor/repo/ref/
source/attempt1/job/host/API/TTL <=900s, exact synthetic scope and
fixed environment/rule/genesis. Canonical ASCII JSON, duplicate-free,
bounded input/receipt. Old V10/V11/V13-shaped inputs are rejected.
Top permissions empty, single public standard Ubuntu 5-minute prepare
job only contents:read/actions:read; pinned checkout persists no
credentials, first exact source inline gate before any checkout or
explicit token. No writer, environment approval, artifact, release,
tag, publish, production, persistent flag, retry or permissions
expansion. Runtime exact source SHA-256 and local projected workflow
check precede token lookup. CLI without exact registered-read-only
mode is fixed HOLD; real hosted diagnostics not otherwise authorized.

The new typed owner_public_raw explicitly includes ALL selected
canonical raw public fields from original bridge: id/name/source/
source_type/target/enforcement/conditions/created_at/updated_at/types.
Exact pinned owner raw timestamp strings remain typed and distinct.
Canonical owner raw public digest is the original pinned
ruleset_public_sha256, not reinterpreted. A separately named
ruleset_semantic_public_sha256 hashes a versioned public projection
with ONLY the two timestamp fields represented as exact integer UTC
ordinal-second and nanosecond pairs. All other fields retain canonical
raw identity/types. Owner raw object must match independently observed
exact known current scope and digest; unknown/extra/malformed/nested
type changes and invalid/duplicate JSON refuse. Operator shared
fields bind both typed raw roles, full owner raw digest, distinct
semantic digest, exact typed history revision/actor/raw timestamp/
digest and fresh read-only owner evidence/clock/source. Owner history
object is separately fixed to revision65466919, owner23631165 and
exact raw observed history timestamp; its canonical digest is checked
in both grant and operator. This is a fresh owner-attested external
readback, NOT a job-observed history response. History_observed_by_job
is always false; actual owner pre/post independent history readback
remains necessary. No new job read or authority.

## Full original strict gates, bounded dual projection

First run unchanged authoritative bridge.read_rules through the original
diagnostic helper, capturing exactly its two successful bounded reads
in local memory only. If the raw exact original succeeds, verify the
typed owner raw and semantic digest comparison. If original failure
is not one of the two exact equivalent-instant timestamp diagnostic
codes, retain original HOLD. For either admitted representation case,
verify BOTH named job timestamps have strict valid offset/UTC ISO8601
and exactly equal independently bound owner integer UTC second plus
full 1–9 fraction nanoseconds. No floats, microsecond truncation,
unknown offsets, leap or malformed dates. A difference in either
instant stays HOLD. Copy exact returned object and replace ONLY
created_at and updated_at from explicitly typed owner raw fields;
all other keys/types/values unchanged. Replay full original gate from
exact two cached values, no new provider read. Original still enforces
active rules, status, name, source, rule types and parameters, exact raw
projected public digest and bypass visibility. The canonical projected
raw public digest must equal exact owner raw public digest, and
distinct canonical job/owner semantic digests must match. All later
environment/source/genesis/signature/marker/job/live-fence/clock gates
remain required. The original read-only native transport and 32-call,
262144-byte, 12-second bounds remain unchanged; every actual read
uses same sticky before/after clock and no physical in-flight
cancellation claim. No arbitrary route or writer.

Only on complete whole-job success output the existing fixed
DIAGNOSTIC_READ_ONLY result, write_authority false, and bounded
ruleset_comparison object with owner/job raw public SHA, projected
raw owner SHA, separate owner/job semantic SHA, the two role maps
containing raw owner/job timestamp SHAs and raw-exact/equivalent-instant
enum, operator/evidence/history digests and history_observed_by_job false.
Raw public SHA here means canonical JSON of selected raw public fields,
NOT whole HTTP response bytes. No raw actual job timestamp, body,
header, credential, URL, arbitrary exception or private data is emitted.
Repeated equivalent raw representations retain distinct job raw digests,
same independently verified semantic digest; never overwrite a raw
fingerprint or infer same bytes. Failure discards comparison receipt
entirely and retains fixed five-key HOLD, including later gate failures.
No writer/exclusive authority, deployment or security clearance inferred.

## Rerunnable L4 proof and historical integrity

~~~sh
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-v14-dual-timestamp.py
python -I -B -O verification/github-releases/upload-only-preview/native-ledger-pilot/check-v14-dual-timestamp.py
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-v14-dual-timestamp.py --historical-v13
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-v14-dual-timestamp.py --historical-v13-registration
python -B -m pytest -q tests/test_release_ledger_v10_registration.py
ruff check src tests
~~~

Current Windows/WSL normal/optimized four actual proof executions
passed: independent literal 256-world Boolean admission oracle,
one admit, FP/FN0; 5 full positive/28 negative controls, 4 actual
portable authenticated Bash first-gate shell controls, zero writes.
Literal owner raw digest and independently constructed UTC ordinal
seconds/nanoseconds canonical digest, raw-exact and both equivalent
full-path positives exactly 18 reads. Mixed/raw representations
retain distinct job raw SHA. Either timestamp 1 ns drift, malformed
offset/precision/leap, duplicate owner JSON and actual raw HTTP
timestamp duplicate, exact typed raw digest/semantic digest/owner
history/unknown field tampering, old kind/receipt replays, source
drift/expiry, unapproved hidden bypass, changed conditions/name/
bypass, later environment/main/clock refusal all HOLD with no
comparison receipt. Existing V13 direct fictional role nanosecond
witness and narrow V13 both-timestamp HOLD retained in historical
proof. Positive no extra routes/reads or writer.

Actual mutation tally 12: 9 killed (kind, expiry, typed history,
semantic digest, complete original cached gate, three exact workflow
mutations, coordinated removal of both-role exact equality/
semantic/receipt compensation); 3 individual redundant guard safety
survivors. Independent bounded 15 actual response worlds for three
single mutants showed FP/FN0 and identical accepted evidence,
one rejected reason differs; not universal observational equivalence
or 100% mutation score. Coordinated mutant actually admits genuine
created-at 1 ns drift with divergent job canonical SHA, demonstrating
the combined invariant is material. No live provider or token.

All V10–V13 checker/source assertions remain exact pinned and unchanged
in separate temporary historical layout with exact old V13 workflow
bytes retained outside registered path. Current ordinary pytest retains
the exact historical V10/V11/V12/V13 registration and V13 semantic
assertions. Actual historical V13 semantic and registration all eight
Windows/WSL normal/optimized executions passed unchanged. Native
ordinary focused pytest7/7 incl all historical original assertions
and current V14 passed; existing exact Ruff 0.17.8 full src/tests passed.
No full locked local suite, actual hosted V14, actual new owner grant,
provider output, history job proof, writer or release tested. The
cumulative candidate requires independent exact-current-base review,
fresh source-only owner PR/free ordinary CI/gated merge scope and
later separate owner one-time read-only diagnostic approval; no
dispatch or retry under source approval.
