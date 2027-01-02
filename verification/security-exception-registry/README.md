# Inactive security exception preview V3 (refs #303, #300)

V3 is an implementation correction retaining the v2 wire schema. Risk L4: authority/waiver failure could hide a security finding. This source-only
fixture proves a bounded provisional disposition, not operational admission.
Every result has `authority: false` and actual `disposition: HOLD`; CLI exits 2.
No real scanner, issue/PR API, external request, credential, security alert
dismissal, policy/gate change, exception issuance, persistence or revocation.
The actual #301 registry has UNRESOLVED real tool/rule/database pins. Actual
eligibility, identity, authenticated approval and durable consumed/revoked
history remain HOLD and depend on #210/#235/#248/#214, not implemented here.

## Exact rebind and contract

Base fdfa951a9dac5a7e9c1e07750225f25b31d51e5a; #301 canonical merged
catalog 379d47e6b6e3199d1ed0564f61616ea4ef243a40, registry blob
c6bfc9adba9e3d454c9653dd48d4fe92cf2241d7, canonical registry SHA256
592660bc3b1395174f1e776d07a0f87727d131c23d35964bf34249824ce11c7f,
peer binding schema blob c59d5e8de7e2996475a2c45c5d8ac78c1c2d4b96.
Merged #302 `verification/security-evidence-shadow/contract.py` exact Git
blob 899e9f7cf627d8be2cc7c5a69dcf60b14372cd. Reuse `compare` to recompute
old/new reports from raw synthetic expected-slot bytes, not caller-assembled
reports or arbitrary nonzero hashes. No duplicate parser, scanner or authority
service. Only fixture/only PUBLIC, SOURCE, complete old/new inventories, exact
manifest, profile, registry, HEAD/tree, scope/policy/inventory and comparable
fingerprint with a single matching canonical scanner (semgrep-ce or codeql)
with matching known severity and no existing finding- or receipt-level exception reference in either complete report are eligible
for a modeled disposition. Actual #302 scanner/format pair and typed measurement
admission remain mandatory. Multi-scanner groups, severity conflict, unknown or
changed severity, missing/partial/stale or incomparable old/current observations,
new/unknown baseline and unsupported findings are not waived. Any receipt-level exception reference in either complete report (including a clean second scanner) is HOLD even when every individual finding has no exception. #302 cross-revision synthetic run ID reuse is inherited fixture design, not real producer authentication or distinct hosted provenance. No generic SARIF,
OSV or private adapter. Source comparison cannot prove actual authorization.

A digest over both recomputed complete comparison reports binds all retained
observation provenance (scanner, format, run, attempt, exact artifact, tool/rules,
source/policy/inventory, timing and finding rule/location) to the exception via
finding digest and exact binding digest. No raw observation is emitted; only
synthetic digest, reason and separate modeled classification. Actual records
are not permitted. Distinct fixed fixture owner/author and explicit fixture
approval digest, list of supported scanners and transient consumed IDs are
supplied separately in the synthetic trust context. These are not cryptographic
provider attestations or proof against compromised Python code. Caller-created
roles/aliases or coherent rehash of changed findings do not cure mismatch.
Expiry exclusive; require created <= approved <= now < expires, hard 30-day
limit and unique single approval/exception. Reject self-approval, conflicting
records, mismatch and fixture replay. No durable atomic reservation, expiry,
replay ledger, authenticated owner role or production activation; existing
#210/#235/#248/#214 remain external HOLD dependencies. `EXEMPTED` is only a
modeled conditional result, NEVER actual waiver. `_record_decision` is an internal
predicate unit for inherited V1 tests, not an evidence admission entry point.
`preview` and `preview_bytes` require actual fixture receipt recomputation.

## Verification and oracle

The internal V1 predicate tests are retained but explicitly not standalone
admission proof: 1,024 authority/scope/chronology/prohibition/coverage worlds,
FP/FN/wrong reason 0/0/0, one positive; 26 literal controls and 10 actual
predicate source mutation omissions. Actual V2 entry-point checks use the
existing independently authored #302 fixture generator with literal scenario
semantics: compare old/current across 7^4=2,401 worlds; eligible iff both sets
complete and semgrep shares same identity in both with no CodeQL same-identity
conflict (4 positive witnesses, including disjoint other observation). No
oracle derives classification from implementation. An additional exact CodeQL-only matching positive is evaluated separately. A candidate record binds
by digest the actual recomputed comparison; independent known-answer fingerprint
is SHA256 of the literal fixture identity. Changing a valid complete other
receipt without changing primary finding must invalidate the approval-bound
finding; no arbitrary hash or coherent downgrade admitted. 23 literal bridge
controls (registry bytes, catalog, roles, scanner list, forged normalized report,
receipt identity/timing/typing, conflicts, unknown or changed severity, exception
reference, format/alias, coherent rehash) +5 byte encoding/output controls;
8 actual source omission mutants rejected by exact reason/disposition assertions.
The V3 receipt-reference omission mutant uniquely reproduces modeled EXEMPTED on four independently repinned and fully rebound old/new × finding/clean-scanner negative witnesses; no finding-level exception or stale digest exists. A changed specific reason demonstrates loss of a local guard even if a second
guard still holds; not all mutants permit exemption. No crash counts. Native
Windows and WSL normal/-O tested; Windows actual installed JSON Schema validates
exact merged peer and positive V3 receipt plus 6 negatives (Linux schema engine
NOT RUN if absent). No scanner, runtime, production, hosted CI or actual policy
integration tested. No accepted real finding or actual exception authority.

Run from repo root with existing Python (no dependencies for semantic tests):

    python -B verification/security-exception-registry/check.py
    python -B -O verification/security-exception-registry/check.py
    python -B verification/security-exception-registry/check-binding.py
    python -B -O verification/security-exception-registry/check-binding.py
    python -B verification/security-exception-registry/schema-check.py

Formal argument: every modeled exemption reachable from public entry first
requires fixed canonical binding and registry bytes; #302 admission inductively
accepts only typed exact slot/header/artifact observations and complete scopes.
The selected fingerprint must be present in both exact reports with matching
known singleton provenance. The resulting complete comparison digest and
literal trusted fixture roles must agree with the subsequent exact exception
and approval digest. The internal predicate is a conjunction of nonprohibited
state, exact authority/scope/approval, unique nonconsumed record and strict
time interval; any failing guard yields HOLD/BLOCK and never actual authority.
Bounded oracle and mutants witness assumptions and local guard non-vacuity.
Hash collision resistance, fixture trust, real coverage, live owner and actual
persistent replay protection are assumptions or unresolved, not proven. No
implementation of other exception/governance issues or duplicate approvals
service; source only, exact hosted independent review remains required.

## Current-base rebind receipt (2027-01-02 UTC)

Current signed main 85c9561369e841708362ba57c0680a4589c43b77 (tree
5c417e9a8a332fba9ed4ed7b1d7b2ad5058dd96c) integrates #312 after the original
fdfa951a9dac5a7e9c1e07750225f25b31d51e5a base. All five #312 added paths
are disjoint and preserved. Original six-path V3 patch SHA256
028ec1cedc7c7a48832373190287313c26c616f8ada8c0a92ce608aee1ff8f66
applied unchanged on the new base (tree before this factual receipt
9251ec76a62d2357f08c269154f5d8363606d696); same seven-character index-header
regeneration is byte-identical, all six original staged blob identities
match. Full-index regeneration differs only in index-header width.
This README append is the sole rebind delta.

Exact current content rerun: Windows Python 3.12.0 and WSL Python 3.15.3
with the original local unshare -Urn guard, both check.py/check-binding.py
normal and -O, each exit0. Every mode: 1,024 internal worlds, 2,401 comparable
receipt worlds, FP/FN/wrong reason 0/0/0, 26 internal +23 literal binding
+5 encoding controls, 10+8 actual mutants detected; receipt-reference guard
mutant admits all four negative witnesses. Windows existing jsonschema
schema-check.py: exact peer blob, 1 positive +6 negatives, exit0.
Linux schema NOT RUN (existing modules absent; no installation).
Windows and WSL preview.py both exit2, authority=false, disposition HOLD,
modeled disposition HOLD, reason LIVE_INTEGRATION_UNAVAILABLE.
No actual scanner, exception issuance, live authority, production, provider
or hosted CI. #210/#235/#248/#214 remain HOLD. Five new #312 files and
preexisting canonical registry/contract/peer schema unchanged; no additional
features or integration. Fresh designated independent review and scope approval
are required before PR/CI.
