# Fixed Relationships closed-census width and capacity (L3)

Exact current local source base 60348b0c508ff9b238584a419ad0fe101da9bfb6,
tree 405313ec36fd184c24e0f7cb3b0fa9f405c8a97a. This correction is only
for the already fixed dormant Relationships reader, no consumer caller or
workflow installed or activated. Keep the default Dependency Updater
route/planner, existing canonical V4 pure source, exact historical
intent-bridge compatibility materializations, comparison/open/file routes
and #222 proof unchanged. No change to provider, credentials, permissions,
scheduler, writer, repository settings, or caps.

## Observed capacity problem and narrow design

Earlier separately authorized read-only public compact-response size
observations (aggregate only, not captured hosted wire bytes) estimated
100 closed rows at 2,229,858 bytes, exceeding the existing per-response
2,097,152-byte bound. At width 50, the actual public count distribution
was 50/50/44, compact response sizes 1,152,348 / 1,077,511 / 963,677
bytes. The double-read subtotal is 6,387,072 bytes, below the existing
8,388,608-byte cumulative budget but not proof that full reader scope fits.
No actual data or raw identities are retained here; no provider request
was made by this correction.

Use width 50 because the observed page sizes leave meaningful per-response
headroom while not increasing request count beyond the existing bounds.
A width smaller than 50 would not materially reduce the total bytes for
the same rows, and is not supported by additional observed size evidence.
No global cap expansion, compression, filtering away required identities,
or adaptive retry. Keep identity encoding, response2MiB, cumulative8MiB,
180 reads, 120s overall and existing 10s socket bounds. A large actual
response, aggregate limit, deadline or incompleteness remains HOLD.
The original max 20 pages remains: the fixed 50-row closed profile is
more restrictive (a full terminal page remains unverified, so at most 999
rows can be accepted with ordinary full pages and a final short page).
This is deliberate, not full future-census scalability.

The fixed adapter specializes exactly the pinned canonical pager's three
width literals: request query, maximum page length and conservative
short-terminal condition. It verifies the exact source digest before
isolating that single function, compiles it in a separate pure namespace,
and dispatches only for the fixed Relationships repository/ID and exact
closed-list query. All other original pager logic, including every raw
Link relation, exact authority/query/numeric repo alias, terminal/last
contradictions, previous-page evidence, bounds and no-follow links remains
unchanged. No live Link rewriting. Both existing reader and HTTPS wire
route gates validate the exact closed50 route, reject old100 or wrong
width/duplicate/malformed query, including the original bounded ASCII and
pre-parse lexical guard; open/file/compare routes remain unchanged.
The shared default reader/DU transport and canonical generator bytes
remain unchanged. Existing caller's immutable pins must be separately
reviewed/updated to the resulting exact source, not automatically changed.
The combined test alone adjusts the old known short synthetic closed
fixture route strings (two exact single short pages, no raw Link mutation),
retains v2-evidence.json byte-for-byte and executes the complete prior
combined oracle against the corrected fixed source with an explicit
current receipt. No historical pin silently repointed.

## Independent capacity verification

Use the actual fixed entry, actual bounded reader and HTTP read/framing
logic with a trusted inert byte connection only, not a real provider
or token. Fictional records include synthetic padding reproducing the
observed compact byte sizes, plus separate literal rich tree/README,
metadata, open-list/detail/file/compare response sizes. Compare actual
rendered bytes/counts against the independent fictional fixture; both
complete 144-row censuses are rechecked and the older-base rich changed
scope exercises the actual comparison/terminal/main and branch guards.

- Actual old generic 100-row synthetic 2,229,858-byte response refused
  at per-response bound+1 by the real reader. Raw actual provider wire
  is NOT RUN.
- Both 50/50/44 passes subtotal 6,387,072 bytes. Rich NO_CHANGE actual
  total 6,708,218 bytes / 19 reads, headroom 1,680,390. Rich older-base
  PROPOSAL_ONLY actual total 7,539,159 bytes / 32 reads, headroom 849,449.
  These are conservative illustrative fixture sizes, not bounds on
  future live metadata, file or compare responses. No provider request.
- Actual per-response and full-run cumulative byte cap-1, cap, cap+1
  cases: nine worlds, six admissions, independent expected arithmetic
  FP/FN 0/0, including both full-run branches and reason-specific wire
  refusal at cap+1. Three additional rich/short-nonterminal positives,
  15 reason-specific negatives (full terminal, raw wrong-width/foreign
  or forged/duplicate Link, terminal/last/previous evidence, duplicate
  rows, two-pass census drift, oversized page and bad source pin).
  Nine route positives and 31 route negatives across the actual fixed
  reader and wire gates, including unchanged DU width; four actual
  source mutants admit their respective otherwise-refused witnesses
  (pin omission, terminal width, per-page width, route width).
  The initial over-width mutation accidentally altered only one census
  and was rejected by a different guard; both fictional passes were
  corrected to the same invalid 51 rows before counting the targeted
  mutation. No surviving mutants.

Risk L3: a false complete observation could mislead eventual writer
authority; this remains read-only and no writer authority. Independent
literal byte limits, synthetic byte sizes, expected row status and
paths/counters come from stated constants and fictional oracle, not
runtime outcome. Shared SHA/JSON/GitHub Link semantics and the actual
pinned parser are assumed; no proof of actual API completeness, token
permissions, live byte framing or future timing. Existing code records
permission_verified=false and writer_authority=false on all receipts.
The inert mock of the actual HTTP seam yields live-shaped receipts only
inside tests; this is not hosted evidence. A real successful hosted
observation (changed path separately if available), independent verification,
fresh owner authority and immutable caller pin remain future gates.

    python -I -B verification/contributors-relationships-closed-width/check.py
    python -I -B -O verification/contributors-relationships-closed-width/check.py
    python -I -B verification/contributors-relationships-reader-combined/check.py --ci
    python -I -B -O verification/contributors-relationships-reader-combined/check.py --ci

Exact final native Windows and WSL normal/optimized width proof all exit0,
same counters, measured 1.250/2.016/.983/1.065s. The full existing combined
mock parent/worker proof also passed Windows and WSL both modes, exact
current portable receipt with 256 contexts, 2 NO_CHANGE, 10 hypothetical
PROPOSAL_ONLY, 16 scoped HOLD, 19 route negatives, 3 mutants, intent match
and ten negatives; historical V2 receipt SHA retained. Locked Ruff0.17.8
full src/tests and selected proof F/E9 checks passed. Actual native focused
ordinary pytest including capacity, combined, historical/current
intent-bridge and V4 wrappers: 14 passed in 25.41s on the final source (pre-lexical-tightening 14 passed in 31.31s). No assertion that native
pytest environment is the full locked CI environment; whole unrelated
suite and hosted CI NOT RUN. Primary GitHub reference:
https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api
