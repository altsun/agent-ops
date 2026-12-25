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

The source package is built using hatchling. Existing cached seven tool
wheels checksum-verified against the reviewed pinned build-reference
manifest (SHA-256
`88a7acad9f8a8fa87dddcb583040d55a0bb2c9b0b287731e356b22e8358b2ed6`).
Hatchling 1.33.0 is inside the baseline declared range, not a claim that
baseline has a complete build lock. Reproducible `check-wheel.py` assumes
a disposable Linux Python 3.12 container with the candidate source
read-only at /repo, those seven cached wheels at /build-wheels, reviewed
pin-reference pyproject.toml read-only at /pins.toml, and installed
previously verified Node22.24.0 at /node/bin/node. Run with network none,
nonroot, read-only root, writable disposable /tmp, no added capabilities:
`python -I /repo/verification/dsh-reader-input-bound/check-wheel.py`.
The built wheel contains both exact MJS source files; the extracted
packaged reader processes one synthetic empty session with exit zero
and no output. Actual wheel SHA-256
`f960f598ce45977d48774e884eddbe4041cea3804b743195c63fd12381efa8e6`;
log SHA-256 `b4e334c75390bd2cc6b71dafb3bd42cd23a262e82362a1bdbd318e803cb558a5`.
No download, external execution, published wheel or release provenance
claim. Prior DSH reader environment evidence, which pins the historical
reader hash, remains historical; do not rewrite its hash to imply it
evaluated this new input helper.

Limits: finite state model of read admission, not arbitrary OS faults,
filesystem authority, continuously mutable file content with indistinguishable
metadata, whole-process memory, decompression/JSON record amplification,
stdout capture, real user logs or full security gate clearance.
