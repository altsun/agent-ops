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
