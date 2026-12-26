# Bounded DSH session snapshot acquisition (L3)

Base `db1bcba1cf0794a03d5490b7b473c0b172ee2550`. This follows the
existing offline DSH reader contract. The prior reader checked path size
and then read to EOF without a read-time bound. A changing file could
invalidate the earlier observation. The exact old block is replayed with
a tiny synthetic in-memory file API; no real session or large file is
used.

**Property:** for an admitted regular final-component file, read at most
the initial admitted size plus one sentinel byte, with an absolute
maximum allocation of 256 MiB + 1. A successful return has the exact
initial number of bytes and consistent before/open/after metadata.
Incomplete, changing, non-regular or final-component symbolic-link
inputs are rejected instead of returning a partial snapshot. Every
successful open has one attempted close, including IO failures. The
existing 256 MiB input and 512 MiB decompression limits, JSONL parsing,
allowlisted record output and Python import mapping are unchanged.
The existing importer handles a reader refusal as a skipped diagnostic;
no partial metadata is emitted from the rejected session, and a later explicit or scheduled
normal import can retry a stable file. No production session is read.

On POSIX, both nonblocking and no-follow flags are mandatory; an unsupported
or invalid flag value is refused before the open. This intentionally
rejects final-component symlinks that the old stat/read followed.
On Windows, final-component lstat plus matching opened-object metadata
is the available fallback; native regular-file behavior was verified.
This is not a general path containment, hardlink, attacker-controlled
filesystem/metadata or ancestry-race proof. No new permission, provider
call, upload, token access or application dependency is introduced.

## Reproduce

Run from the root with the baseline blob accessible, and create the
temporary baseline file **outside** the checkout using byte-preserving
Git redirection:

    git show db1bcba1cf0794a03d5490b7b473c0b172ee2550:src/agentops/dsh_session_reader.mjs > /tmp/dsh-reader-baseline.mjs
    node verification/dsh-reader-input-bound/check.mjs /tmp/dsh-reader-baseline.mjs
    python -m pytest -q tests/test_dsh_import.py
    python -m ruff check tests/test_dsh_import.py

On Windows, use an equivalent byte-preserving temporary path. The
ordinary synthetic pytest suite also runs the current checker without
a historical source parameter.

Independent oracle: enumerate regular/nonregular first/opened observations,
initial sizes 0..3, actual bytes 0..4, replacement/change classes,
short-read chunk sizes and two platform flag branches with a synthetic
cap of two. The preassigned snapshot-equality and byte-bound contract
defines the expected admissions, not implementation output. The real
helper receives the synthetic IO interface. 2,560 worlds, 12 admitted,
2,548 refused for the intended diagnostic; read/request count and
owned-file close checked in every world. Eight targeted mutations
rejected (bound, pre-open identity, sentinel, final descriptor/path
validation, closure and both mandatory POSIX open flags). Eight synthetic IO fault
controls exercise open/read/stat/close and invalid return values. Eight additional
flag controls cover missing/zero/overlapping/out-of-range POSIX flags and
Windows unsupported flags without a silent POSIX downgrade. Actual
small regular local files, directory refusal, limit refusal, and POSIX
final-component synthetic symlink refusal are separate witnesses.
The baseline fake read is three bytes despite the admitted cap of two;
no unbounded actual file or real data is used.

- Linux Node 22.24.0, Python 3.12.16, network-none disposable
  container, 60 existing verified parent-lock wheels: 2,560 worlds,
  8 mutations, 7 actual filesystem, 8 fault and 8 flag controls; Ruff PASS,
  40/40 targeted DSH tests. Log SHA-256
  `89e6a22536bb5319ac81b2f769a5c326e44ca16c6c8573f9b8e387bb43c8806a`.
- Native Windows Node 24.22.1, Python 3.12.0, isolated home/config/data
  directories and allowlisted process environment; 2,560 worlds, 8
  mutations, 6 actual filesystem, 8 fault and 8 flag controls; 40/40 tests.
  Log SHA-256 `28ddb9dc3fd58afeb9375d3082337236b4a14dc053a87265e107a9b7fcffee52`.
  Windows real symlink creation not attempted; no OS network namespace
  claim for native Windows.
- Exact source hashes: prior reader
  `c89efb6aea628da77ffd108b75540764f34639cb1295b2e68e1b739fc1327550`,
  candidate reader `bf1dad23a5871d2b9021ddd5bce1395843add1c80a4965b08c4ca7ba975e0df2`,
  helper `bbaba52df71ddb4bea573f4a7ef67005cf791fc585d09dc517e02e90372b01c7`.

## Wheel inclusion witness

Historical evidence (original PR before integration): seven cached tool wheels
were checksum-verified against the reviewed reference manifest SHA-256
`88a7acad9f8a8fa87dddcb583040d55a0bb2c9b0b287731e356b22e8358b2ed6`.
Hatchling 1.33.0 was within that historical candidate's declared range; it
was not a historical build lock. The resulting wheel contained both exact
MJS source files and one synthetic empty-session reader witness exited zero,
with no output. Historical wheel SHA-256
`f960f598ce45977d48774e884eddbe4041cea3804b743195c63fd12381efa8e6`;
historical log SHA-256
`b4e334c75390bd2cc6b71dafb3bd42cd23a262e82362a1bdbd318e803cb558a5`.
These are archived observations, not evidence that the integrated pinned
build has run.

Current integrated candidate: `check-wheel.py` now reuses the existing
`verification/build-toolchain/check.py` exact project/lock pin oracle.
It requires the current exact uv executable and all seven tool-wheel
digests from the reviewed build-wheel manifest. It builds offline twice
with fresh disposable cache directories and checks byte-identical wheel
output, complete package/schema member inventory and bytes, both exact DSH
module hashes, and project name/version/Python/dependency metadata. It does
not extract or execute any packaged application module. Use a pristine
checkout, a disposable nonroot Linux Python 3.12 environment, network none,
read-only source and inputs, writable disposable temporary storage, and
the exact reviewed wheel-only directory and Linux x86-64 uv 0.14.0 binary.
The metadata parser is loaded directly from the SHA-verified packaging 26.3
wheel, never from an ambient installation in actual mode. No new download
is authorized by this receipt.

    python -B verification/dsh-reader-input-bound/check-wheel.py --self-test
    python -B -O verification/dsh-reader-input-bound/check-wheel.py --self-test
    python -B verification/dsh-reader-input-bound/check-wheel.py --wheelhouse /build-wheels --uv /uv

Self-test independently constructs literal ZIP members/metadata from the
source fixture and checks the expected success and reason-specific refusals:
four build-pin mutations, missing or changed bytes for each DSH module,
unexpected member, invalid project identity/dependency metadata, duplicate
archive member, unequal repeat bytes, and four explicit parser-admission
refusals (preloaded ambient package or submodule, wrong version, wrong origin).
These controls test the verifier,
not an actual build. Both normal and optimized executions returned identical
static receipts: 4 positive, 18 negative, `actual_build=false` (Python
3.12.16 and ambient packaging 26.4 for synthetic controls only). Actual
mode first verifies the exact packaging 26.3 wheel digest and rejects
any preloaded packaging module before loading its parser directly from
that wheel. The parser-origin controls use inert synthetic module metadata,
not an actual pinned wheel import.
Actual current build executed in a separate network namespace with no routes,
nonroot UID 1000, read-only candidate and tool inputs, and fresh disposable
caches. Official metadata and all eight exact artifact sizes/digests matched;
the extracted uv executable also matched the pinned SHA-256. Both offline
builds succeeded and produced identical wheel SHA-256
`f049333cf6ba9b4758fcc0a3fa0d0863373978e9e2aff825d288d0aa367111a3`.
The wheel matched all 43 package/schema source members byte-for-byte,
both DSH module hashes, and required project metadata. The actual checker
did not execute any packaged application module.
After the callback-output change integrated on main
`814728ddbf957222199dbb5a4b5e67b5c152b02a`, the exact 43-member
source projection changed by one callback module. The prior wheel hash is
preserved only as superseded historical evidence in the receipt; the two
current builds used the complete merged projection and the same eight
already verified inputs. Main and old PR HEAD were unchanged before and
after this replay. No additional artifacts were acquired.
The evaluated source tree was `85776cf5277ef925ff849ed21ab8a489892dfa1d`;
this documentation and the receipt are added afterward without modifying
any build inputs, checker, package or schema bytes.
See `current-wheel-receipt.json` (SHA-256
`e10fa6c9c7c42ee280095a3237d8d4d909311990808a840a2aea0923683960a2`) for input identities,
environment, static control and actual build results. This is scoped current
wheel inclusion/reproducibility evidence; existing ordinary CI editable sync
is not itself a wheel inclusion proof. Independent exact-HEAD review and
required integration checks remain separate.

Prior DSH reader environment evidence, which pins the historical reader hash,
remains historical; do not rewrite its hash to imply it evaluated this new
input helper. No provider, production, scanner, published artifact, release
authority or full security gate claim.

Limits: finite state model of read admission, not arbitrary OS faults,
filesystem authority, continuously mutable file content with indistinguishable
metadata, whole-process memory, decompression/JSON record amplification,
stdout capture, real user logs or full security gate clearance.
