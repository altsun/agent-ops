# Repository Size Budget — P1 synthetic history prototype

Risk **L3 (high)** for persistent state, exact historical comparisons, and
atomicity; no live collection, production, enforcement, scheduler, consumer
sync, or hook/CI change. Prepared against verified Agent Ops main
6ea673a298737d4df6dace9fa98aa0d2d6593f82; no overlapping open PR identified
(only unrelated contributor quickstart #156). P0 #182 and its historic
aggregate baseline and proof receipts remain unchanged. This is the next
offline prototype, not activation of P1 on a real account.

## Input and observation specification

Only an explicitly synthetic paginated fixture is supported. No GitHub API,
network, real inventory, authentication, private repository access, Git
history collection, or implicit/current-clock retrieval is implemented.
Use the structural schema schemas/repository-size-history.v1.schema.json
and the standalone standard-library Python script.

An observation must contain exactly schema_version 1, mode SYNTHETIC_FIXTURE,
and a sequence of pages. Each page carries an explicit one-based page index,
next_page (next integer or terminal null), total_count for the declared
scope, the same source (synthetic-prefixed fixture identity), numeric stable
owner_id, unit github_reported_kb_decimal, scope (visibility all/public/private/
internal; archived all/active/archived), exact UTC observed_at
YYYY-MM-DDTHH:MM:SSZ, and up to 100 repository rows. Row owner must equal
the page owner and fit its scope; row ID is a positive stable numeric
identity, size_kb a nonnegative JSON-safe integer, archived a literal
boolean, visibility one of the declared categories, and name synthetic
only. Names are hashed after validation; normalized rows are sorted by ID.

Completeness in this adapter means contiguous one-based page sequence,
explicit next-page chain, last page explicitly terminal, no empty
nonterminal pages, consistent metadata and declared count, exact resulting
count, and no duplicate stable IDs or names. Reject inconsistent scope,
source, owner, unit, timestamp or count between pages; reject malformed,
oversized or non-synthetic input, duplicate JSON keys/nonfinite JSON, wrong
row scope, unknown/negative sizes, duplicate IDs/names, out-of-order or
incomplete pages. Every numeric field requires an integer JSON token;
fractional notation, integral-valued float notation, and exponent notation
are categorically refused before any conversion; canonical conversion
failure maps to a stable UNVERIFIED reason. A terminal empty inventory with declared zero is a valid
zero observation, not a failed read. These properties establish the
self-consistency of a supplied synthetic fixture, not external API
completeness, authenticity, stable pagination under remote mutation or
actual user ownership. The trusted live acquisition/authority/provenance
layer is deliberately NOT IMPLEMENTED.

Example synthetic fixture (not account data):

    {
      "schema_version": 1,
      "mode": "SYNTHETIC_FIXTURE",
      "pages": [{
        "page": 1,
        "next_page": null,
        "total_count": 1,
        "source": "synthetic:fixture",
        "owner_id": 123,
        "scope": {"visibility": "all", "archived": "all"},
        "unit": "github_reported_kb_decimal",
        "observed_at": "2026-01-01T12:00:00Z",
        "repositories": [{
          "id": 1,
          "owner_id": 123,
          "size_kb": 1000,
          "archived": false,
          "visibility": "public",
          "name": "synthetic-repo-example"
        }]
      }]
    }

## Growth specification / aggregate result

Compare the current observation with the exact same UTC instant minus 7
or 30 days, requiring identical source, owner, scope and unit. Calendar
date without timestamp, missing anchor, a different second, or incompatible
scope/source/unit must not be treated as comparable. The input timestamp
is declared fixture time; no external freshness/clock claim is made.
A store represents one exact identity scope, not a mixture. A mismatching
new identity is refused; use another isolated store for an explicitly
different scope.

Use stable numeric repository IDs, not names, as the join key. For each
common ID, signed growth delta = current reported size_kb minus anchor
size_kb. For a current ID absent in the anchor count NEW_TO_SCOPE, not
asserted newly created; for an anchor ID absent currently count
NOT_OBSERVED, not deleted, zero or data loss. Exact observed zeros are
included in signed calculations. Names only detect rename through hash
comparison; archive and visibility changes are counted separately.
In an all-inclusive scope, a renamed or changed-visibility/archive ID
continues to be comparable, but only **current active** common IDs are
eligible for growth-review signals. Filtered scope changes may instead
produce NOT_OBSERVED or NEW_TO_SCOPE and cannot establish why a row left
the observed scope. No automatic delete or reassignment follows.

Default P0 manual-review thresholds remain +25,000 KB over 7 days (25
decimal MB) or +100,000 KB over 30 days (100 decimal MB); the proof checks
these constants against the unchanged P0 reporter. Exact threshold
counts, negative deltas are preserved, and zero is distinct from missing.
This P1 uses the default growth thresholds only, never applies a declared
override/exception, and grants no blocking authority. A nonzero review_count
means a manual review signal, not a merge gate. Aggregate signed delta
sums all common IDs (including archived); review_count is limited to
current active common IDs and is null when none comparable. Missing
anchor yields UNVERIFIED/null, not a zero. Exact comparable rows with zero
change may legitimately give numeric zero. If no common ID, report
UNVERIFIED_NO_COMMON_IDS and null aggregate/review_count, preserving counts
of missing/new-to-scope.

The CLI stdout includes only aggregate observations, counts, signed total
for comparable IDs, review counts, normalized timestamp, storage
generation/digest and explicit blocking_authority false. No individual
ID, owner identity, names, name digests, inventory row, source/scope
identifier or user path in machine result. Stable IDs and name digests exist
only in the local synthetic state to support joins; no raw names persisted.
The actual verifier checks nested output keys recursively. No real
inventory or private identifiers in tracked evidence. No overall PASS,
security assurance, or automatic enforcement from a completed report.

## Local private synthetic store and atomic-state invariants

The manually specified existing directory must be named
synthetic-size-history-<fixture>. It must resolve to its literal absolute
directory (reject symlink/junction/aliased ancestry), outside Git;
reject every literal parent (..) component before lexical normalization:
inspect every resolved ancestor for .git markers or bare Git layout.
Restrict to a private mode on POSIX (no group/other access bits). Windows
cannot establish private ACLs with this test; use only synthetic data,
not sensitive actual snapshots. Existing directory ownership, ACL,
encryption, hostile concurrent filesystem modifications and arbitrary
Windows reparse points are not independently certified by this prototype.

    python -I -B scripts/report-repository-size-history.py --fixture <fixture.json> --store <existing-synthetic-store>

The only durable data file is history.json: canonical JSON payload with
schema_version, monotonically increasing generation and time-ordered
normalized snapshots, plus SHA-256 digest over canonical payload. The
digest detects accidental mismatches, not authenticity or protection
against re-sealing by an adversary. Stored snapshots are revalidated
semantically even with a matching digest. A separate exclusive
history.lock prevents cooperating concurrent writers; stale/crash locks
and unknown files are not removed or repaired automatically. No automatic
recovery or backup exists.

Input validation precedes mutation. For update, read current bounded sound
state while holding exclusive lock, revalidate identity and chronology,
derive comparison/report before committing, then write a fresh same-
directory temporary file, flush and fsync the file and atomic os.replace.
On malformed input, incomplete observation, mismatched scope, corrupt
state, pre-replace I/O/byte-limit failure or blocked lock, the existing
history.json is not replaced. Remove only the writer's own temporary
files/lock during ordinary completion/failure. An unexpected residual
temporary file from process termination is refused; manual recovery
requires separate authority. A successful atomic replacement is the commit
boundary; retry identical normalized snapshot after lost acknowledgment
returns UNCHANGED and same generation/digest. Same UTC calendar day with
different content/second or an older observation refuses; no silent
rewrite. Page partition/reordering does not affect normalized identity.
Competing CLI writers with conflicting content for one timestamp may
serialize or receive busy/conflict, and cannot both record it.

Retention: at most one snapshot per UTC day, retain the latest day plus
39 prior calendar days (40 maximum observations). Drop only snapshots
older than the retention window on a successful newer commit; no age-
based deletion on failed/invalid input. A missing daily anchor remains
unknown. Input cap 2 MiB, at most 20 pages/2,000 rows, 100 rows per page,
state file cap 16 MiB, numeric values within exact JSON-safe integer range.
Refuse oversized payload/history rather than silently truncate.
Atomic replacing same-directory file and file fsync are exercised with
injected failures; parent-directory fsync/power-loss durability, nonlocal
filesystems, hostile concurrent tampering, operating system/ACL enforcement,
and every low-level I/O failure are NOT verified. No actual private store
was written. Do not use it as a real storage/backup service.

JSON status RECORDED / UNCHANGED is exit 0 for an accepted synthetic
observation, even when history is incomplete or growth review is required;
UNVERIFIED exit 2 refuses the observation/state. No-blocking diagnostic exit
codes: the prototype is never a pre-push hook/CI gate. CLI argument syntax
errors are ordinary argparse errors, not observations. The existing
sound state survives invalid/incomplete observations; a corrupted state
is preserved conservatively for separate recovery, not represented as
sound or auto-reset. Only a bounded single file is maintained outside Git,
not a stream of unbounded cache or telemetry history.

## Rerunnable verification and independence

From repository root (trusted Python 3.12+; no new dependencies for CLI):

    python -I -B verification/repository-size-history/check.py
    python -I -B -O verification/repository-size-history/check.py
    python -m pytest tests/test_schema_format_verification.py tests/test_contract_capture.py -q
    python -m pytest -m "not e2e" -q
    ruff check scripts/report-repository-size-history.py verification/repository-size-history
    ruff format --check scripts/report-repository-size-history.py verification/repository-size-history

Independent bounded oracle: for three stable identities, each of base and
current states independently absent or sized 0/threshold/threshold+1.
Enumerate 4^6=4,096 assignments for each 7- and 30-day threshold. The
index-aligned literal oracle counts join/new/missing, signed sum, active
review threshold and comparable/unknown status without using the reporter
ID map. Also enumerate 64 subsets of six representative retention days
(0,7,30,39,40,41) and compare exact kept timestamps at each transition to
independently derived interval. Both compare actual functions; modeled
FP/FN 0 within 8,192 comparison + 64 retention worlds. Non-vacuity: real
accepted/excluded/negative/boundary, empty, missing, comparable, retention,
busy and atomic fault witnesses; not proof of every real input, system or
low-level filesystem behavior.

Actual CLI controls exercise malformed/missing/partial/duplicate page
and row, exact UTC anchor (date-only, offset, same date different second
refused/noncomparable), conflicting/equal/reordered/missing observations,
strict stable scope, actual zero, rename/archive/visibility and absent ID
signed deltas, exact/adjacent review thresholds, explicit no-common
unknown, recursive output identity-key and raw name refusal, idempotence
on lost-ACK replay, 42 daily observations retained to exactly 40, busy
lock/crash remnant/corrupt digest and re-sealed invalid stored row
preserved, outside-Git marker, POSIX resolved-parent alias and private
directory mode, injected fsync and replace failure and reduced byte-bound
refusal with prior bytes unchanged, and competing independent process
writes where exactly one new observation commits. The byte-bound fault
uses an injected smaller cap at the actual write guard, not large-scale
full-cap durability. The 2,000-row/20-page benchmark is a separate actual
maximum-row fixture; a 2,001-row/21-page input refuses. Benchmark and
output are local-only and synthetic, no remote service or real repo size
measurement.

Seven targeted actual-source mutants demonstrate missing page drift/total/
duplicate ID guards, exact anchor guard, inclusive growth threshold,
retention cutoff and non-atomic direct write before replace. The latter
violates last-sound-state under the same injected pre-replace failure on
a separate synthetic store, unlike unmutated code. Guard removal must
admit/misclassify the intended known-invalid/boundary witness, never
credit an unrelated exception. No real Git repository or account touched.
The first interim Windows proof hit an unrelated fixture-specific invalid
mutant directory naming (underscore rejected by intended store name guard);
that run failed. Corrected only the synthetic mutant path names; all final
receipts below actually pass.

Pre-review v1 native receipts, historical (Windows and WSL exact reporter/checker bytes
matched; existing P0 source SHA-256 unchanged):
- Windows Python 3.12.0: normal/-O exit 0, 39 actual named controls each.
- WSL Python 3.15.3: normal/-O exit 0, 41 actual named controls each. Two
  additional POSIX controls (private-mode and resolved symlink-parent
  alias refusal) are NOT RUN/NON-APPLICABLE as POSIX on Windows; direct
  outside-Git ancestor guard is exercised on both; no Windows ACL or
  reparse-point test claim. All final controls passed, not failed/skipped
  data for a positive claim. All modes 8,192+64 model worlds FP/FN0 and
  seven actual-source mutants.
- Exact reporter SHA-256 b95e73ce25dc45d9fe30f7068bbc6873336eb818b7651a2e513d47ae78d2ddb9;
  checker b3856da5b6d3fac90f3dd0c80036ab70814169610d38d03633d953d6066ecb3a.
- Actual one-snapshot 2,000-row / 20-page local fixture input 217,014B
  canonical, store 317,879B. Initial/replay elapsed Windows normal
  0.1168/0.1248s, optimized 0.1595/0.1759s; WSL normal 0.0624/0.0667s,
  optimized 0.0537/0.0594s. Full synthetic suite Windows 9.380/10.597s,
  WSL 4.624/4.381s. Timing one synthetic local run per mode, no network,
  not guarantee for 40 maximum-sized snapshots, actual account or hardware.
- Four preserved receipt.v1.* files in this directory. These are the
  historical pre-review results, superseded by corrected v2 below. Schema inventory
  registration and actual full-schema timestamp guard evidence in
  verification/schema-format/README.md; existing P0 evidence untouched.
  Native targeted schema/contract suite 80 passed; Draft-07 schema meta
  validation passed, Ruff check/format and staged diff check exit0.
  Full native ordinary non-e2e suite using candidate checkout source,
  existing dependencies and absent database/provider env: exit0,
  837 passed, 21 skipped, 3 deselected, 72 subtests passed,
  one existing PytestRemovedIn10Warning from coderabbit distribution,
  242.19 seconds. This does not replace hosted CI.
  Native schema source
  proof normal/-O exit0: 18 exact schemas, 43 format positions, 2,434
  format cases, existing 16 registration states and URI/P0 witnesses
  unchanged, new schema 1 positive/5 negative and 1 actual in-memory
  timestamp-format mutant. Installed WSL environment lacks jsonschema;
  WSL schema-format proof **NOT RUN**, no dependency installation.

## Independent review correction v2

The independent v1 review BLOCK identified two real gaps. Reproduced on
the exact frozen v1 actual CLI using only disposable synthetic stores:

- Stored JSON token 1e999 decoded to infinity; canonical JSON digest
  conversion raised ValueError before validation. Actual exit1, zero
  stdout, traceback and local source-path in stderr. Existing bytes
  remained unchanged and lock was removed, but the machine failure
  and path-privacy contract was violated.
- A literal intermediate/../store path was normalized before resolving;
  actual CLI exit0 RECORDED and wrote the lexically normalized synthetic
  target. In POSIX a symlink/../ path can resolve to a different directory
  than its lexical normalization.

Corrected bounded parser: parse_float rejects all JSON decimal/exponent
tokens (including 1.0, a finite integral-valued exponent or overflow)
with invalid_json_number for both input and stored observations. Canonical
conversion also maps conversion errors to invalid_canonical_json, as
defense in depth. Reject any literal parent component before abspath with
ambiguous_store_path. The structural schema is unchanged; the executable
is deliberately stricter about lexical integer tokens. No broad path,
untrusted filesystem, authentication or confidentiality guarantee.

Actual CLI controls now reject fractional, integral float, finite exponent
and overflow input tokens with stable exit2/UNVERIFIED JSON, empty stderr,
prior sound bytes unchanged and no residual lock. Actual malformed
stored 1e999 produces the same stable reason, unchanged malformed prior
bytes, no lock residue and no stderr/traceback/local path. All executable
controls assert empty stderr as well as recursive aggregate-only output.
Both native platforms exercise explicit lexical parent refusal; POSIX
additionally proves raw alias/../ resolution is inside a disposable Git
marker whereas the prior lexical target is outside it, then confirms
neither target is written. Windows native symlink/../ witness NOT RUN;
lexical parent control and ordinary Git ancestor rejection ran there.

Two added targeted source mutations: bypass parse_float results in a
different deterministic secondary canonical refusal, still no unsafe
admission, stderr or storage side effects; the reason-specific lexical
number control distinguishes that mutant. Removing parent-component
guard reproduces actual unintended normalized target recording inside a
disposable synthetic fixture. Neither mutation touches real state.
Original seven mutants and all original controls retained.

Corrected v2 native receipts (receipt.windows.json,
receipt.windows.optimized.json, receipt.wsl.json, receipt.wsl.optimized.json)
both modes exit0, Windows 45 actual controls, WSL 48 actual controls.
Difference is three POSIX witnesses NOT RUN/NON-APPLICABLE on Windows
(private-mode, direct resolved alias, and alias/../ actual symlink);
lexical parent witness tested on both. All controls passed, 9 targeted
source mutants demonstrated, unchanged 8,192 comparison + 64 retention
bounded worlds FP/FN0. Explicitly the decoder mutant is killed by
reason-specific mismatch with a still-safe secondary refusal.

Exact v2 reporter SHA-256
7cd049ffb6467923dfa4ed7c30260a13544f2d0370a8d2b321285b41ffb61b8a;
checker SHA-256
bef340b60fb471e301948857a5b03b2bc651fc2419da1146e9596abe90b4e974;
matched native WSL copied bytes. Final total suite seconds Windows
11.216/11.970 normal/optimized; WSL 6.235/5.088. Same synthetic 2,000
row/20 page input/store bytes unchanged, initial/replay elapsed Windows
normal .1247/.1471, optimized .1253/.1376; WSL normal .2012/.1655,
optimized .0719/.0687. Timing a single local run, no production inference.

Applicable ordinary schema/contract target rerun 80 passed, source
normal/-O schema-format checks both exit0 (18 schemas/43 positions/2,434
format cases, all previous controls). Existing entire native non-e2e
suite result above is **v1 historical** and not rerun after this narrow
standalone reporter/checker-only correction; ordinary suite does not
invoke the new independent executable. Exact v2 actual reporter/checker
normal/-O on both platforms cover changed behavior. Schema and runtime
wire code unchanged. Ruff check/format exit0. WSL schema proof still NOT
RUN because jsonschema unavailable in existing environment; no install.

No UI change (screenshots NOT APPLICABLE), no actual repository inventory,
scheduler, telemetry, CI workflow change, consumer sync, scanner, paid
API, deployment, source rewrite, force or production. Future live
acquisition/storage/privacy, per-repo policy adoption, scheduling and
blocking require separate explicit owner approval, exact reviewed
activity/authority, and independent gates. P2 enforcement remains HOLD.
