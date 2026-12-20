# OSV PyPI Git evidence experiment • 2026-12-20

L3 coverage integrity. Decision for the real run remains INCOMPLETE. Research only.
No workflow, policy, network, scanner, or verdict changes.

## Observed input and deduction

[PR 89](https://github.com/altsun/agent-ops/pull/89) at 0044c0f1457eaf9113c54bbddd299eb3337e0c14.
[Job](https://github.com/altsun/agent-ops/actions/runs/50589669380/job/156100612387)
archive SHA-256 a5839883a9b8a8b3fb31da249a4cc41ad863744929e40780c64be4869fc89016.
62 registry pairs, 102 relevant IDs, 5667 comparisons, 10 unresolved entries, zero tuples on both sides.
No run artifacts listed. Digest alone cannot reconstruct the snapshot. Never substitute today's archive.

In compare_archive, each distinct Git-flagged advisory has at least one
unresolved entry because applicability marks that range unsupported.
Different advisory IDs have disjoint entries. Ten such witnesses exhaust
the ten unresolved entries. Every malformed explicit selector also sets
unknown. Thus exactly two of the ten entries carry both flags, even if an
entry has multiple invalid strings. Eight have only the Git flag among
reported categories. Unreported obstacles may remain. This deduction
depends on this revision's counting semantics. No package or commit identity follows.

## Evidence contract

Use the existing identity, projection, freshness and archive guards first.
Work per exact pin and trusted complete artifact inventory. Require independent
registry filename and SHA-256 agreement, verified build subject, authorized
builder, exact repository identity and immutable source revision, plus complete
authenticated parent closure. Require every distribution to agree. Never use
tag spelling, timestamps, release ordering, inferred aliases, or an advisory's
own versions as evidence for a source revision. A publish signature alone
does not establish what source was built. Do not fetch advisory URLs or run
untrusted build scripts. A future offline bundle must pin all input digests,
trust policy, provenance verification time and graph identity. No new live
lookups in the workflow. Keep output aggregate only.

This prototype assumes typed, trusted synthetic inputs. Registry and build
records are separate simulated channels from one fixture generator. A local
Git blob supplies an independent byte check against the fixture's expected
source. The toy format concatenates filename, NUL and source. No real wheel,
signature verification, trustworthy builder or live PyPI mapping is claimed.
The caller must bind the entry to the exact demo pin. Input parser hardening,
complete inventory discovery, replay protection and bounded resource budgets
remain prerequisites for integration. Never pass external inputs to this harness.

## Formal scope and checks

For one ordered Git introduction i and strict descendant fix f, define
A(x) as x and all its parents recursively. Membership for commit c is
i in A(c) and f outside A(c). This assumes complete event reporting including
branch fixes, no unreported cherry-picks, and the restricted single interval.
Reject unsupported shapes including zero introduction, limits, last_affected,
multiple intervals and inconsistent boundaries. The implementation builds
ancestor sets in topological order. Induction on that order proves the recurrence
for a complete DAG since each nonempty path starts with a parent edge.
The executable bounded check independently computes transitive closure by
Floyd-Warshall over all 64 ordered four-node DAGs and all 64 triples per graph.
367 inside, 525 outside, 3204 unknown. Real Git fixture exercises the introduction,
exclusive fix, branch, merge and pre-introduction. The oracle shares the assumed
interval semantics and fixture edges. It cannot detect wrong upstream assertions.

The 12-state product checks that existing positives persist and a gap remains
iff Git is unknown or another selector is unknown. All 45 possible placements
of the two opaque flags leave eight other entries. Five mutants rejected, zero
survivors. The archive-only negative control requires rejection for the expected
reason. One explicit 0.9 selector permits an active synthetic archive without
matching 1.2. The real compare_archive routine reproduces the three counts.
Shadow scenarios (hits, unresolved) are (0,2), (10,2), (0,10). No shadow output
can waive scanner tuple mismatch or emit a clean verdict. Test command success
only means the assertions held. No proof about unbounded production inputs.

## Reproduce

Run from the repository root
with Python 3.12.16, packaging 26.4 and Git 2.56.1 as tested.

    python -B verification/osv-report/check-git-probe.py
    python -B verification/osv-report/check-probe-mutations.py
    python -B verification/osv-report/check-pypi-coverage.py

All three exited 0. Existing suite passed six and skipped one pinned-wheel
runner test because the exact packaging 26.3 wheel was unavailable. Five
baseline source blobs matched main and the job revision. No scanner or hosted
run, throughput benchmark, or real snapshot replay. Ancestor sets may require
quadratic space. Keep the probe isolated. Next, replay only a verified original
snapshot privately, count eligible simple ranges and independently supported
artifact bindings before considering any coverage change. Keep opaque selectors
unresolved until authoritative independently checked corrections exist.

References: [OSV](https://ossf.github.io/osv-schema/),
[PyPI file provenance](https://docs.pypi.org/api/integrity/).
