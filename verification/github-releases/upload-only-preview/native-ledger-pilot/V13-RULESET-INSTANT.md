# V13 exact ruleset updated-at instant compatibility (offline candidate)

## Observed blocker, not a speculation

Actual one-time V12 read-only run
[53108687285](https://github.com/altsun/agent-ops/actions/runs/53108687285),
job 164457530829, exact signed main f787c90fb5534327ae7d4e725f94f7699071d843
tree 1c128f300ddf6d9bb1717c49744e4f496742b88f, returned:

~~~json
{"reason":"ruleset-updated-at-equivalent-instant","result":"HOLD","route":"ruleset","stage":"prepare-snapshot","write_authority":false}
~~~

Inline owner/context/expiry gate and checkout succeeded. Final exit 2,
one read-only job, no artifact, environment approval, variable, target
run or target ref change. Exact genesis 17acf2747bb0652b2b18133331c10fb1f1865a88.
That consumed diagnostic is not reused. The exact existing diagnostic
classifier establishes a valid updated_at whose exact UTC second and
nanosecond equal the expected owner raw value but raw bytes differ.
It intentionally emits no raw response; do not claim the actual
job representation was specifically Z or a particular offset. Only
the observed updated_at field is established. Later created_at/public
digest/bypass/environment/source checks were not reached; no actual
writer authority, security clearance or release upload is established.

Original owner-context exact ruleset raw updated_at is
2027-01-01T09:51:55.357+07:00. Official [REST timezone documentation](https://docs.github.com/en/rest/using-the-rest-api/timezones-and-the-rest-api)
describes UTC responses; [ruleset GET API](https://docs.github.com/en/rest/repos/rules?apiVersion=2026-03-10#get-a-repository-ruleset)
permits Metadata:read and withholds bypass_actors unless caller has
ruleset write access. No permissions expansion or invented visibility
is justified. Existing owner attestation remains distinct from actual
job observation.

## L4 minimal source correction

Same registered read-only workflow/path/raw SHA-256
c2880b2649331c96e332d2efaa28f4a42da98f08ba1c8e1a4e9f2444085438e9;
same disjoint V11 diagnostic-only envelope, exact source/ref/owner/TTL,
one public standard five-minute prepare job, read-only token,
32 maximum fixed reads/262144-byte response/12-second operation.
No artifact, environment approval, writer, persistent flag, new
transport/route, retries, actual provider access or release operation.

First run the original unchanged authoritative bridge ruleset gate
through the exact existing V12 fixed diagnostic classifier. Capture
its two already-returned bounded reads in local memory. Only when
that gate fails with the exact specific fixed reason
ruleset-updated-at-equivalent-instant, independently reconfirm the
observable predicate, valid distinct raw field values and exact
UTC second/nanosecond equality via the reviewed strict timestamp
comparison (no floats or time truncation). The actual strict native
JSON parser rejects duplicate keys before projection. Malformed or
unknown zones, leap seconds, overflow, more than nine fractional
digits, unknown offset -00:00, actual instant/date/offset/nanosecond
drift all stay HOLD.

Make an in-memory deep copy of the same returned object. Replace
only its updated_at value with the exact independently expected raw
owner value. Require same keys/types/values for every other field.
Re-run the full original gate from exactly the two cached reads,
same order, no provider connection. All original active rule, source,
method, status, conditions, rule types/parameters, name, raw created_at,
raw public digest and hidden-bypass predicate remain required. The
projected public digest must equal the pinned expected owner raw
digest. A different raw created_at, even if same instant, remains HOLD;
no normalization of another timestamp or nested field. Bypass, name,
environment, marker, signatures, current ref, job identity, workflow
bytes and live/clock fences remain unchanged. Actual native per-read
time fence still guards every physical read, no in-flight cancellation
claim. No later read if original/bounded gates fail.

The old raw-exact success receipt remains the same five-key record.
Only if this one-field compatibility branch and the ENTIRE existing
read-only snapshot and final live/time fence pass, include an additional
bounded ruleset_comparison object: fixed kind/field/comparison, owner
raw public digest, job raw public digest, projected public digest,
owner/job raw updated-at digests, owner operator/evidence digests,
expected owner history-anchor digest, history_observed_by_job false.
No raw timestamp, object, actor metadata, response body, token or
arbitrary text. Raw owner/job digests must be distinct, projected
digest exact owner digest; operator canonical digest verified again
against retained evidence. The expected history-anchor digest is a
fixed literal expectation (revision65466919, known owner and exact
owner history timestamp), not an independently observed job claim.
Current fresh owner operator evidence digest binds the external owner
history readback; future actual pre/post owner checks required. No
new typed history field invented and no actual history read by job.
If any later gate fails, emit ONLY the previous fixed five-key HOLD;
discard the comparison receipt. No authority added. A read-only
success is not release or writer qualification.

## Independent literal proof

Local exact integrated parent e1aa7448c8fe815897772c4b20d7a81f590ce8b6
shares the exact above signed current main tree. No provider source
fetch in this offline candidate; rebind to actual signed current base
under separately authorized ordinary source-only fetch before publishing.

~~~sh
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-v13-ruleset-instant.py
python -I -B -O verification/github-releases/upload-only-preview/native-ledger-pilot/check-v13-ruleset-instant.py
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-v13-ruleset-instant.py --historical-v12
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-v13-ruleset-instant.py --current-v13
python -B -m pytest -q tests/test_release_ledger_v10_registration.py
ruff check src tests
~~~

Actual Windows/WSL normal/optimized four V13 passes, 5 positives,
25 literal negatives, FP/FN0 in this finite scope, writer0. Three
independent equivalent timestamp shapes: exact V12 HOLD at seven
physical reads; V13 success only after all later gates, exact18 reads
and literal independently constructed public/digest-only receipt.
Raw-exact original success unchanged. True 1ns/date/offset drift,
invalid precision/zone/leap/no offset, duplicate raw top-level
updated_at and nested condition keys, raw created_at equivalent and
different, name/bypass/conditions/rules/source drift, unpermitted
hidden bypass, later environment failure, clock, public digest
substitution and operator disagreement all HOLD. Hidden visibility
positive remains owner-attested read-only. Cached replay exactly
two physical reads in direct helper, no extra I/O.

Actual mutation count 6: four killed (coordinated removal of both
equivalence guards admits a true drift in mutant; bypass of original
full later gate admits nonempty bypass in mutant; wrong-field
projection breaks positive; owner-evidence guard omission accepts
inconsistent operator digest in direct helper). Two single
equivalence-guard omissions survive the safety acceptance test
because they compensate for one another. Independent bounded 16
actual-response worlds (2 individual mutants x 8 literal cases)
show FP/FN0, equal accepted evidence and exactly two physical reads;
two differing rejected diagnostic reasons are explicitly observed,
so not full output equivalence and not a 100% mutation score. The
coordinated pair mutation demonstrates the actual safety invariant.
The first local PowerShell dynamic anchor attempt failed to parse;
literal correction and all final proof commands passed.

Original V12 entry byte-exact frozen .v12-frozen and prior checker
untouched; prior source pins checked before module imports. Exact
historical V12 checker executed in disposable layout, original V11
historical snapshots preserved. Current V13 prior registration
checker uses explicit single literal entry-source pin substitution
and exact current helper pins; no automatic re-pin, all prior
assertions unchanged. Eight Windows/WSL normal/optimized historical
V12/current V13 gate proof runs passed: historical V12 3+/28−/4
mutants, current V13 prior admission 256 worlds/one admit FP/FN0,
2+/38−/4 actual shell/11 mutants, no writer. Native ordinary focused
pytest six passed including all earlier historical proofs and V13;
exact existing Ruff 0.17.8 full src/tests PASS. No full locked local
suite or actual hosted V13/provider/production check. All proof
source is versioned in the diff.

Fresh independent exact-current-base review and separate owner
source PR/ordinary CI/gated merge required. Any later read-only
diagnostic launch needs a separate explicit fresh owner scope, current
source/protection/idle/free preflight, bounded expiring setup and one
ordinary dispatch with no retry. No new grant, dispatch, writer,
settings, release or paid action performed here.

## Separate future dual-timestamp design option (not implemented)

The original public hash binds BOTH raw created_at and updated_at. The
one-field V13 intentionally does not transform created_at. A full actual
inert ruleset response with updated_at and created_at both in equivalent
UTC representations reaches the later original public digest and HOLDs
with ruleset-created-at-equivalent-instant at seven reads; it never
emits a comparison receipt. A distinct fictional role example compares
.123456701+07:00 to exact equivalent UTC .123456701Z and different
.123456702Z at integer nanosecond precision. The direct authoritative
inert rules gate with the hypothetical rederived owner raw public
digest rejects that 1 ns drift before a second comparison. This
hypothetical scope is not a permitted registered envelope, whose raw
owner timestamp/digest are separately pinned before token access.

A future two-field semantic projection could be reasonable only as a
new explicitly reviewed versioned owner schema/workflow hash: bind
the typed exact owner raw created_at AND updated_at strings, exact
owner raw public digest and independent canonical instant projection
digest, verified immutable owner history revision/raw digest/time and
operator receipt; derive expected projection from all exact owner
public fields and reject malformed/duplicate/missing/changed
identities, non-time raw data, unknown zones and genuinely different
nanoseconds. Preserve actual raw public and raw per-role timestamp
digests for both parties; do not conflate canonical projection with
historical V11 raw fingerprint. Bind job/attempt/source/TTL exactly and
retain explicit hidden-bypass read-only owner attestation and post-owner
history verification. Later protection comparisons must distinguish
raw evidence from the canonical semantic comparison; they cannot
compare an owner raw digest to a job-normalized hash as if identical.
No job history proof without an actual independently authorized
history observation. A separately versioned schema/workflow and
independent full-path proof are required; this document does not
authorize implementing or registering that option. The actual V12
only established updated_at equivalence, not created_at equivalence
or a later writer outcome. Do not assume another diagnostic result.
