# V12 fixed ruleset subfield diagnostic (offline candidate)

## Actual evidence and what is not known

The one V11 read-only run [53103492677](https://github.com/altsun/agent-ops/actions/runs/53103492677)
on signed main 7683f765ded368626ddd59ba806f01816a1eb1fa, tree
ab21e5d073ff5981787a804b3fd2bb1b6b39b9fb, exact active workflow
c2880b2649331c96e332d2efaa28f4a42da98f08ba1c8e1a4e9f2444085438e9
returned the fixed five-key HOLD:

~~~json
{"reason":"ruleset-observable","result":"HOLD","route":"ruleset","stage":"prepare-snapshot","write_authority":false}
~~~

Inline owner gate and checkout succeeded; sole prepare job
164441446777 failed, exit 2. No artifact, environment approval,
variables or target workflow runs; target remains exact genesis
17acf2747bb0652b2b18133331c10fb1f1865a88. The V11 run is consumed.
No retry, writer, release, production action or provider call was
performed by this offline candidate.

The observed reason identifies the original compound predicate in
bridge.py (read_rules, ruleset-observable): exact rule ID/source/source
type/target/enforcement/conditions; exactly four named rules and
empty/missing parameters; bounded name; valid raw created/updated
timestamps and exact raw updated_at equality. The original public
digest and bypass visibility checks follow later. Actual job-token
subfield remains **UNKNOWN**. Authenticated owner readback before launch
and independent subsequent owner-context readback matched the entire
expected public shape, exact raw created_at and updated_at and bypass
list empty. These are not actual job-token response bytes.

Official GitHub documentation:
- [Get a repository ruleset, API 2026-03-10](https://docs.github.com/en/rest/repos/rules?apiVersion=2026-03-10#get-a-repository-ruleset)
  permits Metadata:read or Rulesets:read and public read without those
  permissions; it explicitly withholds bypass_actors from callers
  without ruleset write access. That field is not part of the failed
  compound predicate. No documented requirement for rule-write access
  to public observable fields; no evidence of an actual 403 or inability
  to read the ruleset in this run. A job read token cannot independently
  attest hidden bypass actors. Actual writer authority is not established.
- [Timezones and the REST API](https://docs.github.com/en/rest/using-the-rest-api/timezones-and-the-rest-api)
  documents UTC ISO8601 responses. Owner raw updated_at
  2027-01-01T09:51:55.357+07:00 and the documented UTC representation
  2027-01-01T02:51:55.357Z describe the same instant but differ in exact
  raw bytes. The same applies to created_at .327. This is an explicit
  synthetic compatibility counterexample, not a claim that those were
  actual job response bytes. The original strict raw equality rejects
  the UTC-equivalent updated_at at ruleset-observable; changed created_at
  representation could instead fail the subsequent raw public digest.
  This candidate does NOT normalize or accept either representation.

## L4 source-only diagnostic correction

Exact same read-only workflow bytes, path, permissions, kind and TTL.
No new read route, response cap, timeout, retry, job, artifact, data
payload, approval, writer, release, permission, token or flag. Existing
V11 per-read sticky time checks unchanged. No real provider access.

The wrapper calls the original bridge.read_rules unchanged, with a local
in-memory capture of the exact returned ruleset response (no new reader
call). Original success is returned unchanged. Only after the original
fixed ruleset-observable or public-digest failure, or malformed returned
shape, classify the first failed subfield with a fixed enum. None of
the classification results grant or alter acceptance. Transport errors
before capture and clock expiry take their original fixed diagnostic
path. Unknown remains HOLD. No response value, ID, raw timestamp, name,
exception text, response body/headers, credential or URL is emitted.
A bounded fixed five-key receipt still returns write_authority false.
If the timestamp is valid but raw-different, the diagnostic distinguishes
exact UTC-second/nanosecond equality from a different instant; the
calculation uses integer civil ordinal, offset seconds and 1–9 fractional
digits, not floating point, and never enters admission. Invalid shape
and invalid timestamp are separate fixed reasons. Raw byte equality
and raw public digest are unchanged; both representations HOLD.

If the next separately approved read-only observation confirms a
UTC-equivalent representation, any future cross-context comparison
requires separate reviewed policy design: retain raw owner and job
observations/digests, bind a distinct canonical exact-instant comparison
only where documented, prove all genuine instant drift, malformed
values, unavailable identity and ambiguous bypass metadata still HOLD.
Do not silently replace raw evidence or rerun the consumed grant.
If required metadata is actually unavailable, retain HOLD and prefer
owner-admin readback plus a separate least-privilege signed attestation
architecture; do not add administration or ruleset writing to an Actions
job to expose hidden data. Even a diagnostic success is not proof of
production release authority. No endless retry/diagnostic loop.

## Reproducible evidence

Local source parent 50812839ad3ca18df7bd62af473cfb7ae337e5a2 is the
exact integrated signed parent with the same tree as current signed main
7683f765; this offline candidate did not fetch the main Git commit or
access the provider. Rebind to actual current signed main before any
future publication after independent current tree review.

~~~sh
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-v12-ruleset-diagnostic.py
python -I -B -O verification/github-releases/upload-only-preview/native-ledger-pilot/check-v12-ruleset-diagnostic.py
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-v12-ruleset-diagnostic.py --historical-v11
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-v12-ruleset-diagnostic.py --current-v12
python -B -m pytest -q tests/test_release_ledger_v10_registration.py
ruff check src tests
~~~

Windows and WSL normal/optimized exact subfield checks all four passed:
3 positives (including exact unchanged 18-read success and two literal
timestamp equalities), 28 negatives, FP/FN 0 for this finite oracle,
4 actual omission mutants killed, no writer. Twenty-four malformed or
field-specific actual inert HTTP200 cases compare V12 fixed reason to
the original V11 authoritative HOLD, both exactly seven reads, no
further read. Includes all original observable fields, public digest
name/created-at cases, strict invalid timestamps, equivalent positive
and negative offsets, date crossing and one-nanosecond drift. Transport
failure and clock expiry retain precedence; no secret-like synthetic
exception text emitted. Original and mutated offset/precision arithmetic,
closed enum redaction and actual wrapper omission demonstrate non-vacuity.
No response data is emitted on failure.

Historical V11 original entry stored byte-exact in .v11-frozen; original
checker untouched and literal-pinned before import. Temporary exact
historical V11 layout runs the old entry and checker unchanged. Current
V12 proof in separate disposable layout substitutes exactly one explicit
reviewed entry-source pin in the otherwise identical old checker,
and independently pins the added classifier before import. All eight
Windows/WSL normal/optimized historical V11/current V12 executions passed
(256 worlds, one admit, FP/FN 0, 2+/38−/4 actual shell/11 mutants,
writer0). The first local dynamic PowerShell argument loop stopped before
historical output; explicit literal arguments all passed. Native ordinary
focused pytest 5/5 (including original V10 historical assertions,
V11 inactive malformed proof, historical V11 and current V12) passed;
exact existing Ruff 0.17.8 full src/tests passed. Earlier historical
V10 four-platform receipts remain unchanged. No complete locked local
suite, actual new hosted diagnostic or token/provider outcome verified.

Source publication/ordinary CI/merge and any later one read-only
diagnostic dispatch require separate fresh exact owner scope and current
review. No dispatch, retry, writer, provider, authorization grant,
release, tag, production or settings change occurred here.
