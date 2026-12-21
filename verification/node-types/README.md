# Node runtime/types compatibility (PR #64)

Baseline: `altsun/agent-ops` main `98d8ae5ecb0cf65031fb1728d47c8881e32991f8`;
PR #64 HEAD `3b8b30fbf65c296135e25fcb27023d6c439dbabd`.
Checks run [49252337287](https://github.com/altsun/agent-ops/actions/runs/49252337287)
passed, but the API job uses Node 22 and the Windows client job runs Python only.
The mismatch already exists on main (types 26.6.11), not just the patch update.

## Decision

Node 22 is the CI baseline. Keep the existing `engines: >=22.12` declaration
without asserting that all newer majors or every Node 22 minor are tested.
In particular Vitest's reviewed engine range excludes some odd majors. The
floating CI pin selects the latest available 22.x; it does not certify 22.12.0
or provide a fixed security patch floor. An explicit runtime upgrade or narrowing
engines is a separate review. Node types are an exact stable 22.x pin, at least
22.12.0 for Vite's peer range. A same-major types pin does not guarantee APIs
added in later Node 22 minors are available at the runtime floor.

Use 22.20.8 and undici-types 6.21.0 from the reviewed npm lock in
[healthtracker-front-end at cf646b4](https://github.com/altsun/healthtracker-front-end/blob/cf646b4878aa295c59e49988d90b6af17f6961b6/package-lock.json).
Full original lock was read through GitHub and transformed in memory: exactly
three package-map entries changed (root, node types, undici types), 138 entries
before/after. Package URLs and SHA512 fields are copied from that lock, not
invented. Registry tarballs and integrity verification remain unexecuted locally.
Vite 8.4.1, Vitest 5.1.2 and @types/pg remain unchanged. The first two peer ranges
accept 22.20.8; peer checks alone also accept 26.6.12 and cannot enforce this policy.

The npm root Dependabot entry ignores only `version-update:semver-major` for
`@types/node`. Same-major minor/patch and unrelated dependencies keep their
existing schedule. This is not a blanket version range denylist; security
updates outside the compatibility boundary must receive urgent manual triage
and still fail the compatibility gate until runtime/types are aligned. This
model concerns configured eligibility, not actual Dependabot service behavior.
See https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference#update-types-ignore.

## Formal verification (bounded, executable)

Invariant: CI runtime is major 22 and at least 22.12.0; declared/locked types
are stable, identical, major 22 and at least 22.12.0; installed types equal the
lock when requested; lock engines, single root resolution, reviewed peer ranges,
and the undici tilde constraint agree; both CI jobs run the installed gate after
`npm ci` before other Node tests. No success-on-missing-installed-evidence path.
The tuple oracle labels equivalence classes independently rather than invoking
version parsing or the predicate. The policy oracle uses same-major eligibility
instead of the configured update-type rule. A finite model is not an unbounded
proof of npm resolution, YAML semantics, OS behavior or API compatibility.

Adapted the stable major/pin oracle from [manga-reader](https://github.com/altsun/manga-reader/blob/35806692558f866d03e260c227dcde49b1fb4cf4/verification/node-types/check.mjs),
installed evidence and normalized-newline mutation strategy from
[healthtracker-front-end](https://github.com/altsun/healthtracker-front-end/blob/cf646b4878aa295c59e49988d90b6af17f6961b6/verification/dependabot/check.mjs),
and scoped config/peer checks from [relationships](https://github.com/altsun/relationships/blob/349b91d9c665dc4cf3830093a5b8eebf31f29851/verification/dependabot/check.mjs).
The narrow config reader deliberately fails closed on changed policy shapes;
legitimate new schedules/groups or workflow steps require reviewing the verifier.
It is not a general YAML parser or a branch-protection audit.

## API and Windows evidence

The smoke checks representative real API uses in `scripts/backup.ts` (exclusive
create, sync, link/unlink, hashing, child process, URL paths), `scripts/migrate.ts`
(read/readdir, SHA256), `services/api/src/local.ts` (Readable.toWeb with binary
chunks and Request duplex), `scripts/run-e2e.ts` (spawn/once), package scripts
(`--env-file`), `services/api/src/index.ts` (crypto.subtle, TextEncoder/Decoder,
Response.json), and `services/dashboard/worker.mjs` (AbortSignal.timeout).
It uses a temporary synthetic directory and child process, no socket, real DB,
production environment, or paid API. It does not execute the actual backup or
Windows ACL helper or assert Cloudflare Worker behavior.
Example of risk: fsPromises.mkdtempDisposable was introduced in Node 24.4.0
(https://nodejs.org/api/fs.html#fspromisesmkdtempdisposableprefix-options);
Node 22.16.0 returned undefined. This is an illustrative unsupported API, not a
finding that Agent Ops currently uses it.

## Reproduce

From a full trusted checkout with the new lock and Node 22:

```sh
node verification/node-types/check.mjs
node verification/node-types/runtime-smoke.mjs
npm ci --offline --no-audit --no-fund  # requires pre-populated matching cache
npm run verify:node-types
npm run typecheck
npm run build
```

The new Windows CI job performs normal locked install, installed verifier/smoke
and typecheck. The existing Linux API/PostgreSQL tests and build remain in place.
Normal `npm ci` in CI needs npm registry/cache access; the local harness is
otherwise offline. No additional workflow dispatch or deployment is intended.

## Evidence captured locally on 2026-12-14 (Node 22.16.0, Linux)

- Static metadata: 12,960 tuple states, 7 weakened-invariant mutants, 96
  policy states, 5 policy mutants; 63 input controls rejected across LF, CRLF
  and mixed newline forms (60 config/manifest/lock/workflow mutations + 3
  evidence mutations). Additional five malformed stable-version inputs rejected.
- Real runtime API smoke passed. An initial fixture used string chunks for
  Request.body; corrected to Buffer chunks to match IncomingMessage behavior.
- Installed-resolution path tested against explicitly synthetic package.json
  stubs (not real packages): correct tuple passes; installed 26.6.12 rejected;
  absent package rejected with MODULE_NOT_FOUND.
- Exact original manifest, CI and Dependabot Git blob SHA verified locally.
  Full lock read via connector; only a projection of its relevant entries was
  available in the runtime. The patch lock hunks use exact original context.
- No real dependency install/typecheck/build/full tests, no native Windows run,
  no minimum-version or Node 26 run. Full-checkout patch applicability and all
  installed tests remain acceptance gates; do not mark CI as passed on the new
  revision until actual results exist.
- No GitHub mutations, deploy, production DB access, reviewer invocation, or
  paid API during preparation. Existing PR #64 remains open.

## Synchronization after Dependabot and shared verification policy

Reconciled against main `dcf2f3d3c04e93b95e43479383f1fc28233e6f72`.
Dependabot had advanced the types to 26.6.12, not the Node 22 CI baseline.
Compared the complete JSON documents: repository engines and all unrelated
manifest fields remain unchanged, and only the root importer, Node declarations,
and their Undici declarations differ in the 138-entry lock. The two workflow
platforms still use Node 22; no new workflow or production action was added in
the sync.

On Linux Node 24.24.0, `node verification/node-types/check.mjs` exited zero:
12,960 tuple states, 7 tuple mutants, 96 policy states, 5 policy mutants, and 63
negative controls across LF, CRLF, and mixed line endings. The separate synthetic
API smoke also exited zero on Node 24, which is not evidence for Node 22.
Offline `npm ci` could not complete because the dependency cache lacked xtend.
Real installed compatibility, app tests, and native Windows on the reconciled
tree require fresh CI; the older successful run is not evidence for this tree.

`python verification/shared-rule/check.py` also exited zero on the merged
checkout (64 membership states, 12 profile cases, four negative controls).

## Agent Ops #95: setup-node action provenance and workflow gate

Risk L3 (supply-chain CI integrity). The two normal CI jobs must reference the
same full lowercase commit ID with a stable v7.x.y release comment. This pins
what Actions runs instead of trusting a mutable tag. Do not change the Node 22
runtime, cache, or installed checks. The already-pinned dashboard benchmark
workflow remains unchanged. Verify the label-to-commit mapping upstream for
every future update; the comment and syntax verifier alone cannot prove it.

For v7.2.0 the official [Git tag](https://api.github.com/repos/actions/setup-node/git/ref/tags/v7.2.0)
points to `8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce`, the same commit used by the existing
[dashboard benchmark](https://github.com/altsun/agent-ops/actions/runs/50706053018).
[The original failing run](https://github.com/altsun/agent-ops/actions/runs/50706052963)
showed both normal jobs reject the Dependabot mutable version tag at
`verify:node-types`, after the action itself had succeeded. That run predates
this change and is not acceptance evidence.

`node verification/node-types/check.mjs` checks both real job blocks and exhausts
18 labeled reference classes independently in each job over LF, CRLF and
mixed line endings: 972 cases, 12 accept and 960 reject for the intended pin
assertions. Manually assigned equivalence labels are the oracle; crossed pins
and labels, mutable tags, malformed hashes and labels, and the genuine approved
pin provide reachable acceptance and rejection witnesses. This is a bounded
workflow-gate model, not a general YAML proof, source-commit attestation, or
native runner execution. Original runtime, step-order and installed-evidence
assertions still apply; use both fresh Linux API and Windows checks for acceptance.

The existing benchmark workflow already adopted the v7.2.0 commit in #95, but
its separate offline policy checker still expected the v7.0.0 commit. It failed
at `Node pin/cache` before the policy update despite the earlier green native
benchmark. Keep that check exact: `python3 verification/dashboard-load/check-ci-policy.py`
now also tests rejection of the retired commit, a mutable tag, Node 24, and
enabled package-manager caching. It still checks the existing runner and
workload restrictions unchanged.
