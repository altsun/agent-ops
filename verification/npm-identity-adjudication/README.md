# Offline npm identity adjudication preview

Risk **L3**: advisory identity attribution is security-relevant. This directory
is an isolated prototype, **not an activated guard**. No existing comparator,
scanner, consumer, CI workflow, merge gate or advisory verdict is changed.
It has no network client, scanner, archive acquisition or production integration.
Do not use the returned identity result as proof of advisory coverage.

## Contract and independent specification

Input is a single advisory object's affected entries and one validated nonempty
registry inventory (root or nested) or two independent validated inventories
(root and uploader). The current canonical inventory extractor is reused for
historical lock bytes; callers must separately bind and validate archive
provenance, uniqueness, chronology, withdrawal and applicability. This module
does not authenticate provided source identities. An exact lowercase npm
identity in a lock is `DELEGATE_COMPARATOR`, never a clean observation.
Exact unrelated npm identities are `IDENTITY_DISJOINT`. An uppercase legacy ASCII
name is eligible for identity-disjoint observation only when its exact canonical
PURL matches, name syntax/length is valid, and it is case-fold disjoint from the
complete lock name set. Case-fold collisions are HOLD, never aliases. Each ASCII scoped component must
begin with an alphanumeric character; dot and dot-dot components are explicitly
refused. This is a deliberately narrower grammar, including refusal of scoped
leading-dot/underscore names, not a claim that npm disallows every such name. Missing
legacy PURL, conflicting PURL, malformed name, unknown ecosystem, unscoped
affected data, unsupported shape, or withdrawal is HOLD. Distinct foreign
identities require exact, conservative name and PURL shapes. GitHub Actions
allows only a literal owner/repo name and **absent** PURL. Explicit null is not
absence. Existing familiar foreign types are accepted only in the narrow exact
grammar exemplified here (not a general Package URL parser).

Per scope, record aggregation is the lattice meet under the total order
`HOLD < DELEGATE_COMPARATOR < IDENTITY_DISJOINT`: every affected entry must be
disjoint to report identity-disjoint for that scope, and HOLD dominates any
other state. A complete receipt always has `coverage_verified=false`,
`security_pass=false`, and `gate_authority=false`; no implication about the
overall advisory result follows even if every preview scope is disjoint.
A bounded row projection exposes only recognized public namespace identifiers
or null, UTF-8 ID hash, exact record byte hash, fixed reason labels, per-scope
status, and count/digest/truncation. Receipt serialization checks the fixed
reason classes against the status lattice: reasons must be unique, sorted,
known strings, envelope failure must be the only reason when present, and
status must exactly equal the derived reason precedence. Contradictions or
malformed reasons cause rejection, not a disjoint receipt. At most 128 displayed rows and 65536 row
bytes; total encoded receipt is capped at 98304 bytes. Digest binds the full
ordered rows, not just the displayed subset. Raw advisories and receipts are
not stored in this repository.

The finite independently labeled oracle uses 38 literal entry cases for
distinct root/uploader fictional names, three inventory topologies, and every
ordered two-entry combination. Its expected verdict is the minimum of the
literal labels under the specification order; independent literal reasons
are unioned. This is a finite compositional decision proof over those
partitions, not proof of the Python interpreter, unbounded input parser,
complete ecosystem grammar, advisory database, reachability or version
comparison. The scoped FP metric is false non-disjoint (expected disjoint);
FN is false disjoint (expected HOLD or comparator delegation), neither is a
vulnerability classification metric. Wrong status or reason is counted
separately. All nine scope/status combinations reachable. Additional direct
controls cover foreign shapes, strict JSON, exact bytes, malformed scopes,
bounded redaction, duplicate/contradictory receipts and missing provenance.
Nine actual identity source omission mutations must differ from the oracle.
Three actual receipt omission mutants must admit their separate known-invalid
row as a counterexample. These include alias + identity-disjoint, duplicate
reason and mixed envelope-failure reasons. The initial review found an
overbroad scoped-name pattern and contradictory receipt status; V2 retains
all five literal malformed scoped examples and reconstructs the prior HOLD
result instead of relaxing the contract.

## Exact public source evidence

Observed 2026-12-31; these are schema/grammar evidence, not registry lookups.
The official [npm PURL definition](https://github.com/package-url/purl-spec/blob/08c6a3bbb36acdc284fda8270c805ba76e43f16a/types/npm-definition.json)
(blob `c570d328282d525b98b78ad1d89c7be3f00bae53`) describes case sensitivity
and historical mixed-case names; [npm package name constraints](https://docs.npmjs.com/cli/v11/configuring-npm/package-json/)
restrict new uppercase names and length. Do not normalize one registry package
into another. The official [OSV schema](https://github.com/ossf/osv-schema/blob/40c23c7f09b7e4cac8ab46f7e451e232e2bd7beb/docs/schema.md)
(blob `a15c9d10c04453f9a3f6878093fd61863fcea2d7`) distinguishes ecosystems,
recognizes GitHub Actions owner/repo, and permits package-less Git entries;
that last case is valid schema but not evidence of npm irrelevance.
[OSV's PURL helper](https://github.com/google/osv.dev/blob/7590a6c93caac0b4031db05eaabfd69d13dbeb8b/osv/purl_helpers.py)
(blob `3c7beb64ca4576779f0d3511d0271e380d7e6191`) maps Hex, Pub, SwiftURL
to hex, pub, swift; no mapping for GitHub Actions. Registered definitions:
[Hex](https://github.com/package-url/purl-spec/blob/08c6a3bbb36acdc284fda8270c805ba76e43f16a/types/hex-definition.json)
(`4e4f5befcd3d1bbdaaf3e4ed6292430147dda6d1`),
[Pub](https://github.com/package-url/purl-spec/blob/08c6a3bbb36acdc284fda8270c805ba76e43f16a/types/pub-definition.json)
(`dc88e415d410feafee1cd7284e4f5e3c60a0780c`),
[Swift](https://github.com/package-url/purl-spec/blob/08c6a3bbb36acdc284fda8270c805ba76e43f16a/types/swift-definition.json)
(`e1c3ec65d21bc72d88192262424bae4d21a02a7f`).
The existing consumer's previously accepted Maven, Go, NuGet, RubyGems,
crates.io, Packagist and PyPI types are retained only in narrower exact observed
forms, with positive and committed contradictory-name/PURL controls. New
variants and unmodeled names are deliberately not admitted. No claim all
legitimate ecosystem variants are represented.

## Actual historical observation (not a new scan)

The bounded complete diagnostic from [Manga Translator actual main OSV job](https://github.com/altsun/manga-translator/actions/runs/52954826445/job/163953061031)
on commit `cc9dd932a00b7b26633cc3719b0f895ca5efa822` is retained as
`historical-dossier.json`, 122 rows, full canonical digest
`ca81a306754316534bb276f21bfac0096dbc80ce345c2d503db8585d430f1687`.
Hosted archive SHA-256 `3bb13d1cb42ad78816ea1ca55e6bf72b555686be72995e1f28a39beb660dd307`.
The existing cached public archive is **different** ZIP SHA-256
`f8551b92992dddfd011bd74ce5149806d58e418697fc9ebfae124e4d3a93aa6b`.
Read-only independent byte matching visited 235092 cached records and matched
122/122 host diagnostic record SHA-256 + UTF-8 ID SHA-256 + fixed reasons against
the earlier cached diagnosis receipt `ddfed7162554abc22f1c02798454765973a2e54a6a8e3b64b12f7b03733b0b8e`.
Reconstructed the full hosted diagnostic digest exactly. No unmatched record.
This is record-level equality for these rows only, **not** archive equality.
The exact lock bytes bound to the current hosted commits match historical
tracked blobs; the canonical extractor receives the same bytes and validates
26 root, 136 uploader, and 2 Mirror nested official registry pairs.

Final prototype read-only replay: per scope 119 identity-disjoint observations
(112 exact legacy case-disjoint, 7 exact foreign/mixed ordinary-disjoint) and
3 HOLD. The latter include two malformed npm names and a package-less mixed
affected record. No record-specific override, count-based allowlist,
suppression or guessed identity. The identity result is not any change to
the live reports or their HOLD122. The three HOLD rows are still fully
reported, and all current receipt and matching gates remain authoritative.

| Evidence | Observed SHA-256 |
|---|---|
| MT preview receipt | `e7e385da6c5a6d5f42667d31d988dc0fce312ae4ea03505f1bb4b8fc9395622a` |
| Mirror preview receipt, main `abd00622066feb69095a6e9f744538a2f5cc2fe9` | `aafeb0f3ff520dda2c0606a50301728a6702d3d3b2e8816189ca2ab2e4cf3dee` |
| MT HOLD rows | `cf3a71e4a667401af59a79dad59ed90359bc8e831a927bd52ed229212a275d21` |
| Mirror HOLD rows | `19767a21b12eea4b91e586921a4af728ee7b21a8e0e0eb01f1ccd43c62c6d9d8` |

Current Mirror job: [actual main OSV report](https://github.com/altsun/trolailamnguoi-mirror/actions/runs/52954834847/job/163953091675)
reported 122 HOLD and comparator agreement on zero tuples. MT canonical
comparison separately observed root zero, uploader four matches; identity
adjudication does not erase or calculate these observations.

## Commands and results

```sh
python -I -B verification/npm-identity-adjudication/check.py
python -I -B -O verification/npm-identity-adjudication/check.py
# Optional: only with already retained exact public cached ZIP and existing
# isolated lock-source clones; this never downloads or runs a scanner (Python >=3.11).
python -I -B verification/npm-identity-adjudication/historical-replay.py \
  --archive "$EXISTING_PUBLIC_ZIP" --mt-repo "$EXISTING_MT_CLONE" \
  --mirror-repo "$EXISTING_MIRROR_CLONE"
```

Windows native Python 3.12.0 normal and optimized, and WSL Ubuntu-22.04
Python 3.10.12 normal and optimized: each 5776 worlds, FP/FN/wrong status or
reason 0, nine non-vacuity witnesses, 55 direct controls and 12/12 actual source
mutants detected (9 identity, 3 receipt omission). All four exit 0. One earlier unused Ubuntu WSL distro fails
to mount its disk; native existing Ubuntu-22.04 was used instead, no repair
needed. Actual historical replay executed Windows Python 3.12.0, exit 0,
15.20s, exact bytes as above; both preview receipt and HOLD row digests
remain byte-identical to the provisional historical evidence. Optional historical input is not part of normal
verification and is not distributed here. No acquisition, scanner execution,
production, paid API, CI run, deployment, consumer integration or security PASS.
The final candidate still needs an independent review and exact current-base
verification before any publication.
