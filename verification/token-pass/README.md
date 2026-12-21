# Offline Token Pass policy model

This standalone verification prototype is separate from the Agent Ops provider API catalog,
telemetry, billing ledger and report totals. It neither contacts a provider nor activates a
feature, route, credential, CI job or subscription. It does not change historical pricing.

## Source facts and applicability

- Provider: Vercel AI Gateway. See the [billing guide](https://vercel.com/docs/ai-gateway/token-pass/billing),
  [plan and featured-model tables](https://vercel.com/docs/ai-gateway/token-pass) and
  [model and routing guide](https://vercel.com/docs/ai-gateway/token-pass/models-and-routing).
- Base lists USD $5/team/month, Plus $20/team/month; allowances are team-wide and shared across
  featured models, keys and users. Base allows 20% per fixed five-hour window; Plus has no
  such window. A Base window starts on the first eligible request when no window is active,
  rather than extending on each request. Plus max/min list-price equivalents differ by model.
  Headline $100/$200 equivalents are not gateway cash credits or integration-ready debits.
- Reconciliation uses an independently observed cycle and window state. New cycles require
  separate evidence and unused allowance is not rolled over. First cycle may be prorated.
  Cycle end is exclusive. Cross-cycle window carry semantics, prorated rounding and provider
  timing without evidence are not inferred. Amounts are exact abstract integer units; the
  Base demonstrator requires exact divisibility by five and doesn't infer provider rounding.
- A paid Gateway fallback is not Token Pass overage. Only standard credentials may fall
  back; this offline model points out the potential route but never approves it or predicts
  a charge. Scoped keys are documented as 403 (monthly exhaustion) or 429 (active window
  exhaustion). The model stays status-unknown for simultaneous limits or a request that
  would exceed a cap not yet exhausted; the docs do not define precedence or preflight limits.
- A budget fit is not proof of the serving provider. The model commits usage only for
  confirmed Token Pass outcomes; it never infers the debit from model list pricing or equivalent
  advertised credits. Usage and request inputs are synthetic; no production or live routing tests.

## Evidence

Run from the repo root with Node 22+ (no dependencies or network):

```sh
node verification/token-pass/check.mjs
```

The test-only `fixtures.metadata.json` sidecar carries `fixture_id` and
`synthetic: true` outside the modeled state/request envelope. The verifier
rejects missing, malformed, extra, or false metadata before running the
comparisons, and checks that neither field enters the modeled inputs.

Bounded exhaustive verification: 43,863 state/request tuples against an independent discrete
slot-set oracle, 11 reachable decision signatures, two sequential shared-window controls and
8/8 deliberately faulty implementations rejected. Properties: no quota overshoot, no carry
from an expired cycle, fixed (not rolling) windows at the 299/300-minute boundary, no
paid operation in any result, only witnessed provider usage changes state, and unchanged
input state. The two sequential operations check cross-model use of a single state and no
monthly reset at window rollover. The model is not a full proof of Vercel's billing implementation:
concurrency/ledger persistence, proration, real debit units and routed telemetry provenance are
unverified and deliberately out of scope.
