# One bounded artifact-only public source projection

This is an L4 **build evidence only** pilot. It is not a release producer,
release packaging gate, authenticated provenance, signed attestation,
tag, deploy, source promotion or writer. Existing release.yml,
release-ledger workflows, canonical checks, rules and runtime are unchanged.
The blocked release path remains blocked. No official release asset name,
version, release manifest or publishing plan is produced.

## Exact subject and admission

Base `c89b8de05a84534e872311e2772f87ccca221b3d`, tree
`7a74238202388cb04765022031811581fe0629d3`. Existing read-only
release_package.py collector blob `1597164dac276fe851cf15a0cf2497efd2f02faf`.
The prior local build-only 28-file compressed projection (same tree)
was 31,153 bytes, SHA256
`3f4a1ed12d5e89a1c1e77f4a0036d3ccc19d17289c618d7b6ae9c22a91c25302`.
This pilot intentionally creates a differently named/uncompressed
NOT-A-RELEASE archive, not that gzip or the real release package.

The proposed workflow is limited to pull_request **opened** with the
workflow path changed, same exact public owner repository/branch
`mana/agentops-artifact-only-20270102`, main base above, attempt 1.
No push, tag, schedule, synchronize, reopen, dispatch or pull_request_target
trigger. One standard ubuntu-latest job, 4-minute limit, read-only contents,
checkout at PR HEAD (not synthetic merge), depth 2, no persisted credentials
or tags. Native Python must be 3.12, otherwise HOLD; nothing installs.
Pinned existing checkout and artifact actions, no secrets, token variable,
provider, release API or attestation write. Only the Actions artifact
uploader receives runner-managed artifact capability; no durable writer
authorization is implied. Its uploaded archive digest is not the TAR digest.
The exact job guard is reinforced by case-sensitive pure context checks
(unlike GitHub expression string comparison).

The exact base, sole parent, checkout HEAD and four added paths must match.
All 28 allowlisted source paths, Git blob IDs, modes and lengths are pinned
to current immutable **public committed** bytes; the function reads only
those named blobs, not the working tree, local config/credentials, logs,
data, other trees or generated/untracked files. Existing collector
comparison verifies identical payload, path, SHA256, size and mode for
all 28; no additional material is included. Public scope is not a secret
scan or an assertion that public source can never contain sensitive text.
The receipt includes only public base/head, repository, PR/run/attempt,
Python version, exact paths/modes/blob hashes/bytes counts and SHA256.
No account, credential, local path, email, raw prompt, environment dump or
runtime data is collected.

The deterministic USTAR projection uses the literal NOT-A-RELEASE root,
sorted members, only regular files with original ordinary executable mode,
zero timestamps/uid/gid and empty names. Build twice and require byte equality;
independently re-open and validate exact members/bytes/metadata before
and after writing. Output into a new temporary directory only; refuse
existing directory. Exact two named outputs, archive and JSON receipt,
combined raw size <=256 KiB; no broad directory/glob, overwrite, retries,
download, persistent storage policy or release-compatible output names.
Retention 1 day. Ordinary hosted public runner usage can be free but
artifact storage quota is separately accounted; remaining free entitlement
must be verified by owner before publication. Platform overhead and actual
stored size need hosted readback, not inference from local cap.

No claim of durable global one-use: event/type/base/branch/attempt narrow
the intended single opened PR but external ref changes/new PR identities,
provider failures and Actions internal behavior are not proven. Before
opening the one authorized PR independently verify exact reviewed signed
HEAD/base/tree and absent branch/competing writer; do not replace/recreate
branch, retry, reopen or trigger additional runs. Once main advances the
fixed base condition no longer admits. Keep feature ref for governance.
Actual run, action version availability, hosted runtime, artifact storage,
artifact ID/digest/expiration and download/readback remain NOT_RUN.
No actual release use or publication is authorized by this receipt.

## Rerunnable offline checks

From repository root using existing toolchain, no acquisitions:

    python -I -B verification/artifact-only-projection/check.py --public-base --yaml
    python -I -B -O verification/artifact-only-projection/check.py --public-base --yaml
    ruff check --no-cache verification/artifact-only-projection/build.py verification/artifact-only-projection/check.py

The literal independent finite oracle varies 11 context values against
one allowed fictional record; 2,048 worlds, exactly 1 positive, false
positives/false negatives 0/0. Eight path/diff/parent/head negatives (plus
head-equals-base); literal independent tar member/data/metadata witness
and five archive controls including order, extra member, content, mode
and bound; four actual disposable Git wrong-mode/oid/size/missing-file
negative controls, dirty worktree ignored and excluded synthetic file
never projected. Ten actual guard omissions (8 context, 1 exact additions,
1 wrong-mode pin) admit their known-negative witnesses, not crashes.
Synthetic two-commit fixture exercises full build, exact run-bound
NOT-A-RELEASE receipt and rejects existing output directory; only the
in-memory fixture's fixed base/pins are replaced, not the reviewed
public source or workflow. Workflow YAML checks explicit event,
permissions, runner, timeout, exact actions, every event field, literal
job condition, build command and exact upload paths/options.

Windows CPython 3.12.0 normal and -O, both full checks exit 0. Actual
public immutable source readback against original read-only collector:
28 members, 84,031 payload bytes, uncompressed TAR **112,640 bytes**
SHA256 `f9e4634537c98d8ab4803e1c44e42c32cd12e727bd3872c2a2f75537a58c954d`,
two builds equal in memory (no actual public artifact written).
Synthetic full build/no-overwrite PASS; YAML checks PASS; Ruff 0.17.8
no-cache exit 0. Initial build proof found a two-character abbreviated
copied pin; exact Git metadata corrected, all proof rerun. Initial Ruff
found three long literal lines and missing strict zip arguments, corrected
and full final proof rerun.

WSL Ubuntu 22.04 CPython 3.10.12 normal/-O stdlib checks exit 0 with
identical oracle/mutation/Git negative metrics; full synthetic build
correctly HOLD (runner_python), no output. Public-base collector and YAML
checks NOT_RUN on WSL; no runtime/dependency install. Modern Linux
schema-free full runtime and actual hosted 3.12 still require separate
independent and hosted verification.

Source identities (SHA256):
- workflow: `88b23f648d1ded3e045b3901aad5f40f6544d596620210b41e7e36adb70b8e85`
- build.py: `75c413b8c7464b86098eed365493f1b2bcb817b6584406e4d5e1140ce550ff23`
- check.py: `54fd6359cb46576bd04b342a62bbb3bda9b767e06fa6c914597c810c542f4043`

Official platform references: [artifact workflow documentation](https://docs.github.com/en/actions/tutorials/store-and-share-data),
[upload-artifact action](https://github.com/actions/upload-artifact),
[Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions).
Independent exact reviewer and approved free storage budget are mandatory
before actual hosted execution. A successful artifact-only run must not be
treated as acceptance of the signed real release or its writer.
