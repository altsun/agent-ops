# Free-only canonical fallback preview (refs #273)

**L3 synthetic-only, inactive.** This is a bounded recommendation over invented
observations, not an implementable router, quota broker, model invocation, credential
rotation or approval. No live provider, configuration, benchmark ranking, cloud, network,
clock, ledger mutation, release, deployment or consumer integration. The existing default
is never changed. The result is not permission; activation requires a separate reviewed
scope. Source contracts are prototype Python fixtures, not production wire schemas.

## Versioned registry and trust contract

`preview(value, tick=<injected integer>, trusted=<independent fixture review digests>)` uses
exact typed primitive records, no caller clock, real identifiers or object hooks. The
canonical hash is SHA-256 of ASCII JSON, sorted keys, compact separators; all refs are
fabricated `syn-` names. Bounded input: depth 16, 32,768 nodes, 32 container entries,
128-character strings/keys; no cycles, custom objects, floats, raw credentials or URLs.

- `value`: schema_version 1, mode `SYNTHETIC_FALLBACK_PREVIEW`, registry, policy, candidates.
- The registry schema_version 1/revision `provider-alias-registry-v1` has
  `scope_context` (kind, provider, credential_ref, account_ref, project_ref, endpoint_ref,
  generation) and 1–8 aliases. LOCAL explicitly requires null credential/account/project;
  REMOTE requires exact synthetic refs. Each alias row has alias, canonical_model, context
  (the exact scope plus model=alias), reviewed_at, expires_at, review_status=VERIFIED.
  The interval is half-open, maximum 86,400 seconds. Duplicate aliases, conflicting/chain
  mappings, wrong context or stale/unknown review put the registry on HOLD. A canonical
  self alias is allowed. Equal aliases from another credential or scope must never collapse
  into this request; select and review a separate scope, not rotate credentials.
- Policy: exact registry_sha256, task_ref, configured_default (enrolled alias), reviewed_at,
  expires_at, allowed_aliases (unique alias + exact mapping_sha256), cause exactly
  `SYNTHETIC_PLAN_ONLY`. A changed mapping needs a new review/policy and evidence for the
  newly resolved canonical model; an old genuine classifier or health receipt for a
  different canonical model cannot transfer, even with reapproved registry. Billing
  denial is never a trigger. No live activation or authority is represented.
- Candidates: exact complete census of registered aliases, each {alias, blocked, cost,
  health}; missing, duplicate or unknown rows HOLD. `trusted` contains exact registry,
  policy and candidates SHA-256 digests from the independently supplied fictional review
  tuple. This is a test assumption, not a signature, attestation or mechanism for real
  credential authorization. Recomputing a synthetic digest is not actual approval.

## Admission and deterministic partition rule

The precise invariant is that each recommendation is in the supplied authorized scope,
represents at most one canonical class, and **every** registered alias in that class has
its own exact approval and current qualifying evidence. If any member is blocked,
ineligible, stale, unknown, unavailable or unapproved, suppress the entire class: do not
use another alias to avoid a denial/cooldown. Distinct canonical identities remain distinct
but this does not establish independent quota/budget pools or available aggregate capacity.
For eligible classes use the unmodified configured default if it belongs to that class,
otherwise lexical-minimum alias; order classes lexically by canonical ID. Recommend the
default representative if available, otherwise the first representative, as advice only.
No candidate means HOLD. Input reorder does not change grouping or recommended identity.

- Reuse exact #269 classifier via #271 `evaluate(snapshot, tick=tick)`; every candidate cost
  scope is the *resolved canonical model* plus exact registry credential/account/project/
  endpoint/provider/generation and task. Only `ELIGIBLE_PREVIEW` with class LOCAL/FREE_TIER,
  `FREE_ONLY`, no simulated allowance and count=1 qualifies. A fresh HTTP 200 cannot revive
  expired billing evidence. METERED_PREVIEW, PAID (including a paid included subscription
  with overage disabled) and PROMOTIONAL_CREDIT stay excluded. Two distinct healthy models
  under the same invented paid entitlement remain excluded while a separately entitled
  free candidate can qualify. No inference about a real subscription or shared pool.
- Require exact #272 remote `replay(trace)` with nonempty, wholly consumed, scoped trace,
  successful observation or explicit recovery, before trace deadline, under attempt cap,
  last observation age <60 synthetic seconds, exact tick/status match to current #271
  latest observation. A merely elapsed cooldown never becomes READY. Every earlier attempt
  must be free-only under its own historic exact cost snapshot; all prior pending accounting
  rows remain exact in the current hypothetical cost ledger (including other obligations).
  No settlement, reservation or actual retry. LOCAL is not supported by remote #272; instead
  require independently supplied explicit synthetic local READY observation with exact cost
  scope and same <60 age bound. No local execution/probe. A completed observation is only
  historical readiness evidence for separate future scope, not permission to retry it.
- Pin exact accepted source bytes of all three dependencies; LF or uniform CRLF only.
  Failure/exception gives closed HOLD with no raw error or partial recommendation. Receipt
  includes only synthetic configured-default alias and canonical/alias pairs, injected tick,
  exact input digest, declared closed status/reason, authority=false/default_changed=false.
  Registry/policy/census/readiness errors produce no selectable identity. No secret or raw
  credential/account/project IDs are returned. #270 live redaction integration is not claimed.

## Reproduce and formal evidence

From repository root, use previously installed locked environment; no installs required:

```
python -B verification/provider-fallback/check.py
python -B -O verification/provider-fallback/check.py
python -B -m pytest -q -p no:cacheprovider tests/test_provider_fallback.py
python -B -m ruff check --no-cache verification/provider-fallback tests/test_provider_fallback.py
```

Independent finite set/partition oracle (`check.py`): 2 partitions × 4 semantic states³ ×
2 defaults = 256 worlds, 112 eligible; expected classes = exact set of identities minus any
class with a non-GOOD (blocked, cooldown or paid) member. Expected representative derives
from the literal set/lexical rule, not the evaluator. Actual snapshots use genuine accepted
synthetic classifier, cost policy and health trace, no fake upstream PASS. Compare decision,
canonical/alias pairs, exact recommendation and unchanged default. Actual FP/FN/wrong
identity/duplicate counts 0/0/0/0. Positive distinct, duplicate group/default, and negative
blocked-member and all-ineligible worlds show non-vacuity. Independent literal controls:
43 including LOCAL, paid/credit/unknown, authentic old receipt at exact expiry, stored alias
remap + reapproval with old canonical evidence, stale/ambiguous/chain/context/generation,
complete census and trust binding, default/limit, health freshness/empty/terminal suffix,
actual recovery, previous accounting omission/state, successful trace at attempt cap,
mutation-free stable ordering, primitive-cycle and bool tick. All check closed reason,
count or exact identities, as applicable. 15 actual source mutations killed by intended
witnesses, including removed canonical grouping, per-alias permission, scope and registry/
policy binding, stale evidence, cooldown/health trace/attempt bounds, accounting preservation,
blocked class and cost decision; deliberate combined removal of free-class/mode/allowance
fences exposes paid-included preview. Any surviving mutant is a failure. No stats/model
ranking conclusion; enumerated finite partition evidence, not proof of arbitrary inputs.

Observed Windows Python 3.12.0 and WSL Python 3.10.12 normal and optimized stdlib replay:
all four PASS with identical 256 worlds/112 eligible and all 43 controls/15 mutations.
Native focused pytest included fallback, billing classification, cost policy, provider health
and harness redaction tests (8 passed); project-pinned Ruff 0.17.8 PASS. Replay commands
with those existing tests:

```
python -B -m pytest -q -p no:cacheprovider tests/test_provider_fallback.py tests/test_provider_billing_classification.py tests/test_provider_cost_policy.py tests/test_provider_health_preview.py tests/test_harness_redaction_preview.py
```

The baseline `4f8f0172` was bound to exact main `b95f16bd` after an unrelated three-file
merge-gate documentation change only. Upstream prototype/lock/test inputs and all three
new executable source files are unchanged; rerun on the current tree. Initial checker iterations caught a redundant registry mutant
witness and an aliased Python fixture original/latest observation (not an accepted gate);
separate witnesses and immutable original fixture corrected. Full repository suite and
hosted CI not run in this offline scope. No runtime/outbound activity, actual billing or
health classification, provider alias authenticity, real trust/identity, quota pool identity,
actual availability, simultaneous admission, ledger reconciliation or activation established.
