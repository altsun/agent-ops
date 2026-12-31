# P3 dormant Dependency Updater manual read-only pilot (L3)

Base: signed Agent Ops main 16f31278cfba635fb4770d369ee252f9edb7d95c
(#203). This adds actual intended caller source and a workflow example
**outside .github/workflows**. No consumer or active workflow changes,
trigger, dispatch, token, actual provider call, real author census,
credential configuration, writer, schedule, permission setting or
deployment. The reviewed V2/P1/P2 source and proof remain unchanged.

## Exact intended manual-only profile

One future approved public repository only: altsun/dependency-updater,
repository ID 1385635242, owner/actor ID 23631165, default main. Require
workflow_dispatch, exact repository/owner/actor/triggering actor, GitHub-
hosted runner, first attempt, workflow ref under that repo and main,
exact workflow SHA equal event SHA, HTTPS GitHub origin, explicit input
confirm=approved-one-read-only-observation and debug off. No fork,
schedule, pull_request_target, arbitrary repo input or retry authorized.
Exact current base and central signed source must be independently observed
before the future trial. Runner context strings alone do not authenticate
authority; a caller can forge local environment strings. Actual hosted
workflow/run provenance, actor and effective token scope remain HOLD.

The dormant manual-workflow.yml.example specifies only Contents read and
Pull requests read, unspecified permissions none, one job, 3-minute
timeout and repository concurrency without cancel-in-progress. Uses
existing pinned checkout action; central repository checkout must be
pinned to exact independently reviewed signed postmerge SHA. The unresolved
__REVIEWED_CENTRAL_COMMIT_SHA__ deliberately makes the example unusable
unchanged. A later separate approved consumer PR must freeze that pin and
verify the exact installed workflow and effective permissions. No secrets
inheritance, PAT, app key, write token, create/approve PR setting, artifact
upload or auto merge. The workflow first checks clean immutable central
checkout, refuses debug, then uses a shell builtin to supply the existing
job token only over private stdin into an isolated environment. No credential
is a command argument or persisted file. No actual token was accessed;
future token format must match the narrow recognized ghs_ format or HOLD.
No secret dump, token echo, raw provider errors or author text.

The fixed CLI is inert without explicit manual mode and complete exact
context; token read happens after that guard. Trusted fixed child process
runs the same reviewed script with isolated Python (-I), sanitized explicit
context environment and bounded stdin; stderr discarded. Parent checks
exact revision/run/attempt, strict receipt keys/types, counts, scope,
writer/permission flags, evidence class and SHA-256 receipt digest before
printing only the bounded sanitized receipt. Child output is limited by the
trusted source to 2 KiB and validated by parent; subprocess communicate can
buffer output before validation and is not a hard memory cap for arbitrary
untrusted child code. Parent uses elapsed timeout <=125s, kill and bounded
2s termination readback, refuses if termination not verified. Initial
process creation/DNS and runner cancellation are external limitations;
the 3-minute hosted outer timeout is required and not yet tested. The
worker entry is a trusted internal subprocess interface, not a security
boundary against local source execution. Both parent and worker validate
exact context. No actual live worker invoked. No sandbox for untrusted
code; no descendants created by the fixed worker.

## Actual intended read-only path; coverage and authority limits

Reuse exact P1 fixed GET-only TLS transport, bounded responses/reads and V2
complete census, V4 pure generator pin, P2 matching-ref checks. Validate
selected repository metadata before data. Read known-present exact main
matching-ref/SHA before planning, repeat after and require stable result,
then final metadata/default head. If changed, require complete competing
open PR/file scope and P2 two-view target census with known-present
default control; exact target absence excludes mere prefix siblings,
malformed Git ref components and target descendants. Exact absence does not
prove parent namespace creatability, atomic snapshot, authorization or
future writer admission. No change: competing scope and target branch
absence explicitly NOT_RUN, connectivity-only true even though exact
default matching-ref control ran. No change cannot establish change-path
acceptance. Public repository read does not prove authenticated token
permissions; every receipt permission_verified=false and writer_authority=false.
Actual matching-ref completeness and effective permissions remain unverified.
A receipt digest is not a signature or grant. Failure emits constant HOLD
(no accepted receipt); actual provider calls UNKNOWN on failure rather
than falsely claim zero. No retries, no partial acceptance.

## Practical next step under separate owner authority

1. Independently review this dormant source and ordinary free central CI.
   If merged, freeze the exact signed central commit, recheck actual
   Dependency Updater HEAD and no overlapping PR, and ask owner for one
   separate consumer source-only PR installing the exact example with
   reviewed immutable pin. No schedule or writer, no trigger until explicit
   manual dispatch and applicable gates. Re-read current effective workflow
   permissions and exact actor/repository/ref context.
2. Owner approves one exact manual dispatch of that installed reader only;
   verify actual hosted receipt/run/attempt, token scope evidence, redaction,
   complete matching-ref default positive, deadline and final no writes.
   If NO_CHANGE, report read-only connectivity and NOT_RUN changed path.
   Do not synthesize real contribution or force an artificial PR just for
   that gate. A later actual changed receipt or separate approved isolated
   rehearsal is required for competing path acceptance.
3. After independently verified real read-only pilot, propose staggered
   weekly schedules across selected public repos separately. Future writer
   remains distinct selected-repository App/short-lived token proposal,
   exact live revalidation/approval, no auto merge, no write authority
   transferred from receipts. Actual App registration, permissions, schedule,
   writer, or deployment require separate owner approval.

Official references (primary docs):
- https://docs.github.com/en/actions/reference/workflows-and-actions/variables
- https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#permissions
- https://docs.github.com/en/rest/git/refs#list-matching-references

## Rerunnable bounded proof

128 literal context worlds (1 admitted), FP/FN 0; 16 independent literal
synthetic no-change/changed planner worlds and scoped matching-ref controls.
45 concrete negative controls; six actual source omission mutants and fourteen
workflow structural mutations killed, no survivors. Existing local PyYAML
parser used with duplicate-key rejection and BaseLoader to avoid YAML 1.1
on-key coercion; checks single manual job, permissions, pinned checkout,
bounded timeout and token seam. Actual GitHub Actions workflow schema,
permissions and activation NOT RUN. Native Windows/WSL actual trusted
synthetic child positive and sleeping child timeout/kill. Synthetic stdin
token only; no real provider or credentials. Parent refuses a synthetic
receipt as live; artificial live-shaped test is only shape validation,
never an actual observation. Actual prior six native P2/P1/V2 normal and
optimized proof commands PASS without source changes.

Run from root, existing PyYAML required (do not silently skip or install):
    python -B verification/contributors-reader-pilot/check.py
    python -O -B verification/contributors-reader-pilot/check.py

Native Windows Python 3.12.0/PyYAML 6.0.4 and WSL Python 3.10.12/PyYAML
5.4.1 normal/optimized all four exit 0 identical. Bounded controls and
mutation models do not prove all provider/process/concurrency behaviors.
Hosted CI NOT RUN, actual live authorization and token behavior HOLD.

## V2 independent-review correction and base integration

Prior staged tree e330a498d58a9eb142b32f9188bf06819ebae094 on signed
main 4fcc290ab8b2c1f1b3a458ff846e52cfa75b5cf7 retained. #203 changed eight
unrelated governance/catalog/documentation and review-template proof paths;
P2/P1/V2 reader sources, their evidence and V4 workflow exactly unchanged.
Refreshed current shared verification rules. Reapplied exact P3 source and
inactive example byte-identical. V2 changes only workflow checker and proof
receipts: independent strict YAML shape, literal exact admission expression,
manual confirm schema and exact command sequences (including line boundaries,
source-pin and clean checks in both steps, debug guards, isolated environment
forwarding and only one shell-builtin private stdin token handoff). Refuses
arbitrary added shell statements, token logs or arguments; no substring-only
admission or digest generated from the candidate template. Three previous
counterexamples now rejected: removed owner-actor guard, added token echo,
and removed both exact source-pin checks. Additional controls remove debug,
clean, ref or confirmation gates, substitute forwarded identity, or add a
token argv. 14 workflow mutants killed including all five prior controls.
Four actual Windows/WSL normal/optimized results identical: 128 context
worlds (1 admitted), 16 plan worlds, FP/FN 0, 45 negatives, six source and
14 workflow mutants, child positive and timeout-kill. Six prior native
normal/optimized regressions again pass. No real token, actual provider,
credentials, live workflow or authority.
