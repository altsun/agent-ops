# V10 exact registration candidate — source-only (L4)

Reviewed source base is signed main
`0e641bd38df407d6e664c1f076068b8bb8fb7e9a`,
tree `23cec09b40501bbda46dbbbf6b6ea7394cf7b9a0`,
ordered parents `709c0ce00a4e6ae2c1295a7ae35f6d3993dbb592` and
`c8f73485ffb567f9feb41955e2739f11ffced2ab`. The source-only V10
candidate merged via #256 and its ordinary post-main checks completed.
Actual live registered workflow at the base remains V9, SHA256
`5eb5260467ada3d1d77f46dfce2ad06687442bd3d1f9b2247f18617919d6f16a`,
flag absent and zero pilot/target runs; signed synthetic genesis unchanged.
This is a *local* source registration candidate only. No remote change,
credential, provider, flag, dispatch, tag, release or deployment.

## Exact registration and safety boundary

The **only active workflow path** proposed to change is
`.github/workflows/release-ledger-cas-pilot.yml`. Its local candidate
bytes are exactly the merged independently reviewed
`expiring-native.workflow.yml.disabled` SHA256
`07fd72c87b6365fde3d62844689e0d2a781653625edc1ddf0ad7dc64e5ab30b5`.
Do not edit the header, normalize provider timestamps or implicitly
repin: the tested native binder checks that exact byte hash before
explicit token lookup and later authenticates actual signed source and
observed workflow bytes. All 16 previously reviewed V10 source and
proof files retain their literal hashes. Other workflows, config,
release code, version and dependencies are unchanged.

The old persistent flag-based launch was explicitly rejected before
execution because the variable could remain enabled beyond the
authorized operation. That denial stands: do not reattempt, enable
the old variable, ask the user to perform that operation, or use a
second account/indirect route. This proposal is a genuinely different
expiring one-run authorization mechanism reviewed separately; no
persistent activation boolean, provider enable/disable mutation,
cleanup dependency, push/schedule/tag/release trigger or extra
permission.

Registration makes this manual-only workflow callable by the exact
owner context, not an authorization to run. Actual owner dispatch
must use a fresh independently reviewed exact canonical setup bound
to current signed source, fixed repo/ref/rules/env and absolute
expiry at most 900 seconds, actor/attempt1/source literal guard
before checkout or explicit token mapping, then an exact bounded
immutable manifest/artifact and a **separate actual owner environment
approval with exact run-specific digest**. The source then checks
native approval history, exact run identity/status, current main,
signed genesis, exact rule/environment protection/visibility and
same-run artifact, checks sticky invocation time and admits only the
two fixed synthetic expected-head requests. The native reader's
unchanged 32-call cap has no spare headroom; no broader transport.
Expired, abandoned, cancelled, wrong owner/source or cross-run replay
fails closed; the environment wait may be much longer than the job
timeout but never extends the absolute TTL. Environment approval
does not prove exclusive writer authority or global durable claim.
Same-run local consumption is not durable across runner replacement;
already in-flight requests cannot be recalled. The ephemeral job
token may be repo-wide and provider may allocate it before the first
step; no explicit lookup occurs before verified gate, and no real
write except later exact admitted synthetic pair. Actual provider
token/signature/error/approval/artifact/cancellation/CAS and cost
remain NOT RUN in this source registration proof. No real release
authorization or security clearance.

## Historical/current evidence separation

The unmodified old `check-registration.py` intentionally requires
the old active bytes; it would correctly reject the new source if
run against the current registration path. Never silence or loosen
that assertion. `check-v10-registration.py` instead reconstructs the
exact historical active bytes from the frozen historical projection
using its original header rule and independently checks the literal
old SHA. It pins the nine historical checker/dependency blobs, copies
them byte-identically into a disposable historical folder layout
with the exact historical workflow path, and executes the original
unmodified checker in that **historical** layout. Its result remains
128 scheduling worlds, 2 admitted FP/FN0, 14 actual Bash controls,
7 registration mutants plus 1 scheduling mutant. This does not
mislabel old source as the current registered workflow.

For current source the verifier independently pins all 16 V10
reviewed files, verifies actual active path exact current byte hash,
exact disabled-projection equality and full independent native
workflow structure/source proof. Seven actual current active-source
substitution/guard omission witnesses (old V9 bytes, trigger,
owner, expiry, environment, entry and persistent-flag regression)
are rejected. The previous checkers run intact with portable actual
shell harness adapters only; no provider, output or decision code is
replaced, no skip or synthetic shell evaluator. Their original source
hashes are independently pinned before importing any candidate module;
a positive and corrupted-source control plus actual pin omission mutant
exercise the boundary before import. Receipts are checked against
the independently reviewed literal counts. Native proof still
76 controls/9 Bash/6 mutants/two fake requests/32 max reads;
integration 96 scheduler worlds/2 admitted FP/FN0,30 Bash/4 inert
entry/14 mutants; pure 1792 worlds/3 admitted FP/FN0,42 controls/9 mutants.
Historical proof retains original results. These are bounded and
inert not native hosted acceptance.

## Portable actual shell and ordinary CI

The verifier discovers the actual Git executable on Windows, verifies
Git for Windows version and its exec-path inside the selected
installation, and uses that installation's actual Bash binary,
requiring the historical Git Bash path to resolve to the same binary.
On Linux the discovered Bash must be the actual OS /bin/bash.
No path guessing, fallback interpreter, sandbox bypass or skip.
A disposable child-only `python3` shell shim execs the exact running
Python interpreter (from its resolved executable path); before tests
an actual shell witness confirms that exact executable, version,
isolated and no-bytecode flags. No installation, global alias/PATH
change or copied interpreter. Only known synthetic env keys enter
child Bash, never the synthetic token or shell startup/PATH override;
four direct allowlist controls verify this. The exact generated shell
script bytes execute from a temporary file as Actions does.
Original historical source uses its exact prior shell invocation and
verified real Bash. If any executable or portability fact is missing,
the test fails rather than skipping or inventing a pass.

The new ordinary pytest wrapper
`tests/test_release_ledger_v10_registration.py` executes this current
registration verifier using the existing test interpreter without
network or additional packages; it requires all exact receipts.
No CI workflow edit. Rerun:

```
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-v10-registration.py
python -I -B -O verification/github-releases/upload-only-preview/native-ledger-pilot/check-v10-registration.py
python -B -m pytest -q tests/test_release_ledger_v10_registration.py
ruff check src tests
```

Actual registration proof does not run the native real connection
defaults. All native executable tests inject fake HTTPS connections.
Normal/optimized Windows/WSL local standalone proof and existing
native focused pytest/Ruff are the local evidence. The actual native
focused ordinary wrapper passed using the existing Python 3.12 interpreter
and pytest; exact locked Ruff 0.17.8 full src/tests passed (existing binary
SHA256 0391f88796936e274b9bd441e96ee71339d7cf55f7528c310d432ea3a6d1d59e).
WSL pytest unavailable (ModuleNotFoundError); all standalone WSL proof
commands executed using existing Python3 and Bash. No package acquisition
or claim of complete locked local environment. Actual hosted
ordinary CI, registered workflow scheduler, owner environment
approval, job token, free runner/artifact capacity, provider read/write
result and real releases still require separately authorized stages.
No claim that this source-only candidate proves a real pilot.

## Next gates

Independent exact L4 review first, fresh owner approval for normal
signed registration PR and one ordinary public CI/gated merge only,
fresh exact base/current scope, no existing competing work or active
pilot/target run. Verify actual post-main exact signed source, observed
workflow ID/path/hash (manual only) and zero runs, flag still absent,
rules history/environment and genesis intact. Registration PR/merge
does not grant launch. A fresh separately authorized exact one-time
dispatch and actual run/attempt/artifact owner digest approval,
free-capacity observation and authenticated pre/post protection
evidence are still required, with no retries on failure/uncertain ACK.
No tag/draft/upload/publish/deploy or production/paid action.

## Hosted Windows portability correction (PR #257)

Exact prior signed HEAD `eea695eb34cee1e8197eb5fa00b094639f67e378`,
tree `45c4f332d58d72f09b46d2cb9c7a0be2ef39c300`.
Actual hosted ordinary Windows job
[164404369057](https://github.com/altsun/agent-ops/actions/runs/53091660195/job/164404369057)
failed at the registration wrapper with `ValueError: Bash identity`.
The rest of that pytest invocation passed 867 tests, 17 skipped,
3 deselected; initial four other ordinary jobs and CodeQL were green.
The log identifies `windows-2025-vs2026` image
[win25-vs2026/20261213.340](https://github.com/actions/runner-images/releases/tag/win25-vs2026%2F20261213.340)
and checkout Git version `2.56.1.windows.2`. The actual raw Bash banner
was not logged. Do not invent the exact changed banner or claim the
failure was proven to be a particular build target. The failed
implementation specifically required the GNU banner prefix **and**
the substring `msys` somewhere in its output.
[Official Git for Windows release v2.56.1.windows.2](https://github.com/git-for-windows/git/releases/tag/v2.56.1.windows.2)
documents bundled Bash 5.3.20 and the Git for Windows MSYS2 runtime
based on Cygwin 3.6.12; the [official MSYS2/MINGW distinction](https://github.com/git-for-windows/git-for-windows.github.io/blob/main/content/the-difference-between-mingw-and-msys2.md)
explains the separate native Git and POSIX compatibility layer. The
compile-time label in a version banner is not authenticated installed
runtime identity. No runner package or binary was downloaded.

The narrow correction preserves Git installation discovery, Git core
path, exact historical Bash and actual child interpreter witness.
It sets C locale for the child and requires a strict GNU release
version/target format matching that same shell's builtin
`BASH_VERSION` and `MACHTYPE`. Windows selection independently
requires existing bundled Bash, MSYS runtime DLL, uname and cygpath
files resolved within the actual selected Git installation, an actual
MSYS/MINGW runtime uname (not standalone Cygwin/WSL/Linux), and exact
same-install cygpath mappings for the running Bash (selected wrapper
or its bundled underlying binary only), bundled Bash, runtime DLL,
uname and cygpath. Linux requires exact OS Bash, a GNU Linux target,
actual Linux uname and matching resolved running Bash path. Actual
shell fixture execution and exact Python3 shim witness are unchanged.
Do not use a banner substring to infer vendor identity, accept
arbitrary Bash or bypass a missing runtime/path observation.
This assumes the selected existing Git/OS installation is trusted;
it is not a cryptographic vendor-binary attestation.

Local actual native Git 2.45.2.windows.1 emitted Bash
5.2.26(1)-release / x86_64-pc-msys, builtin agreement and
MINGW64_NT-10.0-26300; actual cygpath identified its exact installed
Git usr/bin Bash and MSYS runtime. Two alternative GNU Windows
banner labels using documented release version 5.3.20 are explicitly
**constructed regression witnesses**, not claimed actual hosted
output. Old substring guard rejects those valid-format examples,
new predicate admits only with independent compatible runtime and
same-install mappings. Twenty literal identity controls (five
valid, fifteen invalid) include malformed GNU format, nonrelease
or mismatched version/machine, standalone Cygwin/Linux runtime,
arbitrary/wrong install paths, missing runtime witness and wrong OS.
Three actual source omission mutants expose version/machine,
runtime identity and exact path mapping defects. The actual current
and historical proof, shell/entry controls, previous reviewed V10
source and workflow projection remain unchanged; only portable
verifier, focused pytest receipt assertions and this evidence changed.

Final local verification reruns the full registration checker
normal/optimized in Windows and WSL, focused native pytest and
existing exact Ruff. Actual CI rerun/Windows 2.56.1.windows.2
acceptance remains unverified until separately approved ordinary
CI on the corrected exact source. If a different actual hosted
identity is not supported by these explicit runtime observations,
HOLD rather than broadening detection or skipping the test.
No dependency install, workflow source change, provider, activation,
dispatch or other remote action is part of this portability patch.
