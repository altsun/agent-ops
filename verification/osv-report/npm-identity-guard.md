# Opt-in canonical full-archive npm identity guard (L3)

Exact accepted base is signed #230 main merge
d0de8e2a966955f9c0fe144cfa74114c38aaff88, tree
7629b0e96220e6287ea0402232a5da7bdd2c7d73 (same tree as reviewed
0ba3a80cdacb5a1b04625a087e763e8d864fd768). Main CI 52962573239 passed
all four applicable jobs; that is base evidence, not this guard acceptance. The existing canonical npm
comparator, preview model and consumer workflows are unchanged. No live
scanner, download, CI, activation or consumer write. This guard is not
an advisory tuple comparator and never grants coverage/security/merge
authority. A later integration must separately bind canonical scanner and
comparator evidence to the same immutable checkout, lock, archive and image.

Exact checked-in lock scope topology root only, nested only, or root+uploader;
fixed tracked paths, regular Git blob mode, exact object SHA1, size and
caller SHA256, immutable exact commit. Actual checkout HEAD required before
and after ordinary invocation; optional historical replay reads immutable
commit only and always exits2, never acts as a live gate. Archive SHA256
before and after a single validated traversal, safe member path/type,
bounded archive/member count/expanded bytes, strict UTF8 duplicate-key
JSON, unique IDs and modified/withdrawn time not future, nonempty active
records. Withdrawn records do not assert current applicability. Guard
precomputes exact names/casefold sets once per scope. HOLD dominates record
status, but exact npm delegated entries are counted independently even in
a mixed HOLD record. Existing comparator remains responsible for exact
applicability, scanner tuples and observed findings, not this guard.

## Ordinary vs preview identity contract

Direct full-archive use of the narrower #230 selected-record preview caused
819 HOLD (32 malformed name, 786 PURL conflict, one package-less) per
scope, rather than three in its selected 122-record historical dossier.
This regression was not accepted. Full archive independent class analysis:
786 conflict entries are exact established lowercase name + once-decoded
matching PURL; 30 of 32 malformed names likewise satisfy the established
canonical lowercase name and exact decoded PURL (28 unscoped leading hyphen,
one scoped package leading hyphen, one scope leading underscore; no dot or
dot-dot component). Those are previously accepted ordinary identities,
not broad normalization or an alias. The remaining two malformed names
do not satisfy this grammar. Canonical guard preserves the established
ordinary lowercase grammar only if exact once-decoded PURL agrees;
disallow malformed escapes, qualifiers/fragments, mismatched/double
encoding, non-UTF8, dot or dot-dot components, length >214. Lowercase
leading punctuation requires a present exact decoded PURL (narrower than
the prior guard). Uppercase legacy, foreign and unscoped entries retain
#230 strict reviewed rules, including case collision HOLD and absent
legacy PURL HOLD. The separately scoped mixed Git record is not erased or
assumed unrelated. Neither source record-specific override nor broad
lowercasing/skip. Exact disjoint means identity comparison only, not
advisory coverage or proof of unaffected software.

## Full retained archive results (not hosted acceptance)

Retained public ZIP f8551b92992dddfd011bd74ce5149806d58e418697fc9ebfae124e4d3a93aa6b
(differs from earlier hosted ZIP) contained 235092 records, 782 withdrawn.
Actual full replay direct #230 strict 819 HOLD; corrected guard 3 HOLD per
scope (2 malformed npm names, 1 unscoped or malformed), preserving
independent delegated record/entry counts:
- MT prior root and current root: 234300 disjoint, 7 delegate records /
  10 delegate entries; both uploader inventories: 234205 disjoint,
  102 delegate records / 200 entries; HOLD digest f33d1ce4a68b10e64cda1323841e841c938f01dec751b2cef9842f29204884f8.
- Mirror nested: 234306 disjoint, 1 delegate record / 1 entry; HOLD digest
  2e9097880580de54b7068af82607047308622135e758b095f6f58ab14dbe5331.
Exact MT immutable prior commit 270059c3040bf14875b427979d05508002338fb7
and current 6d10090990193ba7c846a8fde7657925e2313aab; root lock
863dd424203f599f1741166c457952e69cb0b46c4adfce44cb501bedfafc89db (26 pairs),
prior uploader b12a77b4a43a2817b2a918ec6c0538f0f08d0af7deda739f6a22ecf009b01388
and current 79c496cbfe2e46f7033bbebda42c78c79f2fc9ef362712997eb80cc90493dd24
(136 pairs each); Mirror prior f9ddacdd6816527290dcdb2478dfc9302a840c77 and current
abd00622066feb69095a6e9f744538a2f5cc2fe9, identical tracked lock
d2754995d9191b5a3805b97d2eb00c19475243a80bbc7b75a1abca8c32148dd2 (2 pairs).
This archive is not the hosted ZIP, no fresh source acquisition, no scanner
receipt, no PASS. Full direct reuse took 45.11/25.64/24.97s; corrected pass
26.38/26.34/23.25s for three cases (native Windows; bounded under existing
120s guard timeout in these observations, not a performance guarantee).

Final strengthened Git OID/lock/ZIP binding replay on this exact base
reproduced all counts/reasons/hold digests above for historical MT
(52.38s), exact current MT ordinary invocation (59.41s), and current
Mirror historical invocation (56.20s). The original retained Mirror clone
lacked the current commit object; it refused rather than inventing evidence.
The current commit was then read from a different existing local clone;
its historical receipt cannot authorize a live gate. Current refs were
independently checked unchanged before replay. All final full-archive
scopes remain IDENTITY_HOLD; concurrency affects observed runtime.

## Verification and next integration

Actual literal two-entry/scope independent oracle: 121 worlds, FP/FN0/0,
25 complete witnesses, exact mixed delegate retention, 11 archive controls,
17 ordinary decoder controls, 4 actual disposable Git exact-lock/ZIP binding
controls, 13 source omission mutants (paired archive hash removal tests
both pre/post guards). Native Windows and existing WSL Python3.12
normal/optimized all pass; default WSL3.10 lacks canonical tomllib and is
not supported. No Python install or download.

The exact #231 review finding was reproduced from source: the disposable Git
fixture inherited global Git configuration, template and hooks, and the
actual guard's Git subprocesses inherited that same environment. The correction
changes only the fixture, not `npm-identity-guard.py`, the existing comparator,
actual runner, or real repository pre-push hook. Fixture subprocesses now use
an allowlisted process environment, disposable HOME/USERPROFILE/XDG/config,
no system config, an empty template and hooks directory, and temporary paths;
the context covers both fixture setup and the actual guard subprocesses. No
real hook, global setting, credential file, or user repository is modified.
A separate entirely synthetic global config points at an inert rejecting
pre-commit hook and an inert template hook. Its negative control requires the
literal refusal message, absent commit, and copied template marker; the
isolated positive control must commit successfully with the exact expected
hook path and without the injected template. The actual binding fixture is
also exercised with synthetic inherited Git routing/config variables, and
real guard Git subprocesses are observed inside the isolated context. Five
isolation controls and six omission mutants reject missing environment clear,
global/system exclusion, template or hooks binding, and missing binding-scope
context before any unintended Git command. The ordinary 121-world and 13
source-mutant proofs remain unchanged. Native Windows and WSL Python3.12
normal/optimized reruns use only these synthetic fixtures. This is isolation
of configuration and hooks, not an operating-system sandbox or executable
supply-chain proof; the existing Git executable is still required. Previously
recorded full retained-archive results remain evidence of the byte-identical
production guard, not evidence of this fixture correction or hosted acceptance.

Run from repository root:
    python -B verification/osv-report/test-npm-identity-guard.py
    python -B -O verification/osv-report/test-npm-identity-guard.py

After independently reviewed canonical source-only merge and refreshed
exact full replay, separately repin MT and Mirror consumer wrappers to
reviewed guard+adjudicate+canonical report source bytes. Preserve each exact
committed lock scope and immutable runner bindings; guard output identity
must match full exact schema/status/lock/ZIP/commit/counts, not a prefix.
No overall completion unless actual same-run guard and comparator and
scanner receipts all agree. Current three unresolved records HOLD; actual
hosted acceptance requires separate owner approval and real main receipt.
