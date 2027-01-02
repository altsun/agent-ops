# Versioned security evidence receipt and adapter (refs #302, #300, #301)

**L3 source-only; critical enforcement is separate L4 HOLD.** This extends the
existing synthetic security-evidence shadow with a strict versioned receipt
and deterministic normalization/comparison experiment. It is not a generic
SARIF importer, scanner, security clearance, merge gate, exception authority,
or permission to publish. Every output explicitly says SYNTHETIC_ONLY,
actual_verification NOT_RUN, authority false. No CLI that reads real inputs,
external network, subprocess, scanner, upload, storage, live provider data,
private inventory, real source/secret or production deployment exists here.

## Reuse and exact boundary

The existing [shadow checker](README.md) proves six-scope completeness and
its bounded partition, not real parsing/provenance. This extension tests
actual parsing and projection into a narrower two-scanner fixture universe.
The existing [OSV report](../osv-report/README.md) independently establishes
ecosystem inventory/coverage; an empty OSV result or scanner success alone
must not be upgraded. Native OSV receipt mapping is NOT RUN and remains
unsupported (including GIT advisory identity, withdrawn records and
unverified database coverage); existing scanner/evidence semantics unchanged.
#270 structural minimization/projection, #214 policy receipt and #247 actual
retry/diagnostic minimization are complementary. No second resolver, scanner
workflow, telemetry ledger or gate is introduced. #301 was merged by PR #310 at canonical main
379d47e6b6e3199d1ed0564f61616ea4ef243a40 (GitHub Verified); its registry blob
c6bfc9adba9e3d454c9653dd48d4fe92cf2241d7 and canonical SHA-256
592660bc3b1395174f1e776d07a0f87727d131c23d35964bf34249824ce11c7f
are the exact reviewed contract. The seven-field registry binding schema
defines catalog_commit, manifest_sha256, merge_profile_sha256,
registry_sha256, visibility, head/tree. The fixture now binds the exact public
merged catalog commit and registry digest; every other value is invented, and
PRIVATE rejected. The canonical merged registry contains only UNRESOLVED real
scanner pins. It does not establish actual scanner enrollment, entitlement,
execution or authenticity. The independent verifier reads the exact registry
file at the candidate source and checks canonical SHA-256 and literal pair
vocabulary; Draft-07 schema verification also validates the actual merged
registry schema and the synthetic headers against its binding schema. The
runtime module takes only explicit canonical registry bytes and rejects a
missing, stale, altered, noncanonical or otherwise unbound artifact. The
module has no source, manifest or network reader. No live producer or policy
authority is issued. #303 exception authorization and #304 gate integration
remain separate; an exception reference never suppresses a finding.

## Contract and trust assumptions

Input is exact fixture bytes and a separately supplied immutable expected
Slot tuple (scanner, format, run, attempt, SHA256 artifact). The independent
fixture generator constructs expected headers itself, including the literal
merged registry digest and catalog commit, not from the normalizer. Expected roster is exactly one of each scanner, two distinct
producer-run/attempt pairs. These trusted fixture slots and the finite
allowlisted fixture repository, source identity, policy, inventory, scanner
pins, rule and location identities are NOT authenticated real evidence:
artifact hash binds bytes but does not prove producer identity, completeness
or absence of secrets. Real adoption must independently verify each bound
claim, including producer identity, actual scope inventory, source and
artifact integrity, freshness and cost eligibility. No user-controlled
digest or reported metadata can be trusted in a real adapter by mere shape.
The fixture now uses canonical registry identity semgrep-ce (not hosted
Semgrep); the old fixture alias semgrep is rejected even with a repinned
artifact and otherwise valid payload. The merged #301 registry allows
semgrep-ce JSON/SARIF and CodeQL SARIF only. This executable contract binds
scanner and output format as a pair before trusting any expected slot, even
when its artifact digest and header are independently valid. Structural schema
alone does not authorize a format pair; the semantic validator is mandatory.
All three allowed pairs are reached with actual adapter payloads. CodeQL JSON
with an otherwise exact header, valid digest and recognized fixture result
must be rejected both directly and in the report roster.

Admission uses bounded exact built-in bytes, SHA256 equality, UTF-8 JSON,
duplicate-key rejection at every level, finite strict integer grammar, max
16,384 bytes, 10-depth/512-node/1,024-character string bounds, 32 result
records and 64 submitted entries. Unsupported field names or formats fail
closed. Header must equal the expected complete canonical binding, not only
SHA or provider name. Start/end/database_at/rules_at use fixture tick 1000,
ordered with both snapshots no older than 100 ticks; time and completeness
are typed, not inferred. Unsupported revision, expected roster, overflow,
missing/malformed/extra/mismatched receipt, ambiguous membership, incomplete
or stale measurement all leave coverage UNKNOWN. An invalid artifact or
malformed receipt cannot establish trustworthy findings; independently valid
finding observations survive other missing/malformed/partial/stale receipt
coverage. Repeated exact artifact is idempotent; contradictory same-slot
artifact bytes are rejected, coverage UNKNOWN, already validated findings
remain. No "clean" word is issued for incomplete/unknown scope.

JSON fixture envelope is exactly a list of rule/path/line/severity/exception
records. SARIF subset is 2.1.0, exactly one run, exact tool driver name/version,
one physicalLocation per result, typed level plus explicit fixture severity
mapping, ruleId, properties and message.text. The message subtree is omitted
entirely; unsupported arbitrary fields, URIs, paths, tool fingerprints,
suppression and rule identifiers are rejected. JSON and SARIF are not
claimed interoperable generally: only the enumerated explicit equivalence
map between fixture rule/location tuples may deduplicate. Structured safe
identities and fixed enums replace all free text; no raw diagnostic/source,
external URI, command, or exception details are emitted. Fixture identifiers,
fingerprints and artifact hashes are safe only under the synthetic provenance
assumption. A hash of real secret-bearing raw input is not a public
redaction. Private actual evidence cannot use this module.

Dedup identity is SHA256 of canonical [fixture-source, allowlisted semantic
identity], retaining every unique scanner/run/attempt/artifact/rule/location/
severity/exception observation and flagging severity disagreement. No
automatic severity downgrading or exception suppression. Identical evidence
replay and input order do not change the canonical report; distinct
identities never collapse by name or scanner similarity. The previous and
current reports are recomputed at their distinct exact fixture HEAD/tree
bindings, same fixed policy/inventory/scope and comparator map. Existing
debt = intersection of observed identities. Newly observed current identity
is a new finding only when previous coverage is complete; otherwise previous
unknown. Disappearing observed identity is not-observed-current only when
current coverage is complete; otherwise current unknown. Not-observed is
not a guarantee of resolution or absence. A changed actual comparison map,
policy/scope or unmapped runtime inventory must be HOLD, not silently
compared; outside this fixture model there is no comparison result.

## Formal argument and verification

The two expected slots are finite. Each admitted record is bound to one
exact expected immutable byte digest and header, or is rejected. Induction
over submitted entries: accepted maps contain only expected slots, and
invalid/unexpected observations monotonically set unknown. Replay of a valid
slot overwrites with identical bytes/normalized result; ordering cannot change
set membership. A complete result requires both expected slots, no
validation error and every accepted coverage predicate; any violation either
prevents insertion or makes the conjunction false. All independently admitted
findings are collected regardless of this conjunction. Under collision
resistance of SHA256 and the explicit fixture equivalence map, group key
equality corresponds to reviewed identity equivalence; unique provenance
sets and canonical sorting are deterministic. Severity conflict is defined
by the cardinality of actual severity observations, so distinct severity
values survive grouping. The comparison set partition follows elementary
set difference/intersection; missing completeness only changes the
classification of unobserved identities to unknown. This is a proof argument
over the stated bounded synthetic model, not a proof of SHA256 collisions,
real scanner matching, descriptor authenticity, or actual production privacy.

Independent known-answer oracle uses scenario labels (missing, clean,
shared, distinct, partial, stale, bad), literal fixture SHA256 fingerprint
preimages and a separately authored cardinality/set relation. 7^2=49
receipt worlds with 3^2=9 complete, 7^4=2401 old/current worlds. No oracle
reads the implementation predicate, enum map or expected header generator.
Each receipt world tests exact group keys and provenance, severity conflicts,
known vs unknown, and reversed duplicate replay. 73 additional literal
controls cover malformed schema and exact binding including all pins,
artifact mismatch, fresh/stale rule and DB boundaries, false producer
claims, duplicate keys and malformed UTF-8, raw canary, actual adapter
unsupported fields, multi-result duplicates/conflicting severities, missing/
error/timeout/skipped, exception no-waiver, and bounds. Non-vacuity witnesses
include complete empty report, complete overlapping findings, incomplete
but observed finding, exact-distinct identities, and contradictory replay.
Eleven actual source mutations target artifact, binding, freshness, completeness,
dedup, provenance, conflict, unknown comparison, privacy projection, unsupported scanner/format pair and
registry trust.
Each mutant is evaluated against its specific known-answer assertion;
an unrelated exception or crash does not count. Mutants execute only locally
compiled synthetic source in memory. No user-supplied code is evaluated.

Run from repository root:

    python -I -B verification/security-evidence-shadow/check-contract.py
    python -I -B -O verification/security-evidence-shadow/check-contract.py
    python -I -B verification/security-evidence-shadow/check-contract-schema.py

Independent Draft-07 schema validator is the already-installed project
jsonschema dependency; no dependency installation. JSON Schema is structural,
not equivalent to semantic binding/chronology/provenance verification.
Schema test validates 182 structural witnesses and rejects 7 invalids,
plus actual merged registry and fixture binding schema compatibility.
Executable bounded check reports FP/FN/wrong-dedup/leaks 0, 11/11 source
mutations rejected, 49 receipt + 2,401 comparison worlds and 73 controls.
Native Windows and WSL Linux normal/-O result recorded with exact staged tree
in the handover receipt; Linux JSON Schema dependency absent (NOT RUN).
Full generic SARIF/OSV adapter, live provenance, independent scanner coverage,
signed producer evidence, private reporting, CI and consumer enrollment all
NOT RUN/HOLD. No actual scanner accuracy or enforcement claims. Synthetic database and rule
timestamps are model witnesses only; CodeQL and semgrep-ce registry entries
require rules but not a vulnerability DB, and no real DB claim is implied.
