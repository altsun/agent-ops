# Inactive one-window release admission (L4)

This is an offline proposal, not a replacement for the existing publisher.
The active release workflow, package format, version and deployment permissions
are unchanged from base e0c21342cd4ff475fb2f04c11d1ec31f1a051671 (tree
e58d5373d0d231f307bec3d835408805031b725f). No live maintenance writer
is configured: the staged default client and CLI refuse publication before
transport. Existing publisher behavior is unchanged. The fake transport and
in-memory claim are fixture seams, not a durable lock or verified owner trust.

## Properties and reproduction

From repository root on Linux with Python 3, Git and ssh-keygen already installed:

```sh
python -B verification/release-maintenance/check.py
python -O -B verification/release-maintenance/check.py
python -B verification/release-maintenance/check-model.py
python -O -B verification/release-maintenance/check-model.py
```

Compare stdout with the respective evidence JSON. The actual checker creates a
disposable signed Git commit and signed annotated tag, exercises the existing
release gate and provenance pipeline, binds the canonical existing plan bytes
and checks the exact three allowlisted package names, sizes and SHA-256.
The independent literal fixture checks exact operation counts, bytes, release
identity, negative outcome/no-write counts and replay. The bounded independent
model independently enumerates 49,152 worlds (10 admitted, FP/FN=0, 12 omission
witnesses). This is FP/FN within the abstract finite model, not a measurement
of provider security or all real-world risks. Actual checker: 2 synthetic
positive write sequences, 145 negative controls (85 numeric-type controls), 21 source mutation witnesses,
5 lost write-ACK cases, zero-write exact immutable replay, 11 live hard-HOLD
controls and one read scope control. Normal and optimized actual checks
exit 0 and emit identical output. No assertion-dependent guard. The existing
L4 GitHub Releases checker was separately run normally on this worktree and
matched its tracked evidence; optimized existing-suite rerun is not claimed.

## Admission and operational boundary

The canonical non-authorizing prepared record binds repository ID, exact
source/annotated tag+object, CI attempt 1 and release run/attempt 1, provenance
and package bytes. Independently observed owner numeric ID, environment and
writer ID must come from trusted configuration/evidence, not actor-name claims
or self-issued environment booleans. Observe exact run/jobs/approval history,
tag and signed commit, CI and current source around each bounded write. Exact
environment approval comment is `agentops-release-window-v1 sha256:<canonical
owner receipt digest>` for one short window (at most 15 min). Numeric IDs are strict positive bounded integers, never JSON booleans or
equal-valued floats. Receipt, independently configured and observed identities,
run/job/approval history, package evidence and nested asset identities are
checked without Python numeric coercion. Canonical bytes bind nested JSON.
The default staged transport rejects every non-GET; its inherited upload is
also explicitly overridden, and direct checked upload cannot bypass the fence.
Both raw transport entries reject non-GET and body-bearing GET before an
opener; the JSON path allows only fixed repository read paths, and binary
reads allow only exact API asset paths or previously validated asset-host
HTTPS redirects without authorization/cookies. Separate synthetic sentinels
exercise 16 transport negatives and 3 permitted GETs, with zero live network.
This is a normal class/API transport boundary, not protection against arbitrary
Python monkeypatching or deliberate direct invocation of the base class.
The digest binds
approved scope, nonce, exact prepared record and expiry. Uncertain identity,
clock, approval, writer inventory, census or data means HOLD. A GitHub approval
comment is not a cryptographic signature or provider CAS.

Draft-inclusive release census follows only strict bounded validated Link
pagination with fixed endpoint, rejects malformed discriminators, continuation
ambiguity, duplicate identities, or unproven termination. Asset census
is one page without continuation. Exact downloaded bytes are independently
hashed (16 MiB per asset/32 MiB total); narrowly validated HTTPS redirect to
known asset hosts never forwards authorization. Unknown response/path/redirect
is a hold, including possible safe false negatives.

Publication permits at most five fixture writes: one create draft, three
original asset uploads, one publish. Reobserve after every acknowledged write,
do not duplicate an uncertain operation; existing partial draft or uncertain
ACK means HOLD with no overwrite/delete/automatic repair/rollback. Final
readback requires exact immutable release and exact asset IDs/bytes.
Already-published exact immutable state is read-only replay. Repeated read
and local claim do not prove global exclusivity.

## Next approval and limitations

1. Separate owner approval for an inactive PR, ordinary free CI, and merge
   after exact review. No version, tag, release, publisher activation or
   permissions change in this candidate.
2. Separately approved read-only live census of actual repository identity,
   default/source ref, tag protection/signature/immutability policy, protected
   environment required reviewers/no bypass, observable writer roles and
   actual job/approval-history semantics. Proposed environment
   `agent-ops-release` and proposed prepare-success/publish-in-progress split
   are not yet verified/configured. Do not equate the workflow actor with
   actual token authority. No hard exclusive guarantee from these observations.
3. Separately authorize a reviewed executable bridge and its narrow settings:
   prepare/read and protected publish jobs, independent owner identity
   configuration, explicit exact one-time owner window/risk acceptance, no
   other writer, attempt 1, one invocation and no rerun. An owner-approved
   new signed version/tag only after this gate; no historical receipt invented.
   Require final immutable setting evidence. A persistent lock/atomic GitHub
   CAS is unavailable here and residual operator-window concurrency must be
   accepted explicitly or the writer stays HOLD.
4. If anything is unknown or a write ACK is uncertain, stop, preserve evidence
   and partial draft. No retry, credential fallback, forced tag, overwrite,
   delete, rollback or release repair under this scope.

Actual GitHub access, actual environment approval semantics, actual account
or writer identity, verified hard exclusivity, trusted live claim bridge,
hosted activation, Windows-native tests, and production release are NOT RUN.
No network/provider calls or actual release writes in this verification.
