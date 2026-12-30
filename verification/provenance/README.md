# Offline release provenance

Run from a trusted, complete and isolated checkout with trusted Git configuration,
attributes and binaries. Use Git with SSH signing, OpenSSH and Python 3.12+.
Keep temporary storage private with room for a source tar. This helper checks
one release commit and one direct annotated SSH tag. It does not inspect ancestry,
prove original authorship, certify a repository owner or grant release approval.

1. Obtain owner/repo, exact tag, full reviewed SHA and allowed public keys from
   independent trusted records. Restrict the external OpenSSH allowed signers file
   to currently approved keys authorized for **both** roles for this project.
   Check revocation and key ownership separately. Never trust a file from the
   candidate tree or use a personal private key in this checker.
2. Review the formal evidence for the same SHA, including test failures and limits.
   Make a single evidence file. Export the exact Git tar in a binary-safe shell.
   Use identical Git version and attributes for reproduction. Export rules can
   omit files. Review submodules and LFS payloads separately.
3. For example, in Bash, with CHECK pointing to the trusted check.py and SHA
   set to the reviewed full ID, generate a local candidate outside the repo.

<!-- archive-example:start -->
```bash
archive_path="${ARCHIVE:-../source.tar}"
(
  for name in "${!GIT_@}"; do unset "$name"; done
  export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
  export GIT_NO_REPLACE_OBJECTS=1 GIT_ALLOW_PROTOCOL='' GIT_NO_LAZY_FETCH=1
  export GIT_TERMINAL_PROMPT=0 GIT_ATTR_NOSYSTEM=1
  git archive --format=tar --output="$archive_path" "$SHA"
) &&
python "$CHECK" --repo altsun/agent-ops --tag v1 --commit "$SHA" \
  --signers ../approved.allowed --archive "$archive_path" --evidence ../proof.zip \
  --candidate > ../candidate.json
```
<!-- archive-example:end -->

4. Only use output after exit zero. Independently review all fields. Authenticate
   the exact JSON bytes (UTF-8, final LF) with an approved detached signature and
   retain an independently verified timestamp over their SHA-256. Check issuer,
   digest, time and trust chain. No service is selected or contacted here. Without
   a receipt, time remains unknown. Keep private evidence outside public logs.
5. For later checks replace `--candidate > ../candidate.json` with
   `--expected ../authenticated.json` using the independently authenticated copy.
   Never generate the reference from the candidate during verification. Matching
   bytes say nothing about the quality of a proof. Exit 1 blocks acceptance.
   Other errors, missing inputs and unsupported formats also block acceptance.

## Optional GitHub web-flow merge provenance (Agent Ops only)

The default still requires an SSH-signed release commit and a direct annotated
SSH-signed tag. A GitHub Verified badge is not cryptographic evidence. This
separate opt-in path accepts only a cryptographically valid GitHub web-flow
merge signed by the pinned GitHub key for `altsun/agent-ops`, with separately
approved exact inputs. It does not itself create a tag, enable publication,
authorize any merge, prove general ancestry or replace hosted tag CI.

GitHub's [official signing documentation](https://docs.github.com/en/authentication/managing-commit-signature-verification/about-commit-signature-verification)
identifies the service's [web-flow public key](https://github.com/web-flow.gpg).
The observed public bundle (2026-12-30) is 2,483 bytes, SHA-256
`6e8af687f60cf3f403151c8fb1b26e95e6f9e424ca60cc8f3787bd4466a3ef84`, with
current primary/signing fingerprint `968479A1AFF927E37D1A566BB5690EEEBB952194`
(RSA 4096, created at epoch 1705428342, no expiration recorded in this bundle).
The old expired key in the same bundle is not accepted. Require separately
approved fresh observation of the exact official bytes and key state, not the
fixture in the candidate checkout. Key rotation, a changed bundle, or unknown
key status requires independent review and a new policy; there is no fallback.
As [GnuPG documents](https://gnupg.org/documentation/manuals/gnupg/gpgv.html),
`gpgv` assumes keyring trust and does not itself check expired/revoked keys.
The verifier checks exact current primary metadata with `gpg` in a temporary
isolated public keyring, then verifies original raw commit signature bytes with
`gpgv` and exact GOODSIG/VALIDSIG witnesses. One optional exact informational
`VERIFICATION_COMPLIANCE_MODE 23` is recognized for the observed GnuPG 2.2.27
format; it is never a success witness. VALIDSIG date must equal the UTC date
of the expected epoch; GOODSIG must have the exact observed GitHub identity.
NEWSIG has no arguments; KEY_CONSIDERED is limited to at most two exact
observed key witnesses; optional SIG_ID is at most one observed 27-character
base64-form token, exact UTC date and epoch. These informational fields do not
replace VALIDSIG. Invalid, unknown, duplicate compliance or SIG_ID, wrong key,
malformed or unsupported signatures fail closed. No actual private
key or user keyring is needed. Trusted local Git, Python, SSH and GnuPG binaries,
trusted clock and independently authenticated allowed-signers remain assumptions.
No offline copy can establish a later unobserved key revocation or rotation.

With separate owner authorization for this precise release, the trusted offline
reviewer may pass **all four** of `--github-merge-authority`,
`--github-merge-signature`, `--github-merge-principal`, and `--github-webflow-key`
to `check.py` (also available through `scripts/release_gate.py`). Inputs must
come from a trusted external source, not candidate-provided keys or assertions.
The authority is canonical UTF-8 JSON, sorted keys, compact separators and one LF;
no duplicate keys, floats or unauthorized fields. Integers must be positive,
including exact schema version 1. Pre-tag/local identity preflight scope only
(not publication acceptance) uses the original fields:

- `schema_version`, `repository`, `tag`, `tag_object`, `commit`
- `base_parent`, `pr_head`, `reviewed_tree`, `pull_request_number`
- `github_signer_fingerprint`, `github_key_sha256`, `signature_created_epoch`
- `key_observed_at`, `expires_at` (UTC epoch seconds, independently observed
  after signing and valid at verification; maximum 24-hour authority lifetime)
- `source_sha256`, `evidence_sha256`

A separate final release grant **must** add exactly `ci_evidence_sha256`,
`ci_run_id`, `ci_run_attempt` (attempt must be integer 1). The release gate
reads the CI receipt once, retains the exact raw bytes, checks its actual tag
push identity, reviewed workflow and success, then passes the digest of those
same bytes and parsed run ID/attempt to the checker. All three must match the
independently signed grant. Missing, partial, malformed, mismatched, stale or
preflight-only authority cannot authorize final release. The direct checker
uses `--github-merge-ci-sha256`, `--github-merge-ci-run-id`, and
`--github-merge-ci-run-attempt` as the typed binding from that trusted gate;
never obtain these from unverified claims or use direct preflight as a release
grant. The preflight's absence of these fields and options is intentional;
no hosted tag receipt exists before an actual separately approved tag event.
A signed grant and exact CI check are both necessary, neither substitutes for
the other. The gate does not issue owner approvals or infer hosting truth.

An independently authorized signer must authenticate the exact canonical bytes
using OpenSSH namespace `agent-ops-github-merge-authority-v1` and an explicitly
approved external principal and allowed-signers file. The PR number must come
from independently reviewed hosting receipts; local Git cannot establish it.
The first parent must be the reviewed base and ancestor of the second parent,
which must be the reviewed PR head with the same exact tree as the merge. Any
missing parent, unequal tree or unrelated shape is rejected. The raw commit
object hash and original signed payload are independently checked; only the
exact GitHub web-flow committer is allowed. The existing direct SSH tag, exact
archive, evidence and independently authenticated record checks still apply.
The release gate still independently requires actual matching hosted CI from
the exact tag-push event, not main push CI or an unrelated workflow run.

The active workflow is **unchanged** and does not supply these opt-in inputs.
This patch is preparatory/offline; hosted wiring, fresh owner authority,
independent authenticated provenance/timestamp, exact current main and CI,
a renewed local-tag decision and an explicit later remote tag/publication
approval remain separate prerequisites. Never use the test tag or ephemeral
fixture principal for actual publication.

### L4 offline evidence (2026-12-30)

The public historical example is Agent Ops PR #192 merge
`bffa453f77591858a2dfa1848341e47fbb8950fc`, exact tree
`93887b9f3a1c0fdf8a60bf4a0cba89912de9c60e`, ordered parents
`e0c21342cd4ff475fb2f04c11d1ec31f1a051671` and
`de3955ba91aa0d12e73b491229b25533031c387f`. The 402-byte raw signed
payload SHA-256 is `8592f388d89c5d1ebb75f5b2ef0b4b850d9e97f100cc4a5672851c1658d47f0c`;
802-byte PGP signature SHA-256 is
`9386419abad0b72cd2bef684db7e74c77119169b60081d6c6e780e1bc6d3f903`.
The independently recomputed object ID and official GitHub REST verification
payload matched; the signature matched modulo terminal LF. Actual native
GnuPG 2.4.5 and WSL GnuPG 2.2.27 verified cryptographically with the pinned
fingerprint and signature time 1798600110. Direct WSL `git verify-commit --raw`
underlying exit 0 was observed; its initial wrapper had CRLF terminal exit 2,
not a wrapper pass. Native ordinary GPG import encountered a local agent start
error; isolated public `gpgv` subsequently returned exit 0. Ordinary historical
main CI 52668491388 was green but is intentionally rejected as tag CI; no
actual tag CI or release tag was created. The fixture makes only a differently
named test tag in a disposable clone using fresh ephemeral SSH keys.

Run on a complete local clone containing that public historical commit:

```sh
python -I -B verification/provenance/check-webflow.py
python -I -B -O verification/provenance/check-webflow.py
python -I -B verification/provenance/test_offline.py
python -I -B -O verification/provenance/test_offline.py
python -I -B verification/github-releases/check-signed.py
python -I -B -O verification/github-releases/check-signed.py
```

Windows native and WSL candidate V1 passed normal/optimized with 6 positive,
52 negative, 6 source mutants, 320 literal oracle worlds FP/FN 0. Independent
review subsequently blocked V1: it did not bind exact raw final CI receipt to
the signed grant and permitted malformed status date/SIG_ID. V2 corrects both.
Each exact V2 platform/mode exits 0 with 8 positive, 75 reason-specific negative,
10 source mutants killed; independent literal 256 signature-status, 64 key-state
and 16 CI binding worlds yielded zero false positives/negatives (one admissible
per bounded model). V2 elapsed native 18.13/16.52 s, WSL 3.91/3.63 s.
New controls include real synthetic signed grant/mismatched
raw digest including whitespace, stale/different run, wrong attempt, boolean
alias, preflight-only, direct wrapper missing binding, attempt2, historical
checker refusal and malformed/duplicate SIG_ID/date. The actual final publication
path was NOT RUN; the final grant and CI bytes in controls are expressly synthetic.
Earlier candidate native passed but WSL rejected the optional informational
compliance row before the strict exact compatibility correction; prior transient
timing fixture was corrected to a strict future timestamp. Retained V1 and V2
machine results: `webflow-evidence.json`.
Existing WSL SSH provenance model (6561 states, 8 omissions; tag 32 states,
5 omissions; path 3 classes and 18 real Git rejections) passed both modes.
Existing WSL signed release gate passed both modes with exact committed
LICENSE, 8 paths, 3 assets, deterministic same-input archive and two negative
controls; no real service call. Native `python -I -B [-O]
verification/github-releases/check.py` completed both modes (177,147 gate
worlds, 2,049 publication worlds, 23 positive, 188 negative, 32 source
mutants, FP/FN 0); changed Python sources passed `ruff check --select F,E9`.
Full pytest, Node and hosted CI for this patch: NOT RUN. The historical
PGP merge example exercises the actual candidate `record` verifier directly,
not a complete release-gate acceptance. The release gate correctly requires
the verifier bytes to equal the tagged source blob; the historical merge
contains the old SSH-only verifier. A future independently reviewed merge
containing this policy and its own matching tag CI is required. Cryptographic libraries and hosting are not
proved by enumeration; this is a limited integration proof. No production,
paid services, real release, tag push, workflow activation or deployment.

## Manual audit and recovery

At release and monthly, inventory all active in-scope repositories. Record one
row per repository in private records. Inspect effective branch and tag rules,
including overlapping rules, admin exceptions, apps and bypass lists. Compare
against the previous audit. Investigate any drift or missing access. A missing
repository or unobserved setting remains unknown. No scheduler is installed.

| UTC | Repo and ref | Signed commits | Force push / deletion blocked | Tag protection | Bypass list | PR / CI / receipt | Restore date | Gaps and owner |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pending | altsun/agent-ops | unknown | unknown | unknown | unknown | pending | unknown | unassessed |

With backup authorization, preserve all required refs in a private independent
Git bundle alongside the signed record, receipt, tar and evidence. Restore in
an isolated empty location, compare each ref with the retained inventory, run
`git fsck --full` and repeat the authenticated check. Include separately backed
up LFS and submodule data where applicable. Record results before relying on it.

## Verification

Run `python verification/provenance/test_offline.py` as a standalone process
on Linux with sha256sum. Synthetic disposable keys never leave the fixture.
The policy model enumerates eight independent three-valued observations. The
only eligible vector consists entirely of known successes. Dropping any
condition admits a failure and an unknown. This is bounded model checking of
the decision rule only. The CLI checks a subset, with separate human review
for identity, evidence meaning, timestamp and hosting controls. The integration
oracle uses known file bytes, a known digest, a separate digest utility and
fixture refs. It shares Git and OpenSSH with the checker.

The L3 tag model enumerates all 32 combinations of ref syntax, existence,
exact tag/commit binding and the two signatures; the only accepting state
has all five witnesses and each dropped gate admits one counterexample.
Real CLI controls cover a signed hierarchical tag, malformed names and an
alias with mismatched binding. The archive control executes the documented
Bash export with a conflicting global `tar.umask`, compares its output to
an independently recorded baseline and checks that the ordinary export
produces different bytes. The path model checks unset, empty and explicit\n`ARCHIVE` inputs; the export and checker must always select the same path.\nThe full README example runs against fixture keys with default and custom\npaths, including a stale default archive during the custom-path run.\nThese checks do not prove Git/OpenSSH or arbitrary
local configuration, and do not exercise hosting or timestamp services.
