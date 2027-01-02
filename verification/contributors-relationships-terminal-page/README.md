# Relationships full-terminal closed-page proof (inactive source candidate)

Risk L3: contributor census completeness/identity is important because a later
separate writer might credit or omit contributors. This change changes only
the existing fixed read-only Relationships specialization and its evidence;
no writer, branch mutation, caller repin, workflow, provider token, flag,
permissions, retry, runtime registration or other repository scope.

## Observed blocker and bounded correction

One separately owner-approved Relationships reader run
[53113590492](https://github.com/altsun/relationships/actions/runs/53113590492)
failed at the fixed WORKER_OBSERVE stage, with NO_ACCEPTED_RECEIPT,
actual_provider_calls UNKNOWN, writer_authority false, permission_verified
false and exit 1. The actual failing operation is UNKNOWN. The temporary
flag was removed; no retry is authorized. The previous central source pin
was `5d3b510f425984ea3b2a0ddb8da2cec1b59a1c93`; current candidate base
`f2bdf1d7433d11572a61dfb32f70684d835f1b1a` was fetched once as ordinary
public source into an isolated checkout.

The unchanged pinned closed pager requires a short terminal page when no
next relation exists. The existing Relationships specialization replaces
100 by 50, including that strict terminal predicate. Fresh public
owner-context metadata at Relationships main
`70ad4c2153f503a096beb141666a09e2ed089a2f` showed closed main PR pages
1/2/3/4 of width 50 as 50/50/50/0 (129 merged of 150 closed). This proves
an exact-size compatibility possibility; actual job response headers and
substage were not observed. A normal terminal full page without next would
HOLD under the old source. Do not infer that was the actual failed run.

After the original pinned pager's complete page/Link/known-last consistency
checks, exactly one fixed computed `page + 1` GET is attempted for a full
50-row terminal page without a next relation, only below existing page cap
20. This is not following a provider Link or retrying a request. The
existing reader still requires a successful bounded response with exact
HTTP/JSON identity, shape and time/cumulative/read caps. The probe must
return an actual empty JSON list. No raw Link is used as a route. If a Link
is present, accept only exact preceding-page `prev`, optional `first=1`
and `last=preceding page`, same repository/path (including the existing
numeric repository URL form) and query. Unknown, duplicate, foreign,
wrong-page, wrong-width or `next` relations HOLD. A full page20 cannot
probe page21. A timely actual empty witness corroborates the observed
terminal census; it cannot establish global visibility/completeness under
unknown job permissions. Repeated full census equality, duplicate PR
checks, exact archived contributor and current-base identity, open PR
scope, branch absence, transport budget and final fences remain mandatory.
The two census passes may each use one extra fixed GET (at most two total).
The old exact pinned pure workflow source, generic DU/other pagers, wire
transport, read limits and writer authority remain unchanged.

A probe failure maps to the fixed `WORKER_PAGE_TERMINAL` enum in the same
closed legacy HOLD receipt schema, without raw response, token, exception
text, route data or query parameters. The child exit remains nonzero;
parent validates the exact failure receipt and refuses acceptance. Other
failures retain the existing stage; this is a diagnostic hypothesis,
not authority or a proof of actual provider access. No provider test,
reader token, or future dispatch is included.

## Rerunnable proof and actual results

```
python -I -B verification/contributors-relationships-terminal-page/check.py
python -I -B -O verification/contributors-relationships-terminal-page/check.py
python -I -B verification/contributors-relationships-closed-width/check.py
python -I -B -O verification/contributors-relationships-closed-width/check.py
python -I -B verification/contributors-relationships-reader-combined/check.py --ci
python -I -B -O verification/contributors-relationships-reader-combined/check.py --ci
python -B -m pytest -p no:cacheprovider -q tests/test_contributors_relationships_terminal_page.py tests/test_contributors_relationships_closed_width.py tests/test_contributors_relationships_combined.py
```

Independent literal oracle: a terminal witness is permitted only for a
valid fixed scope, an empty response and a consistent independently
classified Link category, with no transport failure. The Cartesian model
covers 4 independent response classes x 10 Link classes x failure/no
failure x scope valid/invalid (160 worlds, 3 admitted, FP/FN 0/0). Actual
source proof checks one computed request or zero when disallowed. Page19
may probe page20; page20 never probes page21. The real fixed planner,
actual bounded transport and actual inert HTTPS worker use a fictional
150/129 closed/merged corpus, including an unrelated old-base open PR and
actual README proposal. Both census passes exercise an empty probe,
including the valid optional Link form, and the previous strict terminal
statement dies with `full_terminal_page_unverified` before any fourth
read. No real contributor rows are used. Positive witnesses and 13
actual plan negatives include nonempty/malformed/hidden/429/404, contradictory
and duplicate Links, duplicate membership, drift, read cap and pre-probe
clock; the fixed worker and actual nonzero child parent protocol are
verified, no retry. Three actual omission mutants (empty, Link relation,
Link page equality) admit their intended invalid synthetic witnesses.
The previous capacity proof's missing terminal witness and source omission
anchor were updated to reflect the new safe rule, without changing the
historical result metrics or original evidence files. An actual no-probe
mutation still accepts its invalid full terminal control. The combined
historical source pin was retained; only the exact current source digest
expectation is separately updated. No source mutation tests are claimed
as universal proof beyond these bounded worlds.

Actual Windows Python 3.12.0 and WSL Python 3.10.12 normal and `-O`: all
three standalone suites PASS on both platforms (12 runs). New exact
receipt: 160 worlds, 3 admits, FP/FN 0/0, 2 page-boundary controls, 2
positive plans, 13 negative plans, 3 actual mutants, old actual HOLD,
actual mock worker full positive and terminal HOLD, actual parent terminal
HOLD. Existing capacity proof 9 worlds/6 admits/FPFN0, 3 positives/15
negatives/4 mutants, same byte bounds and DU route controls. Existing
combined proof 256 worlds/1 admit/FPFN0, 3 mutants, unchanged other
metrics; source binding `cee7929637b0c552284e44130dea3aeb2e2729a78b1cc5935939e2f88acb07e8`.
Current fixed transport SHA256
`373c8089edccf328f0a00bb0037635fcfca59d629c1b5f4da92007c95b2a80c9`.
The three registered test wrappers were also invoked directly in Windows
Python and passed; ordinary focused pytest passed 3/3 in 22.04 seconds
(cache provider disabled; existing pytest-asyncio configuration warning).
Ruff was not available in this interpreter; no dependency was acquired.
Actual provider calls zero, no writer or permission proof. No full locked
suite, actual hosted CI, live future
observation, caller repin, provider authorization, or contributor README
update. Separate owner approval and independent exact review are required
before source PR and any later one actual read-only pilot.
