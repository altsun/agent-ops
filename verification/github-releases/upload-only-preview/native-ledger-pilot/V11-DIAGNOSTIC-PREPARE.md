# V11 inactive prepare diagnostic: bounded failure observation

## Actual failure and scope

The single separately owner-approved V10 attempt
[53097359741](https://github.com/altsun/agent-ops/actions/runs/53097359741)
ran on signed main 72307a778d6a8ced24e54c5d8439ebde41fb0de0,
tree 4643c12f086e512e423c369025d73080fddb60fc, registered workflow
SHA-256 07fd72c87b6365fde3d62844689e0d2a781653625edc1ddf0ad7dc64e5ab30b5.
Actual prepare job 164422267701 passed the inline expiring context gate
and checkout then failed the native prepare step, with exact fixed
receipt {"result": "HOLD", "write_authority": false}, exit 2.
Artifact and owner-digest steps skipped; actual pilot job 164422376883
skipped; run terminal failure. Actual artifact count 0, owner environment
approval history empty, variable count 0, target workflow runs 0,
target still exact signed genesis 17acf2747bb0652b2b18133331c10fb1f1865a88.
No write or new grant. The old receipt has no reason or stage:
**actual internal causal stage remains UNKNOWN**.

Owner-context read-only actual API version 2026-03-10 run attempt response
has the reviewed run ID, path, SHA, ref, actor, triggering actor and
attempt fields; final job list shows the expected two jobs. This does not
establish the hosted token response or the point of failure during its
earlier prepare execution. GitHub documents ruleset bypass visibility;
the separately approved hidden-visibility discovery was already in
the exact setup. Do not infer it caused this failure. No token, payload,
raw provider response or individual credential was read or retained here.

## Proposed offline source only (L4)

The actual existing V10 transport and every historical proof/source file
remain byte-for-byte unchanged. This separate inactive prepare diagnostic
copies the exact native prepare prefix, including both nested sticky
invocation clocks, context, setup, retained first-step receipt,
pre/post native live fences, exact shared snapshot, exclusive local
manifest write and the same fixed read transport (32-call maximum
unchanged). There is no receipt or pilot phase in this module, no writer,
no environment approval, no default connection or credential discovery.
Direct CLI returns fixed HOLD, exit 2; tests inject inert connections.
Successful synthetic prepare returns the same original no-authority
receipt and literal manifest bytes, never a grant. No runtime source or
registered workflow is changed.

On HOLD the output has only five keys: result, write_authority (false),
stage, route, reason. Stage/route/reason are closed enums, not arbitrary
exception messages. Route means the last attempted fixed operation
within that stage; provider-read-unverified means that operation
failed the existing native parser/transport, not a proven status code
or cause. Gate codes are exact internal literals allowed only at their
corresponding stage. Other exceptions are unknown. A provider error
is classified generically and cannot expose its text, URL, request
arguments, header, token, response, exception body, clock readings or
raw payload. No access widening, new read route, retry or extra write.
The diagnostic alone cannot prove a specific provider response cause
or exclusive authority. A malicious error that exactly equals a fixed
gate label is not independently authenticated; route failure classification
takes precedence. These are diagnostics, not approval or security evidence.

The local candidate is based on the already integrated exact parent
c143aeb02e3e0cb4e42d0825d5d7ed60e3d6599f (same stipulated main tree),
not a new verified current merge commit. Rebind and independently review
against the actual latest signed main before any future publication.
A future registered V11 requires separately reviewed exact workflow
projection/hash and first-step source binding, not an input override
of the V10 current hash or reuse of the consumed run. Do not dispatch
or register this source; do not change the existing persistent-flag-free
V10 path. A future diagnostic-only live scope may use a prepare-only
workflow with no writer/environment step, but requires fresh exact owner
approval and safe current source review, free quota, a new expiring
setup, and no retry of this consumed pilot.

## Rerunnable independent proof

Run normal and optimized with existing Python and exact prior fixture:

~~~sh
python -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/check-expiring-diagnostic-prepare.py
python -I -B -O verification/github-releases/upload-only-preview/native-ledger-pilot/check-expiring-diagnostic-prepare.py
~~~

Actual Windows and WSL normal/optimized all four exit 0: 2 positives,
41 negatives, false positive/negative 0 for these literal enumerated
cases, 5/5 actual source omission mutants killed, writer calls 0.
Literal known-answer expected stages/routes/reasons are separately
listed in the checker and are not derived by running the new classifier.
Positive actual inert V10 prepare comparison requires equal receipt,
manifest bytes, read route census and exactly one token lookup for
both old and new; explicit hidden-visibility positive remains read-only.
Negatives include wrong actor/attempt, expiry, backward clock, receipt,
token shape/missing token, local root/manifest failure, final fence
failure, 14 actual fixed native route failures and five actual scoped
snapshot gate failures; unapproved hidden visibility fails. Mutants
remove route-failure tracking, fixed reason allowlist or route identity.
The leak mutant uses an explicitly synthetic token-like string and
proves the actual redaction test observes the difference. Neither
real secret nor actual provider is used. A missing connection factory
refuses. This bounded finite regression is not universal proof of
runtime/platform behavior. No real dispatch, provider, workflow
registration or paid activity authorized by this evidence.

## Independent V2 malformed-shape correction

The V1 independent review reproduced an actual inert HTTP 200 JSON null
at the first run GET: the original V10 exact_live_fence expects a map
and .get on null raises AttributeError. V1 caught selected exception
classes, so this escaped the fixed diagnostic. This is a confirmed
diagnostic defect, NOT evidence it caused the real hosted V10 HOLD.

V2 catches ordinary Exception at both the read observer and outer
diagnostic boundaries, not BaseException. It preserves all original
read/status/size/clock/protection decisions, does not retry or add I/O,
and never outputs exception details. A malformed successfully parsed
JSON value receives fixed stage/last route/unknown; a custom ordinary
exception raised during a read/close operation receives generic
provider-read-unverified and its fixed route. Actual 200 null, list,
nested actor/job/ruleset/signature/tree malformed responses and custom
read/close failures are independent literal controls. Two actual source
mutants restoring the narrow catch reproduce the escaped AttributeError
or lost read-failure classification. KeyboardInterrupt remains a
process-level interruption and is not swallowed. Zero writes or
manifest creation in malformed/provider failure controls.
