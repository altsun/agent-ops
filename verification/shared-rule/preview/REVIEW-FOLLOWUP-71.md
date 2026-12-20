# PR #71 review follow-up: independent verification

## Scope, provenance and approval

Risk **L3**: the preview's eligibility classification guards later ownership
and configuration changes. The old reviewed HEAD was
`e52e7082140b1e485a4c70c5f4d43d2cdb242dea`; the independently observed
current HEAD was `20bf0e283f2f8dd8858d0676d8d8f7b9f496db08`. Both review
threads remained unresolved on GitHub at observation. The latter HEAD already
contains the production fixes; this proposed patch adds evidence only. No
production logic, PowerShell entry point, apply mode, user project, review
settings, or remote is changed.

The connector supplied exact bytes at immutable refs, verified against Git blob
SHA-1 values. All six existing artifact SHA-256 entries matched.
The helper blobs are `914979eb128f69a186b55fb0e13a87f143ca9492` (old)
and `ac9f9b73005aa6bdb88acc0bf742a57c65079593` (current);
the current integration harness blob is
`a62d5973e28641be845a20336d547aa2c286d493`.
Renderer/schema and rule references are the pinned ones in VERIFICATION.md:
prior catalog `8120d42df5ea5e16349d58f809bfcfe329d2da34`,
target catalog `4f6957050757cabefcaa8bbd474034783169bade`.

## Formal specification and controls

**F1 — logical newline equivalence.** For manual text over Unicode characters,
treat CRLF as one LF token, lone CR as one LF token, and all other characters as
themselves. With canonical LF rule literals, report a duplicate if and only if
at least one nonempty trusted rule occurs as a contiguous token sequence.
The first replacement in the production helper consumes the mutually disjoint
CRLF pairs and introduces no CR characters. A remaining CR was not part
of any consumed pair, so it represents a lone CR in the original input.
It can become adjacent to a replacement LF (e.g. CRCRLF becomes CRLF),
but the second operation replaces each remaining CR individually, never
consuming the adjacent LF. It therefore maps precisely those original
lone CR tokens to LF (CRCRLF becomes two LF tokens). Subsequent substring matching is
therefore equivalent to matching the canonical token sequence. The comparison
does not write any manual text. This argument assumes canonical LF rule
literals, string input (or absent manual text), exact text semantics, and
standard Python replacement/substring behavior, not arbitrary encoding or
semantic equivalence of rules.

The executable independent oracle scans newline tokens one at a time and
compares patterns by explicit character windows, rather than using replacement
or substring containment. Exhaustively check every raw string of length zero
through seven over {a,b,CR,LF}, two target/prior pattern pairs and both prior
trust states: 87,380 cases. This bounded check exercises actual helper code;
it is not an automated general proof of the Python interpreter. The proof
argument above and finite executable check have distinct scopes. Non-vacuity:
76,898 no-duplicate eligible-at-this-gate witnesses and 10,482 duplicate
blocker witnesses, including mixed separators, lone CR and CRLF. The old
helper and a single exact bare-CR omission mutant each disagree in 4,763
cases. Minimal observed counterexample: raw `a\rb`, target `a\nb`.
Neither missing-history nor unrelated errors can masquerade as this failure.

**F2 — history availability.** For a verified lock/snapshot while previewing
the supported upgrade target, classify the historical lookup as:
- Readable tree, path absent: no prior rule; first adoption may pass other gates.
- Readable tree and blob of exact prior rule: return canonical prior text.
- Readable tree and target-rule blob: no prior-rule match.
- Commit, root tree, nested tree, or referenced rule blob not readable:
  block with `locked_catalog_history_unavailable`, not an absent-rule result.

In the scoped production flow, the locked-history lookup is made before
manual duplication and scope eligibility, regardless of whether the current
managed section equals the excluded baseline. If the Git lookup fails with
a subprocess error, the helper raises Blocked, and plan records a blocker
before any candidate status assignment. If the path is absent from a
successfully read tree, it returns None without the error path. This is a
control-flow argument assuming the pinned Git interface, a verified lock and
snapshot, the exact upgrade target, and that Git reports unreadable objects as
failure. It does not prove Git object integrity for all corruptions, hostile
environments, or interactions outside the scoped branch.

The independent known-answer history oracle constructs isolated real Git
repositories, deliberately removes the specified loose object in each
fault-injection case, and expects the classification by fixture construction.
The known-valid absent-path and known-prior/target cases pass; the four
unavailable cases block for the exact code. All four fail on the old helper
and on the independent collapse-unavailable mutant; the CR-only mutant
passes all history cases. These reachable states show the bound is non-vacuous.
The existing native integration fixture separately tests the end-to-end
eligibility distinction (both verified snapshots, unpinned, same baseline).
These methods share assumptions about Git object IDs, the exact pinned
renderer and Python/Git semantics. They do not establish general availability,
nor compensate for missing native Windows evidence.

## Evidence map and results

| Claim | Evidence |
|---|---|
| Native preview remains preview-only | Unmodified exact-HEAD integration: 20 original + seven upgrade cases, before/after project/catalog/recovery file-tree hashes, exact return codes; PASS. |
| F1 | Current 87,380-case finite check: 0 differences; historical version and independent omission mutant: 4,763 intended differences. |
| F2 | Seven real Git fixture states: 0 differences; historical version and independent collapse mutant: four intended differences. |
| Other scope/upgrade gates | Existing 64 scope vector and 24 upgrade cases; targeted controls PASS; 24 original manual cases and four original history outcomes PASS. |
| Windows native / PowerShell / real project | Native Windows preview and follow-up harnesses PASS with PowerShell 7.7.1 and Python 3.12.16 (87,380 line cases; seven real Git history fixtures; PowerShell entrypoint). Real-project inventory: NOT RUN. |
| Hosted CI/CodeRabbit/production | NOT RUN by authorization; no remote changes or network-dependent test steps. |

Environment: Linux, Python 3.13.5, Git 2.56.1, preinstalled PyYAML 6.0.2,
jsonschema 4.19.2, platformdirs 4.3.7. The default Python 3.12.16 lacked
platformdirs, so the system interpreter was used; no dependencies were installed.
On native Windows the first follow-up harness run hit `PermissionError` when its
test-only `remove_object` fault injector unlinked a read-only Git loose object.
It now chmods only its own temporary fixture file before unlinking; both
harnesses then exited 0. Real-project inventory, broader end-to-end and release
readiness remain unverified. Security: test setup uses
temporary isolated repositories and Git network disabling; no real projects,
secrets or paid APIs. No dedicated performance benchmark: bounded test usage
and existing integration suffice for this narrow test-only patch, not a
performance claim. A full repository checkout/upstream suite was not run.
The final evidenced production helper is byte-identical to current HEAD.

## Reproduce

From the preview folder, use local read-only copies of the pinned catalogs:

```text
python -B test_preview.py --reference-catalog /local/prior --upgrade-reference-catalog /local/target
python -B test_review_followup.py --reference-catalog /local/prior --upgrade-reference-catalog /local/target
python -B test_review_followup.py --line-history-only --helper /local/e52e708/preview_shared_verification.py --reference-catalog /local/prior --upgrade-reference-catalog /local/target
```

Expected exit status: 0, 0, 1 respectively. The third command explicitly selects only the original line/history controls; the older helper does not implement the newer manifest/digest APIs. The default remains the full current suite. For the two targeted negative
controls, start from a temporary copy of the current helper and, separately,
remove only the second newline replacement, or replace only
`raise Blocked("locked_catalog_history_unavailable") from None` with
`return None`. Run the same supplemental verifier with --helper on each
copy: both must return 1 for the indicated differences and zero differences
in the unaffected check. Neither mutation survives. The corresponding
full logs follow in review-followup-71-results.txt.

Approval gate: no implementation change is needed for these original findings.
This patch adds reusable tests and evidence, not a request to merge.
Do not push, update or resolve threads, invoke reviewers, deploy or apply
anything without the owner's explicit authorization.
