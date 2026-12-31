# Synthetic runtime/lock/artifact readiness planner (L3)

Prepared against Agent Ops main `fcd592942e83f142142409a2067e2726da8b9f34` (verified).
Read-only, advisory, synthetic-only prototype. Risk L3: inaccurate readiness or
an incomplete acquisition plan could incorrectly admit unverified dependency
inputs. Current-base revalidation after both type-stub merges: only uv.lock and their
separate verification paths changed since the prior reviewed base; this
prototype does not consume those actual lock bytes. Its source and example
fixtures are unchanged; all proof modes rerun on the current base.
No execution, CI, catalog, dependency, global configuration, cache or
deployment changes. This is not a replacement for:
- `verification/build-toolchain/check.py --uv-binary` (actual pinned executable
  digest and parsed manifest/lock/build pins);
- `verification/git-object-checkout-cache/preflight.py` (actual synthetic Git
  bundle bytes, source identity and object completeness);
- `verification/repository-size-budget` (Git object/storage metric, not network
  artifact download bytes).

## Contract and trust boundary

The caller supplies a bounded UTF-8 JSON document on stdin. Only a
`synthetic:...` scope, fictional `registry.example.invalid` URL with exact
filename, and `file:<filename>` dummy local-source alias are accepted. No
actual local paths, cache files, secrets, cache internals, registry access,
commands, downloads, installs or write actions are read or performed. All
observations and hashes are declarations by a synthetic fixture, not independent
measurements of a real executable, lockfile, cache or trusted authorization.
No raw input is echoed on invalid input. A result never grants authority.

The admission invariant is the conjunction of:
- exact supported host, shell, selected test lane, version and executable SHA-256
  for every required runtime; explicit complete operation closure and current
  observed lock SHA-256 and any build-pin digest;
- exact portable, case-distinct artifact identities, unique digests, known
  role/host, bounded sizes, exact source identity, applicable selected wheel
  tag and build pin (only generic py3-none-any and specifically listed
  Linux/Windows x64 CPython tags are supported). Any wheel/build-wheel
  requires declared and observed selected Python major 3 with existing
  exact runtime/identity/host/shell/lane binding. Missing or unsupported
  Python is UNKNOWN without a plan, even for universal wheels;
- complete matching manifest/cache census, fresh observations no older than
  3,600 seconds (inclusive), no future observations, exact declared digest
  and size of all available bytes, and separately observed metadata and
  manager-source materialization availability.

READY means this synthetic contract is satisfied, not that a real manager
can sync. HOLD means complete observations establish mismatch or explicit
miss. UNKNOWN means underspecified, invalid, stale, unsupported, incomplete
or ambiguous evidence. Non-READY is always fail-closed. A missing row is
UNKNOWN, unlike a complete explicit missing record with no claimed bytes.
A byte-identical local wheel is not a registry cache hit; expected origin,
observed origin, byte availability, manager-source materialization and
metadata availability remain separate. An available digest but missing
manager-source is HOLD without plan. Unknown closure/source means UNKNOWN,
never READY or a plan. Shell/host/lane are bound to executable receipts, not
global PATH. Supported host labels: linux-x64, windows-x64; shell labels:
bash, powershell; lane labels: node-tests, python-tests, combined-tests.
Exact major.minor.patch versions only. This does not implement a package
resolver, full wheel-tag compatibility, executable discovery or any real
cache inspection.

An explicit miss from the exact synthetic registry identity can produce
a proposed grouped plan only if every other gate is satisfied, metadata is
available, closure complete, and the declared artifact byte sum is at most
100 MiB. Up to 64 artifacts, each at most 50 MiB, positive integer bytes.
The plan binds host/shell/lane, runtimes/digests, lock/build digest, as-of,
sorted exact names/URLs/digests/byte sizes and declared approval status.
A declared-approved flag is not a verified owner decision. The sum is
only the *declared artifact byte total*, not network bytes/cost, metadata
overhead, all future downloads, or a promise that a manager can use them.
No actual acquisition or approval is directed; authority flags are always
false. A missing local source or other blocker produces no acquisition plan.
These bounds are prototype limits, not Git repository byte-budget thresholds.

## Reproduce

From the repository root:

    python -B verification/runtime-artifact-preflight/check.py
    python -B -O verification/runtime-artifact-preflight/check.py
    python -B verification/runtime-artifact-preflight/preflight.py < verification/runtime-artifact-preflight/example.json

In PowerShell, use Get-Content -Raw of the example piped to the command.
Example exits 1 (HOLD with explicit cache misses and grouped proposal); READY
exits 0, UNKNOWN exits 2. No global changes, CI or new dependencies.

The independent oracle enumerates all 256 combinations of eight literal
synthetic input dimensions (runtime/lock/build/source/bytes/freshness/host/
availability). Expected admission and plan derive from these input flags,
not the implementation result. 1 READY and 2 HOLD-with-plan witnesses show
non-vacuity; FP/FN 0/0 for READY within this space; full ternary decision and
plan-presence equality asserted. Fifty-seven targeted controls and six
actual CLI controls cover freshness boundaries, malformed/duplicate input,
unsupported identities and host/tag mismatches, source/metadata/closure
separation, plan budget boundary, order invariance and grouped plan.
Eighteen actual source omission mutants are detected with intended
counterexamples. The verifier checks explicit failures, not Python asserts,
and optimized execution remains fail-closed. Independent review found six
prior false admissions: a universal wheel with Python 2.7.18, 4.0.0 or absent
Python in a node-only lane had READY when available and an invalid plan
when explicitly missing. All six were reproduced before the correction.
The corrected literal controls cover both wheel roles, those three invalid
runtime states and Python 3.12, each available/missing; removal of the exact
Python major/presence guard is killed by its intended counterexample.

## Synthetic replay of failure classes

The following are invented metadata cases motivated by concrete review
blockers, not measurements of those caches or real provider usage.

- Agent Ops Typer #226: observed uv 0.13.7 vs required 0.14.0 -> HOLD;
  changed lock/build receipt (wheels-v7 vs v8 class) -> HOLD; an incomplete
  operation closure (e.g. lock check success but Ruff missing on sync) ->
  UNKNOWN, not an exact total/READY.
- Agent Ops #190 type-stub file vs registry identity: same filename/version
  and digest but file alias vs registry URL -> HOLD; bytes available with
  manager-source unavailable -> HOLD without plan. Metadata alone cannot
  establish tarball/wheel availability.
- Manga Reader #97: observed Node 26 instead of 24, Python 3.10 instead of
  3.12 -> HOLD; even matching version with wrong executable digest or
  different selected shell/lane -> HOLD. No real PATH changes.
- Synthetic plan example: three explicit known misses of 100, 200, 300
  declared bytes (one declared preapproved, two requiring approval). A
  naive per-unapproved-artifact rule yields 2 simulated approval steps;
  grouped plan yields 1 proposed approval group, still 3 missing artifacts,
  sum 600 declared bytes. This counts rule-level simulated decisions only,
  not actual saved user prompts, cache hits, elapsed time or cost.

Official uv source identity documentation:
https://docs.astral.sh/uv/concepts/cache/#dependency-caching (registry, URL,
local and extracted-wheel distinctions). The planner does not inspect
undocumented manager cache internals or treat a lock check alone as sync.

## Evidence and rollout

Native Windows Python normal/optimized and WSL Python normal/optimized:
identical result JSON, all exit 0 (see evidence.json). No live repository
data, cache acquisition, real package execution, real manager query,
deployment, CI, or provider permission was exercised. Synthetic data only.
Model bounds and SHA-256 assumptions do not prove real provenance, manager
state, total operation closure, or future compatibility. Browser/UI
not applicable. Full app regression/CI not run: no existing app, dependency
or CI changes. Recommended next pilot: independent review of the read-only
contract, then separately authorized real observation adapters in one repo
using documented resolver/manager interfaces, actual binary/manifest checks,
current immutable source bindings and sanitized metadata. Do not enable
automatic acquisition, budget changes or blocking CI from this prototype.
