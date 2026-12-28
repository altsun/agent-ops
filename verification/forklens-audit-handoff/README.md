# ForkLens audit handoff: local read-only adapter

Risk L3: false source/identity binding, private data disclosure or mistaken
integration authority. Evaluated Agent Ops base
`cf45125c85b0ed0639bea990ed99b67ebdc015d8`, tree
`e9e6d7c567b5c81379f6e67f6c624c9d2d99bc6d`. This is a standalone
verification/interop utility, not a new Agent Ops wire schema, installed
adapter, hook, collector, database, dashboard or telemetry stream.

## Contract and use

The user explicitly opts in by selecting two existing local files: the exact
ForkLens 0.4 pinned comparison export (up to 256 KiB) and its
`forklens.audit-handoff.v1` manifest (up to 4 KiB). The manifest is canonical
UTF-8 pretty JSON with LF, one final newline, exact field order
`schema,sourceDigest,base,head`, and each identity's exact
`repository,id,sha` order. The digest binds the original ref kind/name in
the source without carrying it again in the manifest.

Use already available Python 3.12+; no package or dependency installation:

    python -B verification/forklens-audit-handoff/adapter.py --source ABSOLUTE_COMPARISON_JSON --handoff ABSOLUTE_HANDOFF_JSON

By default, a structurally valid and exactly bound pair yields `HOLD`,
`binding.source=manifest_source_exact`, and
`binding.expected=manifest_claim_only`. A manifest generated from the same
source is self-declared, not independent proof of source identity. If the
caller separately and deliberately confirms the exact expected digest and
both identities, all seven optional expected arguments must be supplied:

    python -B verification/forklens-audit-handoff/adapter.py --source ABSOLUTE_COMPARISON_JSON --handoff ABSOLUTE_HANDOFF_JSON --expected-digest EXPECTED_SHA256 --expected-base-repository EXPECTED_OWNER_REPO --expected-base-id EXPECTED_ID --expected-base-sha EXPECTED_COMMIT --expected-head-repository EXPECTED_FORK_REPO --expected-head-id EXPECTED_ID --expected-head-sha EXPECTED_COMMIT

An exact match sets `binding.expected=caller_expected_match`, still
**HOLD**. The tool cannot establish that separately supplied values were
independently acquired, that the repository is actually public, or that
provider identity, lineage, history or access is current. No external
confirmation or request is performed.

Optional independently selected `--plan ABSOLUTE_PLAN_JSON` and/or
`--audit ABSOLUTE_AUDIT_JSON` (16 KiB each) must exactly match the
reconstructed ForkLens HOLD plan/audit-v1 bytes. Without them, their
digests are computed locally and binding says `reconstructed_only`;
with them, validation requires exact byte equality and labels
`provided_exact_match`. The reconstructed legacy audit's
`caller_expected_match` is only a byte-compatible legacy field and is
not projected as independent expectation evidence by this adapter.

The standalone stdout descriptor
`agent-ops.forklens-handoff-review.v1` carries four exact artifact hashes
(source, manifest, reconstructed plan and reconstructed audit),
binding states, reported comparison counts and explicit coverage.
Unavailable file counts remain null; observed zero remains zero.
Every authority flag is false, readiness HOLD, provider/public access not
reverified, existing lineage reported only, CI/security/mergeability not
assessed and billing not applicable. It omits even repository names,
numeric IDs, branch/ref names and timestamps (bound by digest), as well
as subjects, authors, filenames, paths, raw JSON, credentials, prompts,
code, telemetry and user/project identifiers. It is not an ingestion
payload and must not be mapped to Agent Ops engineering metrics, cost,
security, CI, release or provider observations.

Invalid inputs exit 1, empty stdout and an exact allowlisted refusal
category on stderr; no raw exception, path, input value, stack or subprocess
text. Files are read only: bounded regular file bytes via explicit absolute
paths, no UNC syntax, Windows alternate stream or linked/reparse path,
opened file identity and size checked, byte length and mtime consistent.
This does not establish race-free filesystem access or classify every local
mount; the caller must select stable local files, not network storage.
No arbitrary code execution, network, real Git operation, installation or
persistent write is performed by the adapter. The test uses disposable
synthetic files only.

## Source semantics and independent formal model

The Python stdlib validator independently checks the full pinned 0.4/P3
source contract: exact closed field shapes, strict UTF-8 canonical JSON
and duplicate key refusal, safe integer range (not bool), canonical
repository pair and owner/repo constraints, exact distinct IDs/names/
40-hex SHA identities and branch/default/sha ref semantics, portable
four-digit UTC millisecond observation timestamps (including year 0000)
and chronological ordering, commit date validity, JS UTF-16 string bounds,
ahead/behind/status/total equality, pinned/unblocked bounded commit page
and later-page fullness, distinct commit identities, BASE excluded and
HEAD only last of a complete nonempty preview, file preview bounds/uniqueness
and fixed limit/scope. This preserves the existing P3 admissible source
contract; strict parsing also refuses unsupported numeric encodings and
noncanonical bytes rather than normalizing a caller artifact.

The byte serializer reproduces the exact ForkLens pretty UTF-8 JSON format,
including escaped U+2028/U+2029 and unpaired UTF-16 surrogate escapes;
it does not reconstruct missing source data. Reordering source bytes
changes its digest; it is never treated as the same source. Reconstructed
plan/audit digests use exact existing ForkLens P3 formats, checked against
actual Node known answers from [P3 receipt](https://github.com/altsun/forklens/blob/cd1b943c6458280e112939794bd7353353dfdcab/verification/ROADMAP-P3-INTEROP.md)
and [UI fixture](https://github.com/altsun/forklens/blob/032bd9a90be3d88c38b6b636b95989957d869fa5/verification/handoff-check.mjs).

Run offline from repo root:

    python -B verification/forklens-audit-handoff/verify.py
    python -B -O verification/forklens-audit-handoff/verify.py

The second command must exit 1 before evaluation (assertion integrity);
the adapter itself enforces its checks in normal and optimized mode.
Independent literal synthetic fixtures pair unknown files, observed zero,
partial/known files and the UI handoff; expected hashes and receipt
fields are specified independently of the adapter. Four manifest cases
(valid, wrong digest, wrong identity, wrong canonical order), five caller
expected cases, three supplied-plan cases and three supplied-audit cases
give 720 joint worlds (32 valid HOLD; 688 exact reason refusals). The
literal diagnostic table orders reason precedence and never credits a
crash or unrelated failure; known-positive worlds and distinct invalid
guards demonstrate non-vacuity. Additional exact controls cover source
semantics, later-page complete vs short, timestamp boundaries, Unicode,
manifest shape/size, optional artifacts, linked leaf/ancestor refusal
and privacy-minimized CLI outputs. Mutants target actual module source
once each; seven disabled guards must actually wrongly admit the known
invalid evidence; five semantic mutants must emit an observable wrong
evidence/coverage/privacy/diagnostic/authority outcome rather than crash.
No claim of unbounded model proof, general cross-language equivalence or
provider/public provenance.

## Actual execution receipt

Windows Python 3.12.0: normal exit 0, 720 worlds (32 HOLD/688 exact
refusals), four Node source/plan/audit known-answer triples and exact UI
manifest hash; 36 additional source refusals and one later-page positive,
nine timestamp cases (three HOLD), two Unicode positives, 12 manifest/
optional-size refusals, ten actual CLI executions (including optimized
adapter positive and negative), 12/12 actual source mutants detected.
Native symlink creation NOT RUN (platform/permission). Verifier -O exit 1
with explicit assertion-integrity refusal.

WSL Ubuntu-22.04 Python 3.10.12: same counts/digests and exit codes, actual
linked leaf and ancestor refusal PASS. This is supplementary evidence
below Agent Ops supported Python floor, not a native supported-runtime
claim. No new dependency/runtime obtained.

Actual cross-repo synthetic bridge also ran once on Windows Node 24.22.1:
read-only confirmed reviewed ForkLens UI exact HEAD
`032bd9a90be3d88c38b6b636b95989957d869fa5` and unchanged working bytes in
`src/core.mjs`, `prototypes/reviver/plan.mjs`, and
`prototypes/audit/audit.mjs`; called the actual `buildAuditHandoff`
function on the exact synthetic fixture in `verification/handoff-check.mjs`,
created plan/audit via the actual existing serializers and wrote only
four fresh disposable local test files. Passed those files to Python
adapter twice (with and without all explicit expectations), both exit 0,
no stderr, exact four hashes, respective HOLD evidence labels,
input bytes unchanged and temporary files removed. The versioned Python
verifier independently recreates the same literal fixture and known byte
digests, without importing or executing any external repository code.

| UI fixture artifact | SHA-256 |
| --- | --- |
| comparison | 2a3db5cce310b87d235127f6de7be77ffb3b43a4a488d61513294fe5ca43cefc |
| handoff | b7c119babe0fb7601a295db796147c7a6796eb9e11b95138e3e28477d77ab8cd |
| plan | 337a7bcc97cdcf6bc4f3872d38356c63c1f6387c9f53e128ea0e6b491cc06c89 |
| audit | a41bc9d254e6ef05e57ce3024d7e7d4643238293daa9179bc97fea7e8427aed1 |
| manifest-only descriptor (provided plan/audit) | eb5e4dcce71e7992f71952601436874f00d4ee221052cea6c02fdab7ff69b5d8 |
| caller-expected descriptor (provided plan/audit) | cf12f1bb7618f508ff766c48ecaa93626bb7112f9dec819976bbb00147bbb441 |

No actual Agent Ops runtime adapter installation, telemetry/database/
dashboard writes, provider API, real Git checkout or integration, CI/
security/billing/mergeability inference, scanner, paid API or production
action. New standalone paths only; all existing Agent Ops rules, schemas,
runtime, collector, tests, package and workflow bytes are unchanged.

## Current-base replay

The isolated checkout was fast-forwarded to exact Agent Ops main
375b4d6ef149fd72670e6fec854d3d3aefab9951 (tree
1826c4946099af3ef57cf329b695ecc0e2c057b0) after the shared attribution
rule merged. The six new-base paths are disjoint from this standalone
adapter. Shared Git rule blob 824be46b8f8ad0997c9d0325e20ae84d50b31d66
and verification rule blob 50035f0dd5e8453e4c2f9b0d0dd5508f4b05aa85
were reviewed. The complete standalone verifier was rerun against the
unchanged adapter/fixtures on Windows Python 3.12.0 and WSL Python 3.10.12
(normal exit 0, optimized verifier exit 1 on both); identical 720 worlds,
all exact Node digests, 36 source refusals, nine timestamp cases,
12 manifest/size refusals, ten CLI executions and 12 intended mutants.
WSL linked leaf/ancestor refusal passed; Windows link creation NOT RUN.
No Agent Ops existing implementation or shared-rule byte was modified.
Existing main CI is independent historical/base evidence, not a new
adapter-specific hosted verification.