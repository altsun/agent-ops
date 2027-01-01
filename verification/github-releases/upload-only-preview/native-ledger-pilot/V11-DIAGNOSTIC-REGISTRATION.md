# V11 read-only diagnostic registration candidate

## Exact source, scope and actual blocker

Current signed base: 4a991ca17950c59c5a4ee6fddd4cb502022ac40e,
tree 6090013bb504e87e9b5c367e566e47ccb8c1419e, integrated #258
ordinary main 53098122159 all four applicable jobs successful, main
OSV PR-only fixture skipped as expected; CodeQL 53098121553 success.
Current-base comparison contains only dashboard history paths, no overlap
with this diagnostic lane. The independently reviewed V11 V2 inactive
diagnostic source and prior evidence are preserved in this candidate.

The actual one-time V10 pilot 53097359741 failed read-only preparation:
first inline context gate and checkout succeeded, prepare returned generic
HOLD (write_authority false, exit 2), manifest upload and owner digest
skipped, pilot skipped. Artifact count 0, environment approval history
empty, target ref remained exact genesis, variables remained absent.
Actual internal causal substage is UNKNOWN. The V2 inert null-response
found by independent review was a diagnostic defect, not evidence of
the actual hosted V10 cause.

This local source-only candidate replaces the single registered workflow
path with a **read-only diagnostic-only** workflow. Raw canonical SHA-256
c2880b2649331c96e332d2efaa28f4a42da98f08ba1c8e1a4e9f2444085438e9.
Manual workflow_dispatch only, input diagnostic_b64, one prepare job
on ubuntu-latest max 5 minutes, top permissions empty, job permissions
contents:read and actions:read only. First exact owner/source/attempt/TTL
gate executes inline before checkout/token mapping; pinned checkout
persists no credentials. Later exact native entry uses only the
ephemeral hosted read token after both full preflight, retained run-bound
receipt and source projection checks. No matrix, writer job, environment
approval, artifact, release, tag, upload, persistent activation variable,
retry, token expansion or permission change. No raw provider error, URL,
headers, arguments, token, response content or arbitrary exception text
in output. This candidate does not register or dispatch itself. Default
CLI is fixed HOLD without explicit registered-read-only mode, which in
turn refuses unless the complete exact context and live read fences pass.

## Disjoint read-only admission

New kind: ledger-expiring-diagnostic-v11. The canonical exact finite schema
contains fixed synthetic repo/ref/environment/rules/genesis identities,
exact current source SHA/workflow SHA-256, owner ID, issue/expiry at most
900 seconds, exact operator facts/digest, explicit typed hidden-read
visibility agreement, and the observed environment self-review
configuration false. This is a factual configuration, not a grant to
review or write. It does not accept or manufacture old V10 writer flags,
signer/error discovery flags, any self-review approval, or an old
envelope. Unknown/additional fields fail closed; no token is used during
the inline phase. Owner attestation concerns actual independent prior
readback, not guaranteed job token visibility, exclusive authority or
actual provider capability. A fresh separate owner approval and exact
current signed source/protection observation are still necessary before
one later dispatch. No new grant is constructed here. Prior denied
persistent-flag method stays forbidden, earlier consumed V10 grant is
not reused.

The exact first receipt binds kind, envelope digest, run ID, attempt 1,
prepare job, exact source, checked epoch and expiry; actual runtime
rechecks it and both sticky invocation clocks. A copied receipt for a
different run is refused before token; attempt2 and expired setup are
refused. This is not a durable one-use cross-run reservation; a manually
reissued identical read-only envelope inside its TTL is not proven
globally unrepeatable. The owner authorizes at most one later ordinary
dispatch, no retry and no cross-run/cross-platform writer authority.
No production or live qualification can be inferred from this test.

## Exact read and output safety properties

The new constructor validates only the disjoint read authorization.
It reuses the byte-identical original native bridge read implementation:
fixed API host/TLS/12-second timeouts, 262144-byte response bound, strict
JSON and no redirect/retry/pagination, unchanged 32 maximum calls.
Exact allowed route names and object values only. The literal successful
inert execution is 18 ordered reads: run attempt and current main fence,
repo, run/jobs, active rules/ruleset, environment branch policy,
synthetic genesis and two fixed read-only GraphQL signature queries,
exact tree/marker/workflow bytes, final run/current main fence. The
diagnostic never accepts artifact/approvals/target-run or arbitrary Git
object/URL query routes. It requires exactly one actual prepare job;
there is no second pilot job. Historical factual environment checks
compare the exact current configuration, not owner approval; all other
snapshot checks preserve the reviewed V10 constraints. No local manifest
is created. This deliberately excludes the former local manifest write,
artifact and writer stages: if read-only diagnostic succeeds it does not
prove which old stage failed, actual signature/write/error behavior,
global security, or release automated upload.

Output is one fixed five-key record: result (HOLD or DIAGNOSTIC_READ_ONLY),
write_authority false, bounded stage, route and reason. V2 catches ordinary
Exception at both observation/outer boundaries, not BaseException. Last
route identifies a fixed read operation, not provider URL/parameters.
A malformed parsed response is stage/route/unknown, transport exceptions
generic provider-read-unverified. Only explicit exact fixed known gate
strings from that stage may appear; no raw exception or arbitrary unknown
string. Complete result is read-only and does not establish actual job
bypass visibility, signer discovery or exclusivity. Ordinary observer
cannot verify the provider has not hidden metadata. The new workflow
itself lacks contents:write, a write transport, environment, artifact or
approved writer code path.

## Reproducible L4 evidence and boundaries

~~~sh
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-v11-registration.py
python -I -B -O verification/github-releases/upload-only-preview/native-ledger-pilot/check-v11-registration.py
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-v11-registration.py --historical-v10
python -I -B -O verification/github-releases/upload-only-preview/native-ledger-pilot/check-v11-registration.py --historical-v10
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-expiring-diagnostic-prepare.py
python -B -m pytest -q tests/test_release_ledger_v10_registration.py
ruff check src tests
~~~

Current exact source proof Windows/WSL normal/optimized all four exit 0.
Independent finite oracle 256 combinations eight required admission facts,
one valid world, FP/FN 0; 2 actual read-only positives, 38 negatives,
4 actual shell controls and 11 actual source/workflow omission mutants.
Literal expected valid ordered 18-read map, no writer/artifact/approval;
actual native inert route/visibility/malformed/clock/identity refusals,
separate old kind and cross-run receipt controls, actual shell projection
before any token. No arbitrary unknown route, no retry. Current checker
pins all relevant exact source before importing modules; workflow byte
hash and literal structural oracle distinguish real registered candidate
from historical source. The prior V2 independent malformed diagnostic
41 negative/2 positive/5 mutants Windows/WSL four passes remain valid,
unchanged source. Current ordinary native focused pytest 3 passed; exact
existing Ruff 0.17.8 full src/tests pass. Historical V10 checker is preserved
byte-for-byte and executed against disposable historical active bytes
from the already pinned disabled projection; original assertions remain
unchanged (old V9/V10 checker scope explicitly not current V11 registration).
Historical replay Windows/WSL normal/optimized four passes; original
128/1792/96 bounded worlds FP/FN 0, native 76 controls, 9 real-shell,
6 mutations, 32 maximum calls and two inert historical fake writes.
Those historical fake writes are not in the new diagnostic path.

No full locked local suite, actual hosted diagnostic, job token,
operator receipt, real provider response, automatic activation, actual
release or deployment tested. Existing WSL standalone Python proof
does not imply WSL ordinary pytest availability. One ordinary public CI
source-registration PR and independent current-HEAD review, exact signed
merge/main acceptance, recheck fixed rules/environment/genesis/current
source/no competitors, fresh owner explicit read-only diagnostic approval,
free capacity, then one actual manual diagnostic decision are future
separate gates. No actual diagnostic dispatch under source registration
approval. Do not rerun the failed V10 or revive the rejected flag path.

## V2 independent per-read temporal correction

The registration V1 independent review reproduced a real synthetic
counterexample: clock 122, upper expiry 182; the third successful GET
(repo) advances the clock to 182. V1 stopped only at its final outer
fence after 15 more reads. This was a scope violation in the diagnostic
candidate, not the known cause of the historical failed hosted pilot.

The V2 fixed read observer uses the SAME nested sticky invocation clock
immediately before every fixed native operation and immediately after
its successful bounded transport/strict-JSON return, before any
semantic processing or next read. Expired, rollback or invalid clock
fails closed at fixed stage clock, fixed route, reason invocation-clock
without another request. An existing physical in-flight HTTPS operation
cannot be cancelled retroactively at the moment the clock changes;
the unchanged per-request 12-second deadline/response cap remains its
physical bound; no semantic acceptance or further I/O after the
post-response time fence. The wire parser runs within that existing
bounded operation before the post-response fence. If transport itself
raises, that fixed operation already fails and cannot lead to another
read. No retries, extra read, writer or setup changes.

Actual controls move the clock to exact expiry, backwards and invalid
boolean during the third response; each stops at exactly three actual
inert requests, with zero writer. Another literal clock witness expires
immediately before the third GET and stops at two requests. Actual
pre-read omission admits the extra third physical call; actual
post-response omission processes a malformed expired response and
misattributes it to snapshot unknown instead of stopping on time.
Both mutants are killed. Valid positive retains the exact ordered 18
requests, unchanged max 32. This finite proof does not establish
physical provider cancellation or global clock integrity.
