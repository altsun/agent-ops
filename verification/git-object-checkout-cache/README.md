# Offline reusable Git object cache preflight (synthetic-only prototype)

Risk L2: reusable local source-checkout preparation, not a runtime change,
release gate, scanner, or automation. Base Agent Ops main
`c8e697af74d986270fa21459c13625dc611b605c`. No existing object-cache helper
was found; the only open PR at preparation was unrelated contributor
quickstart #156. This prototype does not change existing Git/hook/CI policy.

## Contract and trust boundary

A current, independently observed source identity is required **before**
reusing a cache. It includes a synthetic repository ID, one exact ref
(`refs/heads/main`), full 40-hex commit and tree, and one or more regular
dependency-lock blob IDs. A separate immutable cache receipt binds that
same source observation to SHA-256 of the complete Git bundle. Source and
receipt must match exactly; a locally cached commit alone is not evidence
that it is the current reviewed base. These fixture receipts do not prove
remote freshness, cryptographic identity/signature or source acquisition
authority. A future real integration would need a fresh authorized remote
observation and independently trusted provenance before any use.

The executable prototype accepts only a synthetic repository marker,
local regular input files inside a disposable workspace, and SHA-1 Git
object identities. It never fetches an external URL, installs a hook,
pushes a ref, executes source code, reads a real project or deploys.
On any failure it returns a reason-specific HOLD with nonzero status;
there is no automatic fallback, stale cache promotion, or remote write.

For independently observed input, the admission conditions are:

1. Strict source and cache-receipt schemas, unambiguous exact source/ref,
   base/tree and lock IDs, match between independently obtained source
   observation and cache receipt.
2. Copy only the bounded cached bundle into a fresh private scratch
   snapshot while computing SHA-256; match the receipt. Use those verified
   bytes, not a mutable source folder. Recheck original cache digest and
   length before reporting success.
3. Exact single bundle ref/base, verify bundle prerequisites in an empty
   bare Git repository, clone only from the verified local bundle. Require
   non-shallow, non-partial object store, no alternates, complete reachable
   object walk (no missing objects), full strict Git fsck, and no extra
   objects in the resulting checkout object store compared with that walk.
4. Exact cloned commit/tree, portable regular tracked tree entries only
   (no symlinks/gitlinks, unsafe names or case-insensitive collisions).
   Every case-folded path prefix must retain its exact literal spelling
   and file/directory kind across all tracked entries; the complete
   path alone is insufficient on case-insensitive platforms. Require exact
   pinned regular lock blob IDs; after detached checkout compare actual
   worktree lock bytes to the corresponding Git blobs, and require clean
   status. The clone generates its own local Git config, with no inherited
   credential helpers, global configuration or attribute filters. Remove
   clone's generated local bundle origin; never copy a source repository's
   configuration, untracked files, worktree, dependency tree, credentials,
   signing keys, alternates or active hooks.
5. Output SOURCE_READY is **source checkout only**; push/hook/merge/deploy
   authority are explicitly false. Optional keep-checkout makes a new
   exclusive child directory containing the independently cloned repo;
   existing checkout paths are not reused or overwritten. By default the
   entire verification checkout is disposable. Empty Git templates and
   isolated Git environment are only for these synthetic disposable
   clones, not a mechanism for disabling a required real repository hook.
   No push is implemented; an actual repository still requires its normal
   installed hook and all independent review/CI/owner gates.

The source observation schema is
`{schema: 1, repository: 'synthetic:<name>', ref: 'refs/heads/main', base: <sha>, tree: <sha>, locks: {<relative-path>: <blob-sha>}}`.
The receipt schema is `{schema: 1, source: <exact observation>, bundle_sha256: <sha256>}`.
JSON duplicate keys and ambiguous schemas are denied. The entrypoint is
`preflight.py --workspace <synthetic-directory> --observation observation.json --receipt receipt.json --bundle cache.bundle [--keep-checkout]`.
The fixture driver creates valid inputs from a disposable Git origin;
do not pass actual repository, credential, or production paths.

## Verification, independent oracle and controls

The bounded model has eight Boolean conditions for identity, digest,
complete object closure, expected tree, lock identity, safe topology,
clean independent checkout and immutable input. The independently
transcribed literal truth table admits only the all-valid world:
256 worlds, one reachable admission, zero modeled FP/FN. This is a finite
contract formulation, not a proof of all actual Git or filesystem behavior.

Actual entrypoint controls are separate. Fixture commits use fixed local
author/date, seeded independent bytes, and original lock bytes as
known answers; the driver derives each expected blob SHA-1 from original
bytes with Git's object header, not the preflight output. It independently
observes the source commit/tree by Git. Check exact source and raw lock
bytes in the resulting checkout, independently inspect no remote,
alternates, active source hook, local config marker or untracked source
sentinel copied, unchanged original cache and source sentinel bytes,
and no authority flags. The original 16 actual named controls are retained:
stale receipt, stale bundle head, wrong tree, wrong/missing/unsafe lock,
non-synthetic source ID, wrong digest, re-sealed truncated pack,
missing-base incremental bundle, extra ref, duplicate JSON, optimized
entrypoint, shallow fixture rejection, and unsupported symlink tree.
The shallow bundle is successfully constructed by the fixture Git and
the actual verifier refuses its clone on both native environments;
we do not call an unrelated exception a successful positive. Five further
topology fixtures are made with actual Git tree/commit objects (never
case-colliding filesystem paths): consistent shared directory spelling
is admitted, conflicting directory capitalization, nested directory
capitalization, file/directory kind, and file capitalization are refused
specifically as portable_path_conflict before checkout. Their independent
pairwise segment oracle compares literal expectations to the actual
entrypoint; both native environments execute all 21 named controls.

Five targeted **actual-source** mutants remove provenance, digest,
single-ref, tree, or lock-blob admission checks. For each mutation,
the baseline same negative fixture refuses with the intended reason;
the changed program incorrectly admits exactly that known-invalid
fixture. A sixth actual-source mutant removes the prefix consistency
guard; all four topology negatives demonstrate that the modified
tree-inspection function admits them, tested directly at that boundary
rather than materializing a conflicting filesystem tree. All six
mutants demonstrated, none surviving. No production or real repository
behavior inferred.

## Native replay and local benchmark

From repository root with trusted installed Git and Python 3.12+:

- `python -I -B verification/git-object-checkout-cache/check.py`:
  native Windows Python 3.12.0/Git 2.45.2.windows.1 and Ubuntu WSL
  Python 3.15.3/Git 2.34.1, both exit 0; 256 abstract worlds,
  1 admission, FP/FN 0, 21 actual controls including two positives and
  6/6 actual source mutants. See `receipt.windows.json` and `receipt.wsl.json`.
- `python -I -B -O verification/git-object-checkout-cache/check.py`:
  both exit 1 with explicit `Cache verification requires assertions enabled`
  before fixture work. The actual preflight `-O` entrypoint independently
  returns HOLD `optimized_python_disabled` (tested with valid fixture).
- `ruff check verification/git-object-checkout-cache` and
  `ruff format --check verification/git-object-checkout-cache`:
  existing Ruff 0.17.8, exit 0.
- `git diff --cached --check`: exit 0 before freezing.

Benchmark uses the same 4 synthetic commits, exact fixture base
`f8b361507d0f5074b576f0cdbcf821460b93a1d9`, original lock identities, and
8,392,638-byte bundle in each lane. Each of three pairs measures elapsed
wall time with Python perf_counter:
cold starts before ordinary local `git bundle create <new> refs/heads/main`,
then receipt construction and the same full preflight; warm reuses the
existing exact bundle and times the same full preflight, with receipt
written before the timer. Both include new disposable clone and proof;
cold/warm here mean cache state, **not** flushed hardware/OS page cache.
All cold bundles had the same digest as warm. No remote or bandwidth
simulation; interleaved 3-sample results may vary.

| Native environment | Cold seconds | Warm seconds | Median cold / warm |
| --- | --- | --- | --- |
| Windows | 1.5621, 1.5122, 1.4923 | 1.1783, 1.1034, 1.0503 | 1.5122 / 1.1034 |
| Ubuntu WSL | 0.6546, 0.6767, 0.6601 | 0.2320, 0.2565, 0.2357 | 0.6601 / 0.2357 |

This measures the local cache preparation tradeoff only. The earlier CK
full source clone demonstrates why avoiding repeated network acquisition
may matter, but no actual private repository, its history, lock files,
network, or mandatory pre-push hook was used as a benchmark. Do not
extrapolate these numbers to remote clone time, real hooks, or release CI.

## Limits / next step

The input bundle is capped at 256 MiB, graph walk at 100,000 objects,
JSON inputs at 64 KiB, 1–16 lock identities, individual Git calls at
120 seconds; supported names are deliberately conservative ASCII.
Only lock worktree bytes are directly compared with blob bytes; other
tracked content is bound by Git tree identity and clean status. The
object-inventory check covers the resulting Git object store, not a
cryptographic attestation of arbitrary pack encodings. Filesystem
concurrency/hostile mutation, untrusted Git binaries, malicious
compressed-resource exhaustion, other Git object formats, LFS, symlinks,
submodules, unusual paths and all real repository data are outside this
synthetic prototype's supported scope. A private verified snapshot
prevents reliance on a mutable bundle during clone; the final digest
checks observed cache stability, not arbitrary concurrent tamper history.
No platform-wide cache, dependency install, production adoption,
automatic invalidation, paid calls, remote mutation, scanner, CI, UI,
hook installation or enforcement changes. Screenshot evidence is NOT
APPLICABLE. A future independently approved integration must check
fresh source authority, actual workspace and normal hooks, use a
trusted private cache location with ownership/retention policy, and
review real repo limits before adoption.
