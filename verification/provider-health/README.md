# Provider health and bounded cooldown preview (#272)

Risk L3 (retry, cost and task-admission invariants). Inactive synthetic
reference only. This directory has no CLI, provider adapter, API, credential
lookup, billing write, route, scheduler or retry executor. No production
module, dependency, workflow, release, deployment, or shared rule is changed.
The ordinary pytest wrapper executes only the fixture checker. The issue
references are non-closing.

## Specification

The input is a fictitious, typed, closed object with a synthetic scope
(`task_ref`, remote context, policy revision from #271), start and exclusive
deadline, and at most 12 events. Exact integer UTC fixture times, strictly
increasing event times and unique event references are required. Maximum
elapsed time is 900 seconds; maximum **three total** hypothetical attempts
(including the initial one), not three retries. No wall clock, actual
account, identity, transport, network, credential or provider response is
consulted. Synthetic reference strings are accepted solely as fixture values.
The fixture caller's claimed observations are not authenticated facts.

| Current phase | Typed observation | Result |
| --- | --- | --- |
| READY | ATTEMPT with exact independently eligible current synthetic #271 snapshot | IN_FLIGHT, one fictitious attempt counted |
| READY | denied, unknown, stale or otherwise ineligible cost | DENIED, no new attempt |
| IN_FLIGHT | matching completed 2xx | SUCCEEDED, terminal |
| IN_FLIGHT | matching 429 with known-no-effect and valid wait 1..900 | COOLDOWN for max(30, wait) seconds, unless cap or deadline reached |
| IN_FLIGHT | matching 503 with known-no-effect and valid optional wait | COOLDOWN for max(30, wait), or 30 if absent; cap/deadline still apply |
| IN_FLIGHT | timeout, ambiguous effect, status/effect contradiction, unsupported result | HOLD, terminal; never repeat |
| COOLDOWN | independently supplied explicit 2xx recovery at/after cooldown boundary and before deadline | READY, no request or probe |
| COOLDOWN | early, uncertain, contradictory recovery or attempted admission | HOLD, terminal |
| Any nonterminal | deadline reached, restart, invalid scope/order, duplicate or unsupported event | EXHAUSTED or HOLD, no authority |
| Any terminal | any further event | same terminal outcome; no new attempt |

The model is deliberately conservative. A 429 without a valid explicit
wait is HOLD, not an invented default or a rate-limit workaround. The
30-second floor and 900-second ceilings are **provisional fictional policy**
for this experiment, not provider-specific recommendations. A wait outside
the remaining deadline exhausts the trace. A 503 has a conservative default
only when the response and known-no-effect condition are explicitly admitted.
Timeout always holds even if a fixture claims no effect; no ambiguous outcome
is retried. A successful result needs explicit COMPLETED, not a guessed
no-effect result. End-of-trace IN_FLIGHT means OUTCOME_MISSING/HOLD. Restart
requires separate durable evidence, not present here, so it always holds.
The receipt is bounded closed fixed names/enums, Boolean false authority and
billing_reclassified flags, attempt counts and typed synthetic cooldown
deadline only, not user metadata or raw errors. No receipt is a live action
authorization, and no future waiting or retry is actually scheduled.

## Cost boundary and context isolation

Reuse the existing exact #271 `verification/provider-cost-policy/evaluate.py`
canonical LF SHA-256 `dd4e0d032261aa617d060464c0a4034a3cb299380843acd680d8265ab3af04a2`.
It in turn pins the #269 classifier. Reject any source mismatch; ordinary
uniform CRLF conversion is explicitly supported, not arbitrary normalization.
Every admitted hypothetical attempt requires actual reevaluation at that
injected tick, exact task/context and request identity, count one, fresh
same-context 2xx observation, explicit eligible result and an unchanged
fictional policy after the first admission. Every earlier fictitious attempt
must remain counted in the current #271 ledger as the exact pending
estimate, regardless of a later no-effect observation; no assertion of actual
settlement or charge. Additionally every previously admitted accounting row,
including preexisting obligations and newly observed concurrent rows, must
remain present with the exact typed contents in each later eligible snapshot.
New rows and ordering changes are allowed; disappearance, mutation (including
pending-to-observed settlement) or replacement is HOLD/DENIED without a
trusted settlement mechanism, which this inert model intentionally omits.
This conservative rule applies even across accounting revisions or days;
it does not authorize reconciliation. A new or widened policy or changed admitted billing
class prevents further admission. #271 itself evaluates cost evidence separately
from availability; a 429/503 or timeout is not free-tier, paid, retirement or
billing classification evidence. No denied or unknown #271 result can admit
a subsequent attempt. Recovery is a separately supplied synthetic **observation**,
not a route permit, and the next hypothetical attempt still must pass every
cost and accounting gate. No rotation of credentials, projects, endpoints,
fallback provider or scope is implemented.

The input is bounded exact primitive objects, not executable caller-supplied
objects. Repeated context is validated again using pinned #269 types, including
generation integer (Boolean/float aliases refuse). Unsupported values return
fixed failure without echo. `transition` is an internal pure abstraction with
already-typed arguments only; `replay` is the validated fixture interface.
The model has no multi-writer or restart-safe reservation authority. #271
already documents simultaneous over-limit witnesses; this preview does not
resolve that operational coordination. No private input is read. #270 redaction
boundary is respected by constructing fixed receipts rather than emitting
request/response payloads or arbitrary diagnostics.

## Independent formal model and actual controls

The independent checker uses an explicitly enumerated decision table and
finite chronological reachability from READY, rather than the policy's
output as expected answers. Literal event classes cover success, denied
admission, rate limit, capacity, timeout, known/unknown/completed effects,
missing/valid/over-bound waits, recovery and restart. The 13 discrete ticks
represent before/equal/after cooldown and deadline boundaries over a
120-second horizon. The oracle builds its own reachable-state set and the
actual implementation is compared at every finite state/symbol transition.
States are retained to represent skipped ticks; this abstraction may include
states that need more concrete events than the 12-event validator permits,
a conservative over-approximation, not a coverage claim for all times.
The count invariant is by induction: initial count zero; admitted READY
adds exactly one only below three; every other transition preserves count;
terminal states are absorbing. The independent table explicitly witnesses
READY, IN_FLIGHT, COOLDOWN, SUCCEEDED, HOLD, DENIED, EXHAUSTED. All actual
finite transitions compare complete phase, reason, count and cooldown
deadline. FP/FN compare actual admission against table admission; wrong-stage
counts any tuple mismatch, not just authorization. The model does not
constitute a proof about actual provider status semantics or real scheduling.

The replay interface is separately exercised with literal complete synthetic
#271 inputs and exact known-answer results, including absent/wrong/stale
context, bool and float clock, duplicate event, restart, policy expansion,
missing or denied later cost, accounting omission, premature recovery,
terminal stickiness, missing outcome, confirmed success and exactly three
attempts. The actual #271 original receipt is constructed with the pinned
classifier on invented values; the health acceptance expectations are literal,
not derived from cost output. Each mutation changes actual health source
and must fail a relevant known-answer/transition assertion. The first
recognized difference is retained by the checker; no exception is counted
as a successful control unless it is an actual assertion mismatch. Shared
assumptions are the declared finite vocabulary, fictional cost input
provenance, and integrity of the pinned source, not live approval.

#244 fault fixtures remain an independent open handoff-recovery issue:
duplicate, delayed/out-of-order observations, timeout and restart are
represented here only at the health boundary. This does not implement
handoff recovery, evidence persistence, telemetry freshness #246 or spool
outage recovery #249.

## Reproduce and observed local results

From repository root, using already installed Python:
```text
python -I -B verification/provider-health/check.py
python -I -B -O verification/provider-health/check.py
python -I -B verification/provider-cost-policy/check.py
python -I -B -m pytest -p no:cacheprovider -q tests/test_provider_health_preview.py
ruff check --no-cache src tests verification/provider-health
```

On the exact candidate source with base
`16d0c95e3a9fd85da7a6b132fc444cc625c915f4` tree
`784e66e02134ab42e427ae2dd18f79d41522e146`, Windows native normal/optimized
and WSL Python 3.10.12 normal/optimized each returned exit 0: **32,825
transition comparisons**, 74 reachable abstract states, 20 independent
admission transitions, FP/FN 0/0, wrong-stage 0; 46 literal interface
controls, 15/15 actual source mutants killed, no survivors. Native ordinary
pytest wrapper 1/1 PASS and existing Ruff across src/tests and new proof
PASS (initial lint-only failure corrected). Existing #271 checker native
normal and WSL normal/optimized each exit 0: 1,280 worlds FP/FN 0/0,
810 arithmetic worlds FP/FN 0/0, 72 sequential worlds, 77 reason controls,
10 fault controls, 25 source mutants killed, actual provider calls zero.
The WSL Python version is an existing standalone fixture lane, not a claim
of the complete project dependency lock; WSL pytest/Ruff and full ordinary
hosted CI not run. No real provider call or operational retry made. These
are bounded synthetic verification results, not security clearance,
authorization, actual availability, quota, billing or lifecycle evidence.
Independent exact-HEAD review required before any source publication.

### V2 reviewer counterexample and correction

The independently reviewed V1 let an otherwise eligible retry omit the
initial pending syn-preexisting row while retaining its own earlier attempt,
at cap two. The omitted row manufactured a second admission, while retaining
it denied. V2 preserves every row from each admitted ledger, not just the
trace's own attempts. Literal paired controls verify dropped and retained
rows both deny at cap two, exact retained rows admit at cap three, and
same-cost mutation still denies. Newly observed rows at the second admission
are equally sticky at the third; reordered retained rows pass when the
independent count budget permits. Removing the new carry-forward guard is
an actual source mutant that fails these controls. Original V1 source and
proof remain separate; this V2 proof does not establish real accounting
freshness, settlement authority, or all-writer exclusion.
