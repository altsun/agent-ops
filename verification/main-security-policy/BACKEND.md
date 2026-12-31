# Actual ForkLens backend and inactive caller (L3)

Separate candidate from approved policy/hosted source, based on Agent Ops
1e34e22cdb69d4cfefab25c20260a54924270818. The independently reviewed policy
V2 d726f61d9bc1bae8f4bc7b0b83a390f9ec8414cb, wrapper V2
ccc5d0a323c5884e5ff48b56403e6b4e06a4e35e and hosted V2
16c1c16b81667cfbcc04c581f12fedab88f72389 remain separate. Imported
admission.py, rules.yml and hosted.py are exact retained bytes. wrapper.py
adds only explicit subprocess env injection for the real backend. No active
workflow, real Docker command, acquisition, scanner, actual repo source
stage, network, hosted CI, remote mutation or deployment was performed.

## Hosted scope and activation boundaries

Authenticated prior metadata verified canonical public altsun/forklens
repository ID 1513733717, owner altsun ID 23631165, primary main; audited
current main 1540c3d301f877e0c0350b695c43910042d6faa3. One-time pilot
requires exact current before SHA (revalidate it immediately before caller
merge), exact event after=GITHUB_SHA, no create/delete/force, public,
nonfork/nonarchived, GitHub-hosted Linux X64, first attempt, ordinary push
and narrowly relevant source/caller paths. Future ordinary main rollout
requires separately reviewed relaxation of this one-time before binding.
No general auto gate or schedule. Only selected trusted GitHub environment
and expression-projected fields are read, no webhook payload, author
metadata, tokens, private files or unrelated environment. Python exact
numeric strings complement workflow guards; supplied env alone is not
cryptographic origin or owner authorization. Use only exact reviewed
central reusable workflow with contents:read, no secret forwarding,
immutable checkout action, persist-credentials false, separate central and
consumer checkout, exact checkout SHA and central clean approved commit.
The consumer depth 2 is intentionally bounded; missing actual ancestry
must fail closed rather than fetch broad history. Actual GitHub event
field presence/casing and reusable caller context remain NOT VERIFIED.

Both .yml.inactive files are outside .github/workflows and contain an
unresolved central commit placeholder. To avoid a self-referential commit
pin, first merge independently reviewed inactive central *source* after
approval, then prepare reusable workflow pinning that exact immutable
source commit, and finally prepare caller pinning the reviewed reusable
workflow commit. Check current ForkLens before SHA and central/source
integrity each time. No workflow activation or caller push until separately
approved. The bounded actual backend executable entrypoint offers
--preflight (metadata only), --acquire (immutable image pull only after
preflight), and --run (actual fixture/source only with existing exact image).
All three modes require approved hosted scope; literal env activation
marker is not a substitute for owner approval. Unauthorized local CLI modes
exit 2, never invoke the backend. No source content is staged during
preflight; actual runner stage follows only after approved acquisition/run.

## Actual subprocess and output boundary

The backend dispatches exact Docker argv grammar only, fixed local
/usr/bin/docker and local Unix socket, no shell, no general Docker
command/remote context. Root-owned regular non-world/group-writable
executable, private empty Docker config/HOME, hardcoded PATH and no
inherited credentials, proxy, alternate daemon or user config. Actual
Docker binary/daemon identity and options NOT VERIFIED on hosted runner.
Use immutable Semgrep CE image
semgrep/semgrep:1.188.0@sha256:6b9720fe4840fd9469f9189ce61a8cfa5ff6200c786e7ef5a822c3ec58f880c8
and local rules SHA256
34c9a94ead819ce606ba3e7811ff6cc81ab5d131458d327af1b141261529f357.
Acquisition is explicit, timeout 60s, bounded 4 MiB each stream, no raw
output. Verify RepoDigests after acquisition and before every fixture/source
creation. Actual registry digest/architecture resolution requires hosted
proof. No implicit pull, remote rule URL, Snyk, upload/SARIF or paid API.
Existing pinned source-only rules reused; before any real result, run actual
fixture with positive and negative known lines. Fixture must have exact
literal content digest/length and exact expected findings. Stage from actual
committed Git with no worktree reads, exact blob SHA1/length/SHA256, explicit
allowlist/size bounds and WSL no-follow descriptor seal/restore; scanner
UID65534 traverses only exact staged mount. Readback before/after each scan.
Same-UID external writer not proven absent; hosted isolation and recheck
are required. No broad chmod or source/data/history scan.

Named fixture and source containers use separate exact run/attempt/head
names, fixed labels, verified full ID/name/label/image, exact census
pre-check, precise stop/inspect/rm/full-name census cleanup, no broad
prune, force or foreign removal. Ambiguous attempted create without
authoritative ID remains UNVERIFIED even if observed census empty. Bounded
actual subprocess kills client on timeout/overflow/read failure, then
coordinator cleans verified exact container. Process budget max 300s per
run with reserved 60s for cleanup; actual acquisition separate max60s.
Hosted job timeout10min includes bounded checkout/setup. A hard runner
termination can prevent cleanup; do not claim global daemon cleanup.
Real Docker daemon behavior, timeout/partial creation, CLI schema and
ownership need actual one-pilot receipts. No upload of raw scanner
output, source/path fragments, credentials or diagnostics. Successful
actual run returns exact-head/manifest SHA256/source bytes/rules/image
and redacted counts plus fixture cleanup and known-control counts;
ADVISORY_RECEIPT_COMPLETE is a scoped receipt only, not security PASS.
Strict native scanner schema (including explicit skipped list) remains
NOT VERIFIED; if real schema differs, stop for reviewed adapter correction,
never fabricate empty skips. Actual Semgrep JS/TS/Python detection quality
not inferred from synthetic fixtures.

## Verification and review

Risk L3 because false event/receipt or cleanup may expose source or make a
misleading security claim. Independent literal 1024 projection worlds
FP/FN0/0, one admitted state; 23 targeted controls check numeric repo IDs,
exact base/activation/runner, malformed projection, exact Docker grammar,
cleanup reserve, fixture manifest and all three unauthorized actual CLI
entrypoints. Five template controls (three adverse source text mutations)
check exact identities, read-only, inactive commit placeholders and step
order. Actual subprocess runs use mock-docker.py with isolated synthetic
state files; no Docker binary was invoked. Eight actual child-process
fixture lifecycle controls cover success, wrong fixture, partial create,
foreign identity retained, timeout/stop/remove, ambiguous creation,
failed cleanup and wrong image. Synthetic sentinel environment is not
passed. Real disposable Git stages exact committed bytes vs dirty
worktree, metadata precheck and invalid event. Windows denies Linux mount;
WSL actual stage and fake executable exercise fixture-before-source pipeline
success, fixture failure no source, source bad receipt/timeout and exact
cleanup. Windows pipeline controls 4, WSL 7. Thirteen actual code mutants
detected. Four actual disposable Git mixed/non-JS controls reject JS plus Python/TS, Python-only, TS-only and JS plus TSX before any backend call; the first pilot accepts only .js/.mjs/.cjs under its reviewed source profile (not JSX/TS/Python). Both metadata precheck before acquisition and actual staged manifest before fixture independently enforce the gate. An explicit source restoration fault after source cleanup UNVERIFIED cannot reuse fixture cleanup COMPLETE; attempted source exceptions conservatively report UNVERIFIED. Four native normal/-O runs exit0; OS-specific control counts differ
only where Linux mount applicable. Prior policy/orchestration proofs remain
separate; local tests do not establish real scanner coverage, GitHub
context, daemon behavior or hosted acceptance.

Commands:
    python -B verification/main-security-policy/check-backend.py
    python -B -O verification/main-security-policy/check-backend.py

## Narrow actual pilot request

After independent review and integration on latest verified main, ask owner
to approve one free public ForkLens automatic main-push pilot (exact
current reviewed caller and central source/reusable workflow pins; src/
JavaScript only; existing native secret scanning retained). Authorize
ordinary free CI, explicit immutable Semgrep image public pull, actual
fixture+source scanner with isolated network-none container and exact
redacted receipt/cleanup, no manual dispatch/rerun, schedule, secrets,
private repos or deployment. Require observed actual exact main job/run
receipt, correct event fields, image/rule/commit/census bindings and actual
fixture detection/zero skipped/errors/cleanup. Any failure or unsupported
schema remains HOLD and must be reviewed, not bypassed. Public pilot
does not authorize automatic scans in other repos or ongoing budget.

## Latest-base replay (source remains inactive)

Prior backend V2 tree d16b1308b223bd0baedc744555a089b8b2bde182, old base
85b3203ffbf9bc6225247e1ecbcdb8259645e8f8. Independently regenerated the
88,784-byte full-index binary patch SHA-256
d234dfb70bc8c5f4a35777a2eb090ddc2cceb684d304ccf7e26f5675e5ba2646
and reapplied it byte-for-byte to verified signed current main
d0de8e2a966955f9c0fe144cfa74114c38aaff88 (tree
7629b0e96220e6287ea0402232a5da7bdd2c7d73). Exact ancestry advanced six commits
only across uv.lock and separate npm identity, runtime preflight and
types-jsonschema verification paths. No overlap. All nine implementation,
template, fixture and verifier source blobs unchanged; only this README and
backend-evidence.json update the current-base replay receipt. Prior evidence
SHA-256 2ad1ea7cc99bd2274524a068bda319e01bbb441394639a265c43eec4b2e4d429
retained separately with original staged tree.

Actual native Windows CPython3.12.0 and WSL Python3.10.12 commands above,
normal and optimized, all four exit 0. Independently literal 1024 worlds,
one admit, FP/FN0/0; 23 targeted, eight actual mock subprocess, four language,
13 detected actual mutants, five inactive template and one restoration control;
native pipeline 4, WSL pipeline 7. Docker NOT RUN in every receipt. Native
normal and optimized logs SHA-256
13615487b7c55ca0354c9862964a7eb993f27bc78c38e16af516d9f541d1febd;
WSL normal and optimized logs respectively
6fdc4d5233b1c3f212940e6c60e8dd150054a0a8414554dc8831352399950604 and
df4affc3422f77de572fe40e78e103fedfaf6dadfbdcc5479476aaeb126198f0
(the normal log additionally records Python version).
No actual image acquisition, scanner, Docker daemon, hosted runner, real source
stage, remote publication, active workflow, production or new provider call.
This is a local replay, not a hosted acceptance receipt or permission to
activate a caller. Existing standalone native repo-specific tests and ordinary
hosted CI remain separate gates.

## Second latest-base replay after #231

Reproduced the exact prior current-base 11-path patch SHA-256
3093f683b40a4f22c1287209fe07e5cefa3289a54cabbd0d89b93458a42df981
and applied byte-for-byte onto signed main
1e34e22cdb69d4cfefab25c20260a54924270818 (tree
fbb952352c34049ee917f029824265131a3900c4). Prior accepted base
d0de8e2a966955f9c0fe144cfa74114c38aaff88 advanced only three commits
and three separate npm identity guard documentation/source/test paths;
no collision. Prior current-base staged tree
fc9ad6a993cfc765d72287061ed3a88363bf8f5e remains preserved.
Current main ordinary checks 52969027787 and existing dynamic main
52969026426 are both successful at observation; not this candidate's CI.

Exact nine implementation/template/fixture/verifier blobs unchanged.
Native/WSL normal and optimized mock-backend replay repeated all four
exit0: 1024 worlds, one admit, FP/FN0/0, 23 targeted, eight actual mock
subprocess, four language, 13 source omission mutants, five template
checks and one restoration control. Native pipeline four, WSL seven.
Docker NOT RUN. Both new exact npm identity guard native normal/optimized
synthetic checks exit0, 121 worlds FP/FN0/0, 13 source mutants and six
fixture isolation mutants; actual scanner NOT RUN. No archive acquisition
or active scan.

Previous verified Windows CPython3.12 runtime reused without installing
anything: src tree, pyproject.toml, uv.lock, package-lock all exact same
blobs; actual installed60 mapping SHA-256
0901f45b89f2e684724ce01d22c8ad06114998d55262888c91dce27b22b094a5.
Process-only PYTHONPATH binds actual application module import to this
checkout; current-source identity independently checked prior to the
normal non-e2e pytest invocation. Actual full native regression:
862 passed, 21 skipped, 3 deselected, one existing warning, 390.37s,
exit0. Project mypy25 and Ruff src/tests passed. No new package install,
live provider, Docker/image pull, scanner, hosted caller, workflow
activation, remote mutation or deployment. Existing package/runtime
identity and native proof do not substitute for exact candidate hosted
Linux/Windows/API/ordinary CI or authorize actual ForkLens pilot.

## P1 synthetic Git fixture isolation correction

Exact reviewed parent 14ec33693377de46ec899ea5fb6f8ee3bf770d3c, underlying
main 1e34e22cdb69d4cfefab25c20260a54924270818. The actual Codex P1
finding (comment 5109555965) was reproduced on the original executable
pipeline under a wholly disposable synthetic global config containing an
inert rejecting pre-commit hook: exact Git commit exit 1 and literal
synthetic-hook-refusal marker. No real user's configuration or hooks were
read or executed in the negative witness. Previous original-stage and
current-base receipts remain historical.

Only check-backend.py's test harness changed. Both disposable pipeline and
language Git fixtures run inside a fresh allowlisted environment with
isolated HOME, USERPROFILE, XDG, TMP, explicit empty global/system config,
system-config opt-out, empty template and hooks directory, no inherited
Git override or unrelated variables. This scope includes actual wrapper
Git reads (which inherit process environment). A Popen observation checks
the exact environment for each fixture setup and wrapper Git process;
both roles must be reached. A literal oracle independently checks expected
key/path identity and exact environment before any malformed candidate
can launch Git. Context exit restores the previous environment. No
production wrapper/backend/CI/workflow changes, no alteration to user
config, global config or real push hooks.

Seven independent isolation controls include the actual old unwrapped
rejection, synthetic template injection witness, current clean commit and
empty hook/template positive, inherited fake Git repo/config and unrelated
variables, unsafe explicit child environment refusal, verified fixture
and wrapper read lifecycle, and outer environment restoration. Ten actual
source omission mutants challenge explicit global/system/nosystem,
template, hooks path, HOME, USERPROFILE, XDG, clearing inherited values,
and unsafe child environment override. Each refused for its intended
reason under safe synthetic inputs. The initial targeted harness typo
(str.as_posix) failed before the final replay and is retained in the
local receipt; no skipped test or runtime change.

Actual native Windows and WSL normal/optimized executions of the existing
check-backend.py command all exit0. Each: 1024 projection worlds, one
admitted, FP/FN0/0, 23 existing targeted controls, eight mock subprocess,
four language, five template, one restoration, 13 prior actual mutants,
seven new fixture-isolation controls and ten new real omission mutants.
Native pipeline4, WSL7. Docker NOT RUN. Existing proof command unchanged.

Same verified previous installed60 runtime, process-bound actual current
source, no acquisition/install. Actual full native pytest 862 passed,
21 skipped, three deselected, one existing warning, 445.05s exit0;
normal mypy25 and Ruff src/tests exit0. Exact log hashes in the JSON
receipt. These bounded tests establish the specified synthetic isolation
property; not guaranteed hostile host isolation or actual hosted runner,
Docker or scanner acceptance. No CI or remote publication during correction.
